# Structural Graphify extract (code-only, no embeddings)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
graphify extract . --mode deep --code-only
Write-Host "Graphify extract complete. Artifacts in graphify-out/ (gitignored)."
