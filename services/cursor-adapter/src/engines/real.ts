import { Agent, Cursor, CursorAgentError } from "@cursor/sdk";
import { createMemoryLocalAgentStore } from "../stores/memory.js";
import {
  createProposeTool,
  createRoundTripTool,
  resolvePending,
  resolveToolResult,
  type RoundTripToolName,
} from "../proposeTool.js";
import { mapSdkStreamEvent } from "../mapping.js";
import { emit } from "../protocol.js";
import { redactObject, safeErrorMessage } from "../redact.js";

type Active = {
  executionId: string;
  profileId: string;
  agent: Awaited<ReturnType<typeof Agent.create>>;
  run: Awaited<ReturnType<Awaited<ReturnType<typeof Agent.create>>["send"]>> | null;
  model: { id: string; params?: Array<{ id: string; value: string }> };
  cancelled: boolean;
  toolCalls: number;
  maxToolCalls: number;
  sandboxEnabled: boolean;
  sandboxSupported: boolean;
};

const DEVELOPER_PHASE7_PROFILES = new Set([
  "developer-planner",
  "developer-implementer",
  "developer-reviewer",
]);

const PHASE7_DISALLOWED = [
  "shell",
  "task",
  "edit",
  "write",
  "delete",
  "read",
  "grep",
  "glob",
  "ls",
  "webSearch",
  "webFetch",
  "applyAgentDiff",
];

export class RealEngine {
  mode = "real" as const;
  private sessions = new Map<string, Active>();
  private modelCache: { at: number; payload: Record<string, unknown> } | null = null;
  private cacheTtlMs = 5 * 60 * 1000;

  private apiKey(): string | null {
    const raw = process.env.CURSOR_API_KEY?.trim() ?? "";
    if (!raw) return null;
    return raw;
  }

  status() {
    const key = this.apiKey();
    return {
      mode: this.mode,
      available: Boolean(key),
      auth: key ? "present" : "missing",
      router_available: null,
      sandbox_supported: null,
      active_sessions: this.sessions.size,
    };
  }

  async listModels(refresh = false) {
    const key = this.apiKey();
    if (!key) {
      emit({
        type: "provider.unavailable",
        payload: { error_code: "AUTH_MISSING", error_message: "CURSOR_API_KEY not set" },
      });
      return { models: [], router_available: false, fetched_at: new Date().toISOString() };
    }
    const now = Date.now();
    if (!refresh && this.modelCache && now - this.modelCache.at < this.cacheTtlMs) {
      return this.modelCache.payload;
    }
    try {
      const models = await Cursor.models.list({ apiKey: key });
      const mapped = models.map((m) => ({
        model_id: m.id,
        display_name: m.displayName ?? m.id,
        available: true,
        parameters: m.parameters ?? [],
        variants: m.variants ?? [],
        aliases: m.aliases ?? [],
      }));
      const router = mapped.find((m) => m.model_id === "auto-smart");
      const payload = {
        models: mapped,
        router_available: Boolean(router),
        fetched_at: new Date().toISOString(),
      };
      this.modelCache = { at: now, payload };
      return payload;
    } catch (err) {
      emit({
        type: "provider.unavailable",
        payload: {
          error_code: err instanceof CursorAgentError ? err.code ?? "AUTH" : "LIST_FAILED",
          error_message: safeErrorMessage(err),
          retryable: err instanceof CursorAgentError ? err.isRetryable : false,
        },
      });
      return { models: [], router_available: false, fetched_at: new Date().toISOString() };
    }
  }

  private buildCustomTools(cmd: {
    execution_id: string;
    profile_id: string;
  }): Record<string, ReturnType<typeof createRoundTripTool>> {
    const onLimit = () => {
      const s = this.sessions.get(cmd.execution_id);
      if (!s) return true;
      if (s.toolCalls >= s.maxToolCalls) return true;
      s.toolCalls += 1;
      return false;
    };
    const base = {
      executionId: cmd.execution_id,
      profileId: cmd.profile_id,
      providerRunId: () => this.sessions.get(cmd.execution_id)?.run?.id ?? null,
      timeoutMs: 30_000,
      onLimit,
    };

    if (!DEVELOPER_PHASE7_PROFILES.has(cmd.profile_id)) {
      return {
        "jarvis.propose_tool": createProposeTool(base),
      };
    }

    const names: RoundTripToolName[] = ["jarvis.propose_tool", "jarvis.source.request"];
    if (cmd.profile_id === "developer-implementer") {
      names.push("jarvis.propose_patch");
    }
    const tools: Record<string, ReturnType<typeof createRoundTripTool>> = {};
    for (const toolName of names) {
      tools[toolName] = createRoundTripTool({ ...base, toolName });
    }
    return tools;
  }

  async createAgent(cmd: {
    execution_id: string;
    profile_id: string;
    workspace: string;
    model: { id: string; params?: Array<{ id: string; value: string }> };
    tools?: string[];
    disallowed_tools?: string[];
    sandbox_enabled?: boolean;
    auto_review?: boolean;
    use_memory_store?: boolean;
  }) {
    const key = this.apiKey();
    if (!key) {
      emit({
        type: "provider.unavailable",
        payload: {
          execution_id: cmd.execution_id,
          error_code: "AUTH_MISSING",
          error_message: "CURSOR_API_KEY not set",
        },
      });
      return;
    }

    let sandboxEnabled = Boolean(cmd.sandbox_enabled);
    let sandboxSupported = true;
    // Local sandbox helper is not available on this Windows host; create succeeds
    // with sandboxOptions but agent.send() then throws ConfigurationError.
    if (process.platform === "win32") {
      sandboxEnabled = false;
      sandboxSupported = false;
    }
    const phase7 = DEVELOPER_PHASE7_PROFILES.has(cmd.profile_id);
    const local: Record<string, unknown> = {
      cwd: cmd.workspace,
      settingSources: [],
      enableAgentRetries: false,
      autoReview: Boolean(cmd.auto_review),
      customTools: this.buildCustomTools(cmd),
    };
    if (cmd.use_memory_store) {
      local.store = createMemoryLocalAgentStore();
    }
    if (sandboxEnabled) {
      local.sandboxOptions = { enabled: true };
    }

    const tools = phase7 ? ["mcp"] : cmd.tools;
    const disallowedTools = phase7
      ? [...PHASE7_DISALLOWED]
      : [...(cmd.disallowed_tools ?? []), "task"];
    if (!disallowedTools.includes("task")) {
      disallowedTools.push("task");
    }

    const createOpts: Record<string, unknown> = {
      apiKey: key,
      model: cmd.model,
      local,
      tools,
      disallowedTools,
    };

    try {
      const agent = await Agent.create(createOpts as never);
      this.sessions.set(cmd.execution_id, {
        executionId: cmd.execution_id,
        profileId: cmd.profile_id,
        agent,
        run: null,
        model: cmd.model,
        cancelled: false,
        toolCalls: 0,
        maxToolCalls: 5,
        sandboxEnabled,
        sandboxSupported,
      });
      emit({
        type: "agent.created",
        payload: {
          execution_id: cmd.execution_id,
          provider_agent_id: agent.agentId,
          model: cmd.model,
          sandbox_enabled: sandboxEnabled,
          sandbox_supported: sandboxSupported,
        },
      });
    } catch (err) {
      const msg = safeErrorMessage(err);
      if (sandboxEnabled && /sandbox/i.test(msg)) {
        sandboxSupported = false;
        sandboxEnabled = false;
        delete (local as { sandboxOptions?: unknown }).sandboxOptions;
        try {
          const agent = await Agent.create(createOpts as never);
          this.sessions.set(cmd.execution_id, {
            executionId: cmd.execution_id,
            profileId: cmd.profile_id,
            agent,
            run: null,
            model: cmd.model,
            cancelled: false,
            toolCalls: 0,
            maxToolCalls: 5,
            sandboxEnabled: false,
            sandboxSupported: false,
          });
          emit({
            type: "agent.created",
            payload: {
              execution_id: cmd.execution_id,
              provider_agent_id: agent.agentId,
              model: cmd.model,
              sandbox_enabled: false,
              sandbox_supported: false,
              sandbox_degraded: true,
              layers_active: ["tools_allowlist", "disallowed_tools", "auto_review", "custom_tool_boundary"],
            },
          });
          return;
        } catch (err2) {
          emit({
            type: "run.failed",
            payload: {
              execution_id: cmd.execution_id,
              error_code: "AGENT_CREATE_FAILED",
              error_message: safeErrorMessage(err2),
            },
          });
          return;
        }
      }
      emit({
        type: "run.failed",
        payload: {
          execution_id: cmd.execution_id,
          error_code: err instanceof CursorAgentError ? err.code ?? "CREATE_FAILED" : "CREATE_FAILED",
          error_message: msg,
          retryable: err instanceof CursorAgentError ? err.isRetryable : false,
        },
      });
    }
  }

  async send(cmd: {
    execution_id: string;
    prompt: string;
    model?: { id: string; params?: Array<{ id: string; value: string }> };
    timeout_ms?: number;
    first_token_timeout_ms?: number;
    images?: Array<{ data: string; mime_type: string; width: number; height: number }>;
  }) {
    const session = this.sessions.get(cmd.execution_id);
    if (!session) {
      emit({
        type: "run.failed",
        payload: { execution_id: cmd.execution_id, error_code: "NO_AGENT", error_message: "create agent first" },
      });
      return;
    }
    session.cancelled = false;
    const runTimeout = cmd.timeout_ms ?? 180_000;
    const firstTokenTimeout = cmd.first_token_timeout_ms ?? 45_000;
    let gotToken = false;
    const firstTimer = setTimeout(() => {
      if (!gotToken && !session.cancelled) {
        void this.cancel(cmd.execution_id);
        emit({
          type: "run.timeout",
          payload: { execution_id: cmd.execution_id, stage: "first_token" },
        });
      }
    }, firstTokenTimeout);
    const runTimer = setTimeout(() => {
      if (!session.cancelled) {
        void this.cancel(cmd.execution_id);
        emit({
          type: "run.timeout",
          payload: { execution_id: cmd.execution_id, stage: "run" },
        });
      }
    }, runTimeout);

    try {
      const sendOpts = cmd.model ? { model: cmd.model } : undefined;
      const sdkImages =
        cmd.images?.map((img) => ({
          data: img.data,
          mimeType: img.mime_type,
          dimension: { width: img.width, height: img.height },
        })) ?? [];
      const run =
        sdkImages.length > 0
          ? await session.agent.send(
              { text: cmd.prompt, images: sdkImages } as never,
              sendOpts as never,
            )
          : await session.agent.send(cmd.prompt, sendOpts as never);
      session.run = run;
      emit({
        type: "run.started",
        payload: {
          execution_id: cmd.execution_id,
          provider_agent_id: session.agent.agentId,
          provider_run_id: run.id,
          provider_request_id: run.requestId,
          model: cmd.model ?? session.model,
        },
      });

      for await (const event of run.stream()) {
        if (session.cancelled) break;
        const mapped = mapSdkStreamEvent(event as never);
        if (!mapped) continue;
        if (mapped.type === "response.delta") {
          gotToken = true;
          emit({
            type: "response.delta",
            payload: {
              execution_id: cmd.execution_id,
              chars: mapped.chars,
              // ephemeral text to core for TTS assembly; audit policy drops it
              text: mapped.text,
            },
          });
        } else if (mapped.type === "thinking.signal") {
          emit({
            type: "thinking.signal",
            payload: { execution_id: cmd.execution_id, chars: mapped.chars },
          });
        } else if (mapped.type === "usage") {
          emit({
            type: "usage",
            payload: {
              execution_id: cmd.execution_id,
              provider_run_id: run.id,
              ...mapped.usage,
              cost: "unknown",
            },
          });
        }
      }

      const result = await run.wait();
      clearTimeout(firstTimer);
      clearTimeout(runTimer);
      if (session.cancelled || result.status === "cancelled") {
        emit({
          type: "run.cancelled",
          payload: {
            execution_id: cmd.execution_id,
            provider_run_id: run.id,
            provider_request_id: result.requestId ?? run.requestId,
          },
        });
        return;
      }
      if (result.status === "error") {
        emit({
          type: "run.failed",
          payload: {
            execution_id: cmd.execution_id,
            provider_run_id: run.id,
            error_code: "RUN_ERROR",
            error_message: "provider run failed",
            provider_request_id: result.requestId ?? run.requestId,
          },
        });
        return;
      }
      if (result.usage) {
        emit({
          type: "usage",
          payload: {
            execution_id: cmd.execution_id,
            provider_run_id: run.id,
            ...result.usage,
            cost: "unknown",
            model_id: session.model.id,
          },
        });
      }
      emit({
        type: "response.completed",
        payload: {
          execution_id: cmd.execution_id,
          provider_run_id: run.id,
          provider_request_id: result.requestId ?? run.requestId,
          status: result.status,
          result_chars: typeof result.result === "string" ? result.result.length : 0,
        },
      });
    } catch (err) {
      clearTimeout(firstTimer);
      clearTimeout(runTimer);
      const retryable = err instanceof CursorAgentError ? err.isRetryable : false;
      const code = err instanceof CursorAgentError ? err.code ?? "SEND_FAILED" : "SEND_FAILED";
      if (/network|timeout|unavailable/i.test(safeErrorMessage(err))) {
        emit({
          type: "provider.unavailable",
          payload: {
            execution_id: cmd.execution_id,
            error_code: code,
            error_message: safeErrorMessage(err),
            retryable,
          },
        });
        return;
      }
      emit({
        type: "run.failed",
        payload: {
          execution_id: cmd.execution_id,
          error_code: code,
          error_message: safeErrorMessage(err),
          retryable,
          details: redactObject({ name: err instanceof Error ? err.name : "Error" }),
        },
      });
    } finally {
      clearTimeout(firstTimer);
      clearTimeout(runTimer);
    }
  }

  async toolResult(cmd: {
    proposal_id: string;
    ok: boolean;
    result?: Record<string, unknown>;
    error_code?: string;
    error_message?: string;
  }) {
    resolveToolResult(cmd.proposal_id, {
      ok: cmd.ok,
      result: cmd.result ? redactObject(cmd.result) : undefined,
      error_code: cmd.error_code,
      error_message: cmd.error_message,
    });
  }

  async sourceResult(cmd: {
    request_id: string;
    ok: boolean;
    payload?: Record<string, unknown>;
  }) {
    resolvePending(cmd.request_id, {
      ok: cmd.ok,
      payload: cmd.payload ? redactObject(cmd.payload) : undefined,
    });
  }

  async patchResult(cmd: {
    request_id: string;
    ok: boolean;
    payload?: Record<string, unknown>;
  }) {
    resolvePending(cmd.request_id, {
      ok: cmd.ok,
      payload: cmd.payload ? redactObject(cmd.payload) : undefined,
    });
  }

  async cancel(executionId: string) {
    const session = this.sessions.get(executionId);
    if (!session) {
      emit({ type: "run.cancelled", payload: { execution_id: executionId, noop: true } });
      return;
    }
    session.cancelled = true;
    try {
      if (session.run && session.run.supports("cancel")) {
        await session.run.cancel();
      }
    } catch {
      // idempotent cancel
    }
    emit({ type: "run.cancelled", payload: { execution_id: executionId } });
  }

  async dispose(executionId: string) {
    const session = this.sessions.get(executionId);
    if (!session) return;
    try {
      await session.agent.close();
    } catch {
      // ignore
    }
    this.sessions.delete(executionId);
    emit({ type: "agent.disposed", payload: { execution_id: executionId } });
  }
}
