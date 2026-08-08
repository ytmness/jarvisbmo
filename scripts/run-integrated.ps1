#Requires -Version 5.1
<#
.SYNOPSIS
  Start Jarvis Core in integrated (real-capable) modes for Conversational UX testing.

.NOTES
  Requires CURSOR_API_KEY for real Cursor. Does not print secrets.
  Browser mode playwright may silently degrade to fake if Chromium is missing —
  check GET /v1/health modes after start.
#>
param(
  [string]$BindHost = "127.0.0.1",
  [int]$Port = 8741
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

$env:JARVIS_WINDOWS_MODE = if ($env:JARVIS_WINDOWS_MODE) { $env:JARVIS_WINDOWS_MODE } else { "real" }
$env:JARVIS_VISION_MODE = if ($env:JARVIS_VISION_MODE) { $env:JARVIS_VISION_MODE } else { "auto" }
$env:JARVIS_BROWSER_MODE = if ($env:JARVIS_BROWSER_MODE) { $env:JARVIS_BROWSER_MODE } else { "playwright" }
$env:JARVIS_GRAPH_MODE = if ($env:JARVIS_GRAPH_MODE) { $env:JARVIS_GRAPH_MODE } else { "graphify" }
$env:JARVIS_MEMORY_MODE = if ($env:JARVIS_MEMORY_MODE) { $env:JARVIS_MEMORY_MODE } else { "markdown" }
$env:JARVIS_CURSOR_MODE = if ($env:JARVIS_CURSOR_MODE) { $env:JARVIS_CURSOR_MODE } else { "real" }
$env:JARVIS_AUDIO_MODE = if ($env:JARVIS_AUDIO_MODE) { $env:JARVIS_AUDIO_MODE } else { "hardware" }
$env:JARVIS_WAKE_MODE = if ($env:JARVIS_WAKE_MODE) { $env:JARVIS_WAKE_MODE } else { "push_to_talk" }
$env:JARVIS_AI_PROFILE = if ($env:JARVIS_AI_PROFILE) { $env:JARVIS_AI_PROFILE } else { "general-assistant" }
$env:JARVIS_VOICE_DEBUG = if ($env:JARVIS_VOICE_DEBUG) { $env:JARVIS_VOICE_DEBUG } else { "1" }

$env:JARVIS_STARTUP_MODE = if ($env:JARVIS_STARTUP_MODE) { $env:JARVIS_STARTUP_MODE } else { "production-like" }

Write-Host "Jarvis integrated modes (env):"
Write-Host "  STARTUP=$($env:JARVIS_STARTUP_MODE)"
Write-Host "  WINDOWS=$($env:JARVIS_WINDOWS_MODE) VISION=$($env:JARVIS_VISION_MODE) BROWSER=$($env:JARVIS_BROWSER_MODE)"
Write-Host "  GRAPH=$($env:JARVIS_GRAPH_MODE) MEMORY=$($env:JARVIS_MEMORY_MODE) CURSOR=$($env:JARVIS_CURSOR_MODE)"
Write-Host "  AUDIO=$($env:JARVIS_AUDIO_MODE) WAKE=$($env:JARVIS_WAKE_MODE) PROFILE=$($env:JARVIS_AI_PROFILE)"
Write-Host ""
Write-Host "Tips:"
Write-Host "  - This script starts jarvis-core (API). For the PTT conversational loop use: jarvis-interactive"
Write-Host "  - Check backends: jarvis-diag runtime-status"
Write-Host "  - Avoid silent fakes in a 'real' session: do not leave JARVIS_*_MODE=fake unset intentionally."
if (-not $env:CURSOR_API_KEY) {
  Write-Warning "CURSOR_API_KEY is not set — Cursor mode will fall back to simulated."
}

$jarvisCore = Get-Command jarvis-core -ErrorAction SilentlyContinue
if ($jarvisCore) {
  & jarvis-core --host $BindHost --port $Port
} else {
  $env:PYTHONPATH = @(
    "$Root\services\jarvis-core\src",
    "$Root\services\audio-engine\src",
    "$Root\packages\contracts\src",
    "$Root\packages\audio-contracts\src",
    "$Root\packages\ai-contracts\src",
    "$Root\packages\state-machine\src",
    "$Root\packages\event-models\src",
    "$Root\packages\tool-sdk\src",
    "$Root\packages\policy-engine\src"
  ) -join ";"
  python -m jarvis_core --host $BindHost --port $Port
}
