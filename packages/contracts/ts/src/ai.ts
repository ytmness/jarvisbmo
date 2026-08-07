import { z } from "zod";

export const ModelSelectionSchema = z
  .object({
    mode: z.enum(["manual", "auto"]),
    model_id: z.string(),
    optimize_for: z.enum(["cost", "balanced", "intelligence"]).nullable().optional(),
    params: z.array(z.record(z.string())).default([]),
  })
  .strict();

export const AgentProfileSchema = z
  .object({
    profile_id: z.string(),
    display_name: z.string(),
    purpose: z.string(),
    runtime: z.literal("local"),
    workspace_relpath: z.string(),
    model_policy: ModelSelectionSchema,
    tool_allowlist: z.array(z.string()),
    tool_denylist: z.array(z.string()),
    context_policy: z.literal("explicit_only"),
    persistence_policy: z.literal("ephemeral_metrics"),
    max_turns: z.number().int(),
    max_tool_calls: z.number().int(),
    allow_subagents: z.boolean(),
    allow_network: z.boolean(),
    allow_shell: z.boolean(),
    allow_file_read: z.boolean(),
    allow_file_write: z.boolean(),
    tts_max_chars: z.number().int(),
    max_runs_per_session: z.number().int(),
  })
  .passthrough();

export const ToolProposalSchema = z
  .object({
    proposal_id: z.string(),
    provider: z.literal("cursor"),
    provider_run_id: z.string(),
    profile_id: z.string(),
    tool_id: z.string(),
    arguments: z.record(z.unknown()),
    created_at: z.string(),
    correlation_id: z.string(),
    reason: z.string().nullable().optional(),
  })
  .passthrough();

export const ProviderUsageSchema = z
  .object({
    input_tokens: z.number().int(),
    output_tokens: z.number().int(),
    cache_read_tokens: z.number().int(),
    cache_write_tokens: z.number().int(),
    total_tokens: z.number().int(),
    reasoning_tokens: z.number().int().nullable().optional(),
    cost: z.union([z.literal("unknown"), z.number()]),
    model_id: z.string().nullable().optional(),
  })
  .strict();
