# Graphify Runtime

## Install

```powershell
pwsh -File scripts/install-graphify-runtime.ps1
jarvis-diag graph-runtime-status
```

Pin: `graphifyy==0.9.34` in `config/toolchain/graphify.toml`.

Location: `data/runtime/tools/graphify/` (gitignored). Global Graphify is never used by runtime.

## Build / query

```powershell
jarvis-diag graph-build jarvis
jarvis-diag graph-query jarvis "ToolBroker policy"
jarvis-diag graph-explain jarvis ToolBroker
jarvis-diag graph-path jarvis AiOrchestrator ToolBroker
```

Builds use `extract --code-only --out <candidate>` then atomic promote. Runtime queries read `active/graph.json` via `GraphJsonReader` (no CLI query subprocess).

## Security controls

- `shell=False`, structured argv
- Minimal env; `CURSOR_API_KEY` stripped
- `GRAPHIFY_QUERY_LOG_DISABLE=1` forced
- No `watch`, MCP, `--obsidian`, semantic backends
