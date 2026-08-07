import * as readline from "node:readline";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

type Incoming =
  | { type: "start"; run_id: string; fixture?: string; prompt?: string; model?: string }
  | { type: "cancel"; run_id: string };

type Outgoing = { type: string; payload: Record<string, unknown> };

const __dirname = dirname(fileURLToPath(import.meta.url));
const fixturesDir = join(__dirname, "..", "fixtures");

const active = new Map<string, { cancelled: boolean; timer?: NodeJS.Timeout }>();

function emit(msg: Outgoing): void {
  process.stdout.write(JSON.stringify(msg) + "\n");
}

function loadFixture(name: string): { events: Outgoing[]; delay_ms?: number } {
  const raw = readFileSync(join(fixturesDir, `${name}.json`), "utf8");
  return JSON.parse(raw) as { events: Outgoing[]; delay_ms?: number };
}

async function sleep(ms: number): Promise<void> {
  await new Promise((r) => setTimeout(r, ms));
}

async function runStart(cmd: Extract<Incoming, { type: "start" }>): Promise<void> {
  const state = { cancelled: false, timer: undefined as NodeJS.Timeout | undefined };
  active.set(cmd.run_id, state);

  const fixtureName = cmd.fixture ?? "happy_path";
  if (fixtureName === "timeout") {
    emit({
      type: "model_selected",
      payload: { run_id: cmd.run_id, model_id: cmd.model ?? "sim-balanced" },
    });
    await sleep(30);
    if (state.cancelled) {
      emit({ type: "cancelled", payload: { run_id: cmd.run_id } });
      return;
    }
    emit({ type: "timeout", payload: { run_id: cmd.run_id, reason: "simulated_timeout" } });
    return;
  }
  if (fixtureName === "provider_error") {
    emit({ type: "error", payload: { run_id: cmd.run_id, code: "PROVIDER_ERROR", message: "simulated" } });
    return;
  }

  const fixture = loadFixture(fixtureName);
  emit({
    type: "model_selected",
    payload: { run_id: cmd.run_id, model_id: cmd.model ?? "sim-balanced" },
  });

  for (const event of fixture.events) {
    if (state.cancelled) {
      emit({ type: "cancelled", payload: { run_id: cmd.run_id } });
      return;
    }
    await sleep(fixture.delay_ms ?? 5);
    emit({
      type: event.type,
      payload: { run_id: cmd.run_id, ...event.payload },
    });
  }

  if (state.cancelled) {
    emit({ type: "cancelled", payload: { run_id: cmd.run_id } });
    return;
  }
  emit({
    type: "usage",
    payload: { run_id: cmd.run_id, input_tokens: 12, output_tokens: 34 },
  });
  emit({ type: "done", payload: { run_id: cmd.run_id } });
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });

rl.on("line", (line) => {
  if (!line.trim()) return;
  let cmd: Incoming;
  try {
    cmd = JSON.parse(line) as Incoming;
  } catch {
    emit({ type: "error", payload: { code: "BAD_JSON", message: "invalid ndjson" } });
    return;
  }
  if (cmd.type === "cancel") {
    const st = active.get(cmd.run_id);
    if (st) st.cancelled = true;
    emit({ type: "cancelled", payload: { run_id: cmd.run_id } });
    return;
  }
  if (cmd.type === "start") {
    void runStart(cmd);
  }
});
