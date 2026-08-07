import { describe, expect, it } from "vitest";
import { redactObject, safeErrorMessage } from "./redact.js";
import { mapSdkStreamEvent } from "./mapping.js";

describe("redact", () => {
  it("redacts api keys and tokens", () => {
    const out = redactObject({
      api_key: "crsr_secret",
      tool_id: "system.get_status",
      nested: { authorization: "Bearer x" },
    });
    expect(out.api_key).toBe("[REDACTED]");
    expect(out.tool_id).toBe("system.get_status");
    expect((out.nested as Record<string, unknown>).authorization).toBe("[REDACTED]");
  });

  it("scrubs keys from error messages", () => {
    expect(safeErrorMessage(new Error("bad crsr_abc123xyz"))).toContain("[REDACTED]");
  });
});

describe("mapping", () => {
  it("maps assistant text deltas", () => {
    const mapped = mapSdkStreamEvent({
      type: "assistant",
      message: { content: [{ type: "text", text: "hola" }] },
    });
    expect(mapped).toEqual({ type: "response.delta", text: "hola", chars: 4 });
  });

  it("maps thinking without text content", () => {
    const mapped = mapSdkStreamEvent({ type: "thinking", text: "cadena privada" });
    expect(mapped).toEqual({ type: "thinking.signal", chars: "cadena privada".length });
  });
});
