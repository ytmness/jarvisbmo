import { randomBytes } from "node:crypto";
import { emit } from "./protocol.js";

type Pending = {
  resolve: (value: Record<string, unknown>) => void;
  reject: (err: Error) => void;
  timer: NodeJS.Timeout;
};

const pending = new Map<string, Pending>();

export function resolvePending(id: string, payload: Record<string, unknown>): boolean {
  const entry = pending.get(id);
  if (!entry) return false;
  clearTimeout(entry.timer);
  pending.delete(id);
  entry.resolve(payload);
  return true;
}

/** @deprecated Prefer resolvePending; kept for callers that still key by proposal_id. */
export function resolveToolResult(proposalId: string, payload: Record<string, unknown>): boolean {
  return resolvePending(proposalId, payload);
}

export type RoundTripToolName =
  | "jarvis.propose_tool"
  | "jarvis.source.request"
  | "jarvis.propose_patch";

export type RoundTripToolOptions = {
  toolName: RoundTripToolName;
  executionId: string;
  profileId: string;
  providerRunId: () => string | null;
  timeoutMs: number;
  onLimit?: () => boolean;
};

type CustomTool = {
  description: string;
  inputSchema: Record<string, unknown>;
  execute: (args: Record<string, unknown>) => Promise<{
    content: Array<{ type: string; text: string }>;
    isError: boolean;
    structuredContent?: Record<string, unknown>;
  }>;
};

function newId(prefix: string): string {
  return `${prefix}_${randomBytes(9).toString("base64url")}`;
}

function waitForRoundTrip(
  id: string,
  timeoutMs: number,
  timeoutCode: string,
): Promise<Record<string, unknown>> {
  return new Promise<Record<string, unknown>>((resolve, reject) => {
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error(timeoutCode));
    }, timeoutMs);
    pending.set(id, { resolve, reject, timer });
  }).catch((err: Error) => ({
    ok: false,
    error_code: err.message,
    error_message: "Round-trip authorization timed out",
  }));
}

function toolDefs(toolName: RoundTripToolName): Pick<CustomTool, "description" | "inputSchema"> {
  switch (toolName) {
    case "jarvis.propose_tool":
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
      };
    case "jarvis.source.request":
      return {
        description:
          "Request bounded source snippets from Jarvis core. Does not read the workspace filesystem.",
        inputSchema: {
          type: "object",
          properties: {
            paths: {
              type: "array",
              items: { type: "string" },
              description: "Relative paths to request",
            },
            reason: { type: "string", description: "Why these paths are needed" },
          },
          required: ["paths"],
        },
      };
    case "jarvis.propose_patch":
      return {
        description:
          "Propose a PatchProposal for Jarvis to apply. Does not write the filesystem itself.",
        inputSchema: {
          type: "object",
          properties: {
            proposal: {
              type: "object",
              description: "PatchProposal payload (operations, reason, etc.)",
            },
            reason: { type: "string", description: "Optional short reason" },
          },
          required: ["proposal"],
        },
      };
  }
}

export function createRoundTripTool(opts: RoundTripToolOptions): CustomTool {
  const def = toolDefs(opts.toolName);
  return {
    description: def.description,
    inputSchema: def.inputSchema,
    async execute(args: Record<string, unknown>) {
      if (opts.onLimit && opts.onLimit()) {
        return {
          content: [{ type: "text", text: JSON.stringify({ ok: false, error_code: "TOOL_LIMIT" }) }],
          isError: true,
        };
      }

      if (opts.toolName === "jarvis.propose_tool") {
        const proposalId = newId("prp");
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
        const result = await waitForRoundTrip(proposalId, opts.timeoutMs, "TOOL_ROUNDTRIP_TIMEOUT");
        return {
          content: [{ type: "text", text: JSON.stringify(result) }],
          isError: result.ok === false,
          structuredContent: result,
        };
      }

      if (opts.toolName === "jarvis.source.request") {
        const requestId = newId("src");
        const paths = Array.isArray(args.paths)
          ? args.paths.map((p) => String(p))
          : [];
        const reason = typeof args.reason === "string" ? args.reason : undefined;
        emit({
          type: "source.requested",
          payload: {
            execution_id: opts.executionId,
            request_id: requestId,
            profile_id: opts.profileId,
            paths,
            reason,
          },
        });
        const result = await waitForRoundTrip(requestId, opts.timeoutMs, "SOURCE_ROUNDTRIP_TIMEOUT");
        return {
          content: [{ type: "text", text: JSON.stringify(result) }],
          isError: result.ok === false,
          structuredContent: result,
        };
      }

      // jarvis.propose_patch
      const requestId = newId("pch");
      const proposal =
        args.proposal && typeof args.proposal === "object"
          ? (args.proposal as Record<string, unknown>)
          : { ...(args as Record<string, unknown>) };
      if (typeof args.reason === "string" && proposal.reason === undefined) {
        proposal.reason = args.reason;
      }
      emit({
        type: "patch.proposed",
        payload: {
          execution_id: opts.executionId,
          request_id: requestId,
          profile_id: opts.profileId,
          proposal,
        },
      });
      const result = await waitForRoundTrip(requestId, opts.timeoutMs, "PATCH_ROUNDTRIP_TIMEOUT");
      return {
        content: [{ type: "text", text: JSON.stringify(result) }],
        isError: result.ok === false,
        structuredContent: result,
      };
    },
  };
}

export function createProposeTool(opts: {
  executionId: string;
  profileId: string;
  providerRunId: () => string | null;
  timeoutMs: number;
  onLimit?: () => boolean;
}) {
  return createRoundTripTool({
    toolName: "jarvis.propose_tool",
    executionId: opts.executionId,
    profileId: opts.profileId,
    providerRunId: opts.providerRunId,
    timeoutMs: opts.timeoutMs,
    onLimit: opts.onLimit,
  });
}
