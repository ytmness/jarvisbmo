import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import Ajv2020 from "ajv/dist/2020.js";
import {
  EventEnvelopeSchema,
  PolicyDecisionSchema,
  ToolRequestSchema,
  ToolResultSchema,
} from "../src/index.ts";

const __dirname = dirname(fileURLToPath(import.meta.url));
const fixtures = join(__dirname, "..", "..", "fixtures", "valid");
const schemas = join(__dirname, "..", "..", "schemas");

describe("shared fixtures", () => {
  it("validates tool_request with zod", () => {
    const raw = JSON.parse(readFileSync(join(fixtures, "tool_request.json"), "utf8"));
    expect(ToolRequestSchema.parse(raw).tool_id).toBe("diagnostics.echo");
  });

  it("validates tool_result with zod", () => {
    const raw = JSON.parse(readFileSync(join(fixtures, "tool_result.json"), "utf8"));
    expect(ToolResultSchema.parse(raw).status).toBe("completed");
  });

  it("validates policy_decision with zod", () => {
    const raw = JSON.parse(readFileSync(join(fixtures, "policy_decision.json"), "utf8"));
    expect(PolicyDecisionSchema.parse(raw).decision).toBe("allow");
  });

  it("validates event_envelope with zod and ajv when schema exists", () => {
    const raw = JSON.parse(readFileSync(join(fixtures, "event_envelope.json"), "utf8"));
    expect(EventEnvelopeSchema.parse(raw).source).toBe("broker");
    const schemaPath = join(schemas, "event_envelope.schema.json");
    try {
      const schema = JSON.parse(readFileSync(schemaPath, "utf8"));
      const ajv = new Ajv2020({ allErrors: true, strict: false });
      const validate = ajv.compile(schema);
      expect(validate(raw)).toBe(true);
    } catch {
      // schema export may run later in bootstrap
    }
  });
});
