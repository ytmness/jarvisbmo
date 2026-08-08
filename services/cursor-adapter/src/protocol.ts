export type Incoming =
  | { type: "hello"; protocol: "v2" }
  | { type: "status" }
  | { type: "models.list"; refresh?: boolean }
  | {
      type: "agent.create";
      execution_id: string;
      profile_id: string;
      workspace: string;
      model: { id: string; params?: Array<{ id: string; value: string }> };
      tools?: string[];
      disallowed_tools?: string[];
      sandbox_enabled?: boolean;
      auto_review?: boolean;
      use_memory_store?: boolean;
    }
  | {
      type: "run.send";
      execution_id: string;
      prompt: string;
      model?: { id: string; params?: Array<{ id: string; value: string }> };
      timeout_ms?: number;
      first_token_timeout_ms?: number;
      images?: Array<{
        data: string;
        mime_type: string;
        width: number;
        height: number;
      }>;
    }
  | {
      type: "tool.result";
      execution_id: string;
      proposal_id: string;
      ok: boolean;
      result?: Record<string, unknown>;
      error_code?: string;
      error_message?: string;
    }
  | {
      type: "source.result";
      execution_id: string;
      request_id: string;
      ok: boolean;
      payload?: Record<string, unknown>;
    }
  | {
      type: "patch.result";
      execution_id: string;
      request_id: string;
      ok: boolean;
      payload?: Record<string, unknown>;
    }
  | { type: "run.cancel"; execution_id: string }
  | { type: "agent.dispose"; execution_id: string }
  | { type: "shutdown" };

export type Outgoing =
  | { type: "ready"; payload: { protocol: "v2"; mode: string } }
  | { type: "status"; payload: Record<string, unknown> }
  | { type: "models"; payload: Record<string, unknown> }
  | { type: "run.started"; payload: Record<string, unknown> }
  | { type: "response.delta"; payload: Record<string, unknown> }
  | { type: "tool.proposed"; payload: Record<string, unknown> }
  | {
      type: "source.requested";
      payload: {
        execution_id: string;
        request_id: string;
        profile_id: string;
        paths: string[];
        reason?: string;
      };
    }
  | {
      type: "patch.proposed";
      payload: {
        execution_id: string;
        request_id: string;
        profile_id: string;
        proposal: Record<string, unknown>;
      };
    }
  | { type: "response.completed"; payload: Record<string, unknown> }
  | { type: "usage"; payload: Record<string, unknown> }
  | { type: "run.cancelled"; payload: Record<string, unknown> }
  | { type: "run.failed"; payload: Record<string, unknown> }
  | { type: "run.timeout"; payload: Record<string, unknown> }
  | { type: "provider.unavailable"; payload: Record<string, unknown> }
  | { type: "thinking.signal"; payload: Record<string, unknown> }
  | { type: "agent.created"; payload: Record<string, unknown> }
  | { type: "agent.disposed"; payload: Record<string, unknown> }
  | { type: "error"; payload: Record<string, unknown> };

export function emit(msg: Outgoing): void {
  process.stdout.write(JSON.stringify(msg) + "\n");
}
