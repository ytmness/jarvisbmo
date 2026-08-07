# Start Jarvis core on loopback
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$hostName = "127.0.0.1"
$port = 8741
& .\.venv\Scripts\jarvis-core.exe --host $hostName --port $port
