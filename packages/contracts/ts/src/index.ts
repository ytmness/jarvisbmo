import { z } from "zod";

export const RiskLevelSchema = z.enum(["L0", "L1", "L2", "L3", "L4"]);
export const RequesterSchema = z.enum(["user", "adapter", "system"]);
export const ToolResultStatusSchema = z.enum([
  "completed",
  "policy_denied",
  "confirmation_required",
  "cancelled",
  "timeout",
  "validation_error",
  "internal_error",
  "partial",
]);
export const AssistantStateSchema = z.enum([
  "IDLE",
  "LISTENING",
  "TRANSCRIBING",
  "THINKING",
  "WAITING_CONFIRMATION",
  "EXECUTING",
  "SPEAKING",
  "CANCELLED",
  "ERROR",
]);

export const ConfirmationBindingSchema = z
  .object({
    confirmation_id: z.string().min(1),
    argument_hash: z.string().min(1),
  })
  .strict();

export const ToolRequestSchema = z
  .object({
    contract_version: z.string(),
    request_id: z.string(),
    session_id: z.string(),
    tool_id: z.string(),
    arguments: z.record(z.unknown()),
    expected_risk: RiskLevelSchema,
    requester: RequesterSchema,
    created_at: z.string(),
    idempotency_key: z.string().nullable().optional(),
    confirmation: ConfirmationBindingSchema.nullable().optional(),
    deadline_ms: z.number().int(),
    dry_run: z.boolean(),
    action_id: z.string(),
    correlation_id: z.string().nullable().optional(),
  })
  .strict();

export const ToolResultSchema = z
  .object({
    request_id: z.string(),
    action_id: z.string(),
    tool_id: z.string(),
    status: ToolResultStatusSchema,
    started_at: z.string(),
    finished_at: z.string(),
    result: z.record(z.unknown()).nullable().optional(),
    error_code: z.string().nullable().optional(),
    error_message: z.string().nullable().optional(),
    retryable: z.boolean().optional(),
    confirmation_id: z.string().nullable().optional(),
    challenge: z.string().nullable().optional(),
    expires_at: z.string().nullable().optional(),
    policy_rule_id: z.string().nullable().optional(),
    policy_reason: z.string().nullable().optional(),
  })
  .strict();

export const PolicyDecisionSchema = z
  .object({
    decision: z.enum(["allow", "deny", "require_confirmation"]),
    risk_level: RiskLevelSchema,
    rule_id: z.string(),
    reason: z.string(),
    requires_confirmation: z.boolean().optional(),
    confirmation_ttl_seconds: z.number().int().nullable().optional(),
    allowed_capabilities: z.array(z.string()).optional(),
    denied_capabilities: z.array(z.string()).optional(),
    challenge: z.string().nullable().optional(),
  })
  .strict();

export const EventEnvelopeSchema = z
  .object({
    envelope_version: z.string(),
    event_type: z.string(),
    event_id: z.string(),
    session_id: z.string().nullable().optional(),
    correlation_id: z.string().nullable().optional(),
    causation_id: z.string().nullable().optional(),
    occurred_at: z.string(),
    source: z.enum([
      "core",
      "policy",
      "broker",
      "state_machine",
      "adapter",
      "api",
      "persistence",
      "cli",
    ]),
    payload: z.record(z.unknown()),
  })
  .strict();

export * from "./audio";
export * from "./ai";
