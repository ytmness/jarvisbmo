#Requires -Version 5.1
<#
.SYNOPSIS
  Remove only the Jarvis-isolated Playwright Chromium browser cache.
#>
param(
  [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"
if (-not $RepoRoot) {
  $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

$browsersPath = Join-Path $RepoRoot "data\runtime\tools\playwright-browsers"

if (Test-Path $browsersPath) {
  Remove-Item -Recurse -Force $browsersPath
  Write-Host "Removed $browsersPath"
} else {
  Write-Host "Playwright browsers path already absent: $browsersPath"
}

Write-Host "Personal browsers were not modified."
