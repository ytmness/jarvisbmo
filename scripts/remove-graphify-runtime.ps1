#Requires -Version 5.1
<#
.SYNOPSIS
  Remove only the Jarvis-isolated Graphify runtime install.
#>
param(
  [string]$RepoRoot = "",
  [switch]$IncludeEval
)

$ErrorActionPreference = "Stop"
if (-not $RepoRoot) {
  $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

$toolRoot = Join-Path $RepoRoot "data\runtime\tools\graphify"
$evalRoot = Join-Path $RepoRoot "data\runtime\tools\graphify-eval"

if (Test-Path $toolRoot) {
  Remove-Item -Recurse -Force $toolRoot
  Write-Host "Removed $toolRoot"
} else {
  Write-Host "Runtime tool root already absent: $toolRoot"
}

if ($IncludeEval -and (Test-Path $evalRoot)) {
  Remove-Item -Recurse -Force $evalRoot
  Write-Host "Removed $evalRoot"
}

Write-Host "Global Graphify was not modified."
