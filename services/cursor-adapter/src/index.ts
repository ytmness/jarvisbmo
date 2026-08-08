import * as readline from "node:readline";
import { emit, type Incoming } from "./protocol.js";
import { SimulatedEngine } from "./engines/simulated.js";
import { safeErrorMessage } from "./redact.js";

const mode = (process.env.JARVIS_CURSOR_MODE ?? "simulated").toLowerCase();

type Engine = {
  mode: string;
  status: () => Record<string, unknown>;
  listModels: (refresh?: boolean) => Promise<Record<string, unknown>>;
  createAgent: (cmd: any) => Promise<void>;
  send: (cmd: any) => Promise<void>;
  toolResult: (cmd: any) => Promise<void>;
  sourceResult: (cmd: any) => Promise<void>;
  patchResult: (cmd: any) => Promise<void>;
  cancel: (executionId: string) => Promise<void>;
  dispose: (executionId: string) => Promise<void>;
};

async function loadEngine(): Promise<Engine> {
  if (mode === "real") {
    const { RealEngine } = await import("./engines/real.js");
    return new RealEngine();
  }
  return new SimulatedEngine();
}

const enginePromise = loadEngine();

enginePromise
  .then((engine) => {
    emit({ type: "ready", payload: { protocol: "v2", mode: engine.mode } });
  })
  .catch((err) => {
    emit({
      type: "provider.unavailable",
      payload: { error_code: "ENGINE_LOAD_FAILED", error_message: safeErrorMessage(err) },
    });
    emit({ type: "ready", payload: { protocol: "v2", mode: "unavailable" } });
  });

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
  void handle(cmd).catch((err) => {
    emit({
      type: "error",
      payload: { code: "HANDLER_ERROR", message: safeErrorMessage(err) },
    });
  });
});

async function handle(cmd: Incoming): Promise<void> {
  let engine: Engine;
  try {
    engine = await enginePromise;
  } catch {
    engine = new SimulatedEngine();
  }
  switch (cmd.type) {
    case "hello":
      emit({ type: "ready", payload: { protocol: "v2", mode: engine.mode } });
      return;
    case "status":
      emit({ type: "status", payload: engine.status() });
      return;
    case "models.list": {
      const payload = await engine.listModels(Boolean(cmd.refresh));
      emit({ type: "models", payload });
      return;
    }
    case "agent.create":
      await engine.createAgent(cmd);
      return;
    case "run.send":
      await engine.send(cmd);
      return;
    case "tool.result":
      await engine.toolResult(cmd);
      return;
    case "source.result":
      await engine.sourceResult(cmd);
      return;
    case "patch.result":
      await engine.patchResult(cmd);
      return;
    case "run.cancel":
      await engine.cancel(cmd.execution_id);
      return;
    case "agent.dispose":
      await engine.dispose(cmd.execution_id);
      return;
    case "shutdown":
      rl.close();
      process.exit(0);
      return;
    default:
      emit({ type: "error", payload: { code: "UNKNOWN_COMMAND", message: "unsupported" } });
  }
}
