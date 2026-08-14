# Bootstrap local Jarvis Phase 1 environment
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path .python-version)) {
  Set-Content .python-version "3.12.13"
}

uv python install 3.12.13
if (-not (Test-Path .venv)) {
  uv venv --python 3.12.13 .venv
}
uv sync --all-packages --group dev
npm install

New-Item -ItemType Directory -Force -Path data/database, data/logs | Out-Null
& .\.venv\Scripts\python.exe -c "from pathlib import Path; from jarvis_core.persistence import Database; Database(Path('data/database/jarvis.sqlite3')).migrate(); print('db ready')"

Write-Host "Bootstrap complete."
& .\.venv\Scripts\python.exe --version
node --version
