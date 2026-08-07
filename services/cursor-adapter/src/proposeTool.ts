import { randomBytes } from "node:crypto";
import { emit } from "./protocol.js";

type Pending = {
  resolve: (value: Record<string, unknown>) => void;
  reject: (err: Error) => void;
  timer: NodeJS.Timeout;
};

const pending = new Map<string, Pending>();

export function resolveToolResult(proposalId: string, payload: Record<string, unknown>): boolean {
  const entry = pending.get(proposalId);
  if (!entry) return false;
  clearTimeout(entry.timer);
  pending.delete(proposalId);
  entry.resolve(payload);
  return true;
}

export function createProposeTool(opts: {
  executionId: string;
  profileId: string;
  providerRunId: () => string | null;
  timeoutMs: number;
  onLimit?: () => boolean;
}) {
  return {
    description:
      "Propose a Jarvis-registered tool for authorization. Does not execute tools itself.",
    inputSchema: {
      type: "object",
      properties: {
        tool_id: { type: "string", description: "Registered Jarvis tool id" },
        arguments: { type: "object", description: "Tool arguments object" },
        reason: { type: "string", description: "Optional short reason" },
      },
      required: ["tool_id"],
    },
    async execute(args: Record<string, unknown>) {
      if (opts.onLimit && opts.onLimit()) {
        return {
          content: [{ type: "text", text: JSON.stringify({ ok: false, error_code: "TOOL_LIMIT" }) }],
          isError: true,
        };
      }
      const proposalId = `prp_${randomBytes(9).toString("base64url")}`;
      const toolId = String(args.tool_id ?? "");
      const arguments_ = (args.arguments as Record<string, unknown>) ?? {};
      const reason = typeof args.reason === "string" ? args.reason : undefined;
      emit({
        type: "tool.proposed",
        payload: {
          proposal_id: proposalId,
          execution_id: opts.executionId,
          profile_id: opts.profileId,
          provider_run_id: opts.providerRunId(),
          tool_id: toolId,
          arguments: arguments_,
          reason,
        },
      });
      const result = await new Promise<Record<string, unknown>>((resolve, reject) => {
        const timer = setTimeout(() => {
          pending.delete(proposalId);
          reject(new Error("TOOL_ROUNDTRIP_TIMEOUT"));
        }, opts.timeoutMs);
        pending.set(proposalId, { resolve, reject, timer });
      }).catch((err: Error) => ({
        ok: false,
        error_code: err.message,
        error_message: "Tool authorization timed out",
      }));
      return {
        content: [{ type: "text", text: JSON.stringify(result) }],
        isError: result.ok === false,
        structuredContent: result,
      };
    },
  };
}
