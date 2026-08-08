import { emit } from "../protocol.js";

type Session = {
  executionId: string;
  profileId: string;
  model: { id: string; params?: Array<{ id: string; value: string }> };
  cancelled: boolean;
  toolCalls: number;
  maxToolCalls: number;
  prompt?: string;
  patchAttempts: number;
  outOfScope: boolean;
  failThenFix: boolean;
};

const sessions = new Map<string, Session>();

/** Per-execution patch attempt counter for [patch-fail-then-fix] scripts. */
const patchAttemptsByExecution = new Map<string, number>();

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
      patchAttempts: patchAttemptsByExecution.get(cmd.execution_id) ?? 0,
      outOfScope: false,
      failThenFix: false,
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
    images?: Array<{ data: string; mime_type: string; width: number; height: number }>;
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
    session.outOfScope = cmd.prompt.includes("[patch-out-of-scope]");
    session.failThenFix = cmd.prompt.includes("[patch-fail-then-fix]");
    const imageEcho =
      cmd.images && cmd.images.length > 0 ? ` [images:${cmd.images.length}]` : "";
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

    const script = detectDeveloperScript(session.profileId, cmd.prompt);
    if (script === "plan") {
      await this._plannerFlow(session, runId);
    } else if (script === "implement") {
      await this._implementerFlow(session, runId);
    } else if (script === "review") {
      await this._reviewerFlow(session, runId);
    } else {
      const lower = cmd.prompt.toLowerCase();
      if (lower.includes("estado") || lower.includes("system.get_status") || lower.includes("cómo está")) {
        await this._toolFlow(session, runId, "system.get_status", {});
        if (session.cancelled) return;
      } else if (lower.includes("powershell") || lower.includes("powershell.run")) {
        await this._toolFlow(session, runId, "powershell.run", { command: "Get-Process" });
        if (session.cancelled) return;
      } else {
        const reply = `Respuesta simulada a: ${cmd.prompt.slice(0, 120)}${imageEcho}`;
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
    }

    if (session.cancelled) return;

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

  private async _plannerFlow(session: Session, runId: string) {
    const plan = {
      change_plan_id: `cpl_sim_${session.executionId}`,
      objective: "Fix discount calculation in src/discounts.py",
      interpretation: "Discount should multiply as price * (1 - discount), not subtract incorrectly",
      project_id: "fixture",
      base_commit: "sim_base",
      predicted_files: ["src/discounts.py"],
      expected_behavior: "apply_discount(price, discount) returns price * (1 - discount)",
      acceptance_criteria: ["unit tests pass", "formula uses multiplicative discount"],
      risk_flags: [],
      scope: ["src/discounts.py"],
    };
    const text = `ChangePlan summary:\n${JSON.stringify(plan, null, 2)}`;
    for (const chunk of chunkText(text, 48)) {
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

  private async _implementerFlow(session: Session, runId: string) {
    session.toolCalls += 1;
    const sourceRequestId = `src_sim_${session.executionId}_${session.toolCalls}`;
    emit({
      type: "source.requested",
      payload: {
        execution_id: session.executionId,
        request_id: sourceRequestId,
        profile_id: session.profileId,
        paths: ["src/discounts.py"],
        reason: "Need current discount helper to propose a fix",
      },
    });
    const sourceResult = await waitForRoundTrip(sourceRequestId, 5000);
    if (session.cancelled) {
      emit({ type: "run.cancelled", payload: { execution_id: session.executionId, provider_run_id: runId } });
      return;
    }
    if (sourceResult.ok === false) {
      const text = `No pude obtener source: ${sourceResult.error_code ?? "denied"}`;
      await emitText(session, runId, text);
      return;
    }

    const attempts = await this._emitPatchProposal(session, runId, /* buggy first if failThenFix */ true);
    if (session.cancelled || attempts === null) return;

    if (session.failThenFix) {
      // Core returns patch.result; then emit a corrected second proposal.
      const second = await this._emitPatchProposal(session, runId, /* fix */ false);
      if (session.cancelled || second === null) return;
    }

    await emitText(
      session,
      runId,
      "Patch proposal submitted for src/discounts.py (multiplicative discount fix).",
    );
  }

  /**
   * @param firstInFailThenFix When failThenFix and this is the first proposal, leave the bug.
   * @returns remaining attempts after this proposal, or null if cancelled/failed early
   */
  private async _emitPatchProposal(
    session: Session,
    runId: string,
    firstInFailThenFix: boolean,
  ): Promise<number | null> {
    session.toolCalls += 1;
    const attempt = (patchAttemptsByExecution.get(session.executionId) ?? 0) + 1;
    patchAttemptsByExecution.set(session.executionId, attempt);
    session.patchAttempts = attempt;

    const leaveBug = session.failThenFix && firstInFailThenFix && attempt === 1;
    const relativePath = session.outOfScope ? "secret_area/out.py" : "src/discounts.py";
    const wrongLine = "return price - discount";
    const rightLine = "return price * (1 - discount)";
    const patch = leaveBug
      ? [
          `--- a/${relativePath}`,
          `+++ b/${relativePath}`,
          "@@",
          `-${wrongLine}`,
          `+return price - discount  # still incorrect`,
        ].join("\n")
      : [
          `--- a/${relativePath}`,
          `+++ b/${relativePath}`,
          "@@",
          `-${wrongLine}`,
          `+${rightLine}`,
        ].join("\n");

    const requestId = `pch_sim_${session.executionId}_${attempt}`;
    const proposal = {
      proposal_id: `pch_${session.executionId}_${attempt}`,
      operations: [
        {
          op: "modify_file",
          relative_path: relativePath,
          expected_source_hash: "sim_source_hash",
          patch,
        },
      ],
      reason: leaveBug
        ? "Incomplete fix (simulated fail-then-fix first attempt)"
        : "Fix discount to multiply rate: price * (1 - discount)",
    };

    emit({
      type: "patch.proposed",
      payload: {
        execution_id: session.executionId,
        request_id: requestId,
        profile_id: session.profileId,
        proposal,
      },
    });

    const result = await waitForRoundTrip(requestId, 5000);
    if (session.cancelled) {
      emit({ type: "run.cancelled", payload: { execution_id: session.executionId, provider_run_id: runId } });
      return null;
    }
    if (result.ok === false && !session.failThenFix) {
      await emitText(
        session,
        runId,
        `Patch proposal rejected: ${result.error_code ?? result.error_message ?? "denied"}`,
      );
      return null;
    }
    return attempt;
  }

  private async _reviewerFlow(session: Session, runId: string) {
    const review = {
      review_id: `rev_sim_${session.executionId}`,
      blocking: false,
      findings: [],
      summary: "No blocking findings. ChangePlan and patch look consistent with multiplicative discount fix.",
    };
    const text = `CodeReviewResult:\n${JSON.stringify(review, null, 2)}`;
    for (const chunk of chunkText(text, 48)) {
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
    const result = await waitForRoundTrip(proposalId, 5000);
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
    settleRoundTrip(cmd.proposal_id, {
      ok: cmd.ok,
      result: cmd.result,
      error_code: cmd.error_code,
      error_message: cmd.error_message,
    });
  }

  async sourceResult(cmd: {
    execution_id: string;
    request_id: string;
    ok: boolean;
    payload?: Record<string, unknown>;
  }) {
    settleRoundTrip(cmd.request_id, {
      ok: cmd.ok,
      payload: cmd.payload,
      ...((cmd.payload as Record<string, unknown> | undefined) ?? {}),
    });
  }

  async patchResult(cmd: {
    execution_id: string;
    request_id: string;
    ok: boolean;
    payload?: Record<string, unknown>;
  }) {
    settleRoundTrip(cmd.request_id, {
      ok: cmd.ok,
      payload: cmd.payload,
      ...((cmd.payload as Record<string, unknown> | undefined) ?? {}),
    });
  }

  async cancel(executionId: string) {
    const session = sessions.get(executionId);
    if (session) session.cancelled = true;
    emit({ type: "run.cancelled", payload: { execution_id: executionId } });
  }

  async dispose(executionId: string) {
    sessions.delete(executionId);
    patchAttemptsByExecution.delete(executionId);
    emit({ type: "agent.disposed", payload: { execution_id: executionId } });
  }
}

type DevScript = "plan" | "implement" | "review" | null;

function detectDeveloperScript(profileId: string, prompt: string): DevScript {
  if (profileId === "developer-planner" || prompt.includes("[developer-plan]")) return "plan";
  if (profileId === "developer-implementer" || prompt.includes("[developer-implement]")) {
    return "implement";
  }
  if (profileId === "developer-reviewer" || prompt.includes("[developer-review]")) return "review";
  return null;
}

const roundTripWaiters = new Map<
  string,
  { resolve: (v: Record<string, unknown>) => void; timer: NodeJS.Timeout }
>();

function waitForRoundTrip(id: string, timeoutMs: number): Promise<Record<string, unknown>> {
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      roundTripWaiters.delete(id);
      resolve({ ok: false, error_code: "TOOL_ROUNDTRIP_TIMEOUT" });
    }, timeoutMs);
    roundTripWaiters.set(id, { resolve, timer });
  });
}

function settleRoundTrip(id: string, payload: Record<string, unknown>) {
  const waiter = roundTripWaiters.get(id);
  if (!waiter) return;
  clearTimeout(waiter.timer);
  roundTripWaiters.delete(id);
  waiter.resolve(payload);
}

async function emitText(session: Session, runId: string, text: string) {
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

function chunkText(text: string, size: number): string[] {
  const out: string[] = [];
  for (let i = 0; i < text.length; i += size) out.push(text.slice(i, i + size));
  return out;
}

function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}
