import { emit } from "../protocol.js";

type Session = {
  executionId: string;
  profileId: string;
  model: { id: string; params?: Array<{ id: string; value: string }> };
  cancelled: boolean;
  toolCalls: number;
  maxToolCalls: number;
  prompt?: string;
};

const sessions = new Map<string, Session>();

export class SimulatedEngine {
  mode = "simulated" as const;

  status() {
    return {
      mode: this.mode,
      available: true,
      auth: "simulated",
      router_available: true,
      sandbox_supported: true,
      active_sessions: sessions.size,
    };
  }

  async listModels(_refresh = false) {
    return {
      models: [
        {
          model_id: "composer-2.5",
          display_name: "Composer 2.5",
          available: true,
          parameters: [],
          variants: [],
          aliases: [],
        },
        {
          model_id: "auto-smart",
          display_name: "Cursor Router",
          available: true,
          parameters: [
            {
              id: "optimize_for",
              values: [
                { value: "cost" },
                { value: "balanced" },
                { value: "intelligence" },
              ],
            },
          ],
          variants: [],
          aliases: ["auto"],
        },
      ],
      router_available: true,
      fetched_at: new Date().toISOString(),
    };
  }

  async createAgent(cmd: {
    execution_id: string;
    profile_id: string;
    model: { id: string; params?: Array<{ id: string; value: string }> };
  }) {
    sessions.set(cmd.execution_id, {
      executionId: cmd.execution_id,
      profileId: cmd.profile_id,
      model: cmd.model,
      cancelled: false,
      toolCalls: 0,
      maxToolCalls: 5,
    });
    emit({
      type: "agent.created",
      payload: {
        execution_id: cmd.execution_id,
        provider_agent_id: `sim_agent_${cmd.execution_id}`,
        model: cmd.model,
      },
    });
  }

  async send(cmd: {
    execution_id: string;
    prompt: string;
    timeout_ms?: number;
    first_token_timeout_ms?: number;
  }) {
    const session = sessions.get(cmd.execution_id);
    if (!session) {
      emit({
        type: "run.failed",
        payload: { execution_id: cmd.execution_id, error_code: "NO_AGENT", error_message: "create agent first" },
      });
      return;
    }
    session.prompt = cmd.prompt;
    session.cancelled = false;
    const runId = `sim_run_${cmd.execution_id}`;
    emit({
      type: "run.started",
      payload: {
        execution_id: cmd.execution_id,
        provider_run_id: runId,
        provider_request_id: `sim_req_${cmd.execution_id}`,
        model: session.model,
      },
    });

    if (cmd.prompt.includes("__TIMEOUT__")) {
      await sleep(20);
      if (session.cancelled) {
        emit({ type: "run.cancelled", payload: { execution_id: cmd.execution_id, provider_run_id: runId } });
        return;
      }
      emit({ type: "run.timeout", payload: { execution_id: cmd.execution_id, stage: "first_token" } });
      return;
    }
    if (cmd.prompt.includes("__UNAVAILABLE__")) {
      emit({
        type: "provider.unavailable",
        payload: { execution_id: cmd.execution_id, error_code: "NETWORK", error_message: "simulated offline" },
      });
      return;
    }
    if (cmd.prompt.includes("__FAIL__")) {
      emit({
        type: "run.failed",
        payload: { execution_id: cmd.execution_id, error_code: "PROVIDER_ERROR", error_message: "simulated" },
      });
      return;
    }

    const lower = cmd.prompt.toLowerCase();
    if (lower.includes("estado") || lower.includes("system.get_status") || lower.includes("cómo está")) {
      await this._toolFlow(session, runId, "system.get_status", {});
      if (session.cancelled) return;
    } else if (lower.includes("powershell") || lower.includes("powershell.run")) {
      await this._toolFlow(session, runId, "powershell.run", { command: "Get-Process" });
      if (session.cancelled) return;
    } else {
      const reply = `Respuesta simulada a: ${cmd.prompt.slice(0, 120)}`;
      for (const chunk of chunkText(reply, 24)) {
        if (session.cancelled) {
          emit({ type: "run.cancelled", payload: { execution_id: session.executionId, provider_run_id: runId } });
          return;
        }
        await sleep(5);
        emit({
          type: "response.delta",
          payload: { execution_id: session.executionId, chars: chunk.length, text: chunk },
        });
      }
    }

    emit({
      type: "usage",
      payload: {
        execution_id: session.executionId,
        provider_run_id: runId,
        input_tokens: 12,
        output_tokens: 34,
        total_tokens: 46,
        cost: "unknown",
        model_id: session.model.id,
      },
    });
    emit({
      type: "response.completed",
      payload: {
        execution_id: session.executionId,
        provider_run_id: runId,
        chars: (session.prompt ?? "").length,
        status: "finished",
      },
    });
  }

  private async _toolFlow(
    session: Session,
    runId: string,
    toolId: string,
    args: Record<string, unknown>,
  ) {
    session.toolCalls += 1;
    const proposalId = `prp_sim_${session.executionId}_${session.toolCalls}`;
    emit({
      type: "tool.proposed",
      payload: {
        proposal_id: proposalId,
        execution_id: session.executionId,
        profile_id: session.profileId,
        provider_run_id: runId,
        tool_id: toolId,
        arguments: args,
      },
    });
    // Result is injected asynchronously via tool.result; wait briefly with polling map
    const result = await waitForToolResult(proposalId, 5000);
    const text =
      result.ok === true
        ? `Herramienta ${toolId} autorizada. Resultado sanitizado recibido.`
        : `No pude ejecutar ${toolId}: ${result.error_code ?? "denied"}`;
    for (const chunk of chunkText(text, 40)) {
      if (session.cancelled) {
        emit({ type: "run.cancelled", payload: { execution_id: session.executionId, provider_run_id: runId } });
        return;
      }
      await sleep(5);
      emit({
        type: "response.delta",
        payload: { execution_id: session.executionId, chars: chunk.length, text: chunk },
      });
    }
  }

  async toolResult(cmd: {
    execution_id: string;
    proposal_id: string;
    ok: boolean;
    result?: Record<string, unknown>;
    error_code?: string;
    error_message?: string;
  }) {
    settleToolResult(cmd.proposal_id, {
      ok: cmd.ok,
      result: cmd.result,
      error_code: cmd.error_code,
      error_message: cmd.error_message,
    });
  }

  async cancel(executionId: string) {
    const session = sessions.get(executionId);
    if (session) session.cancelled = true;
    emit({ type: "run.cancelled", payload: { execution_id: executionId } });
  }

  async dispose(executionId: string) {
    sessions.delete(executionId);
    emit({ type: "agent.disposed", payload: { execution_id: executionId } });
  }
}

const toolWaiters = new Map<
  string,
  { resolve: (v: Record<string, unknown>) => void; timer: NodeJS.Timeout }
>();

function waitForToolResult(proposalId: string, timeoutMs: number): Promise<Record<string, unknown>> {
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      toolWaiters.delete(proposalId);
      resolve({ ok: false, error_code: "TOOL_ROUNDTRIP_TIMEOUT" });
    }, timeoutMs);
    toolWaiters.set(proposalId, { resolve, timer });
  });
}

function settleToolResult(proposalId: string, payload: Record<string, unknown>) {
  const waiter = toolWaiters.get(proposalId);
  if (!waiter) return;
  clearTimeout(waiter.timer);
  toolWaiters.delete(proposalId);
  waiter.resolve(payload);
}

function chunkText(text: string, size: number): string[] {
  const out: string[] = [];
  for (let i = 0; i < text.length; i += size) out.push(text.slice(i, i + size));
  return out;
}

function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}
