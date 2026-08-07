import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));

describe("adapter fixtures", () => {
  it("loads happy_path fixture with tool proposals", () => {
    const raw = JSON.parse(
      readFileSync(join(__dirname, "..", "fixtures", "happy_path.json"), "utf8"),
    );
    expect(Array.isArray(raw.events)).toBe(true);
    expect(raw.events.some((e: { type: string }) => e.type === "tool_proposals")).toBe(true);
  });
});
