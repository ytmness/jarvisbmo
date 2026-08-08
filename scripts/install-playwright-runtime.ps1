#Requires -Version 5.1
<#
.SYNOPSIS
  Install the pinned Playwright Chromium runtime into Jarvis data/runtime/tools/playwright-browsers.
.DESCRIPTION
  Uses PLAYWRIGHT_BROWSERS_PATH so personal/global browser installs are never modified.
  Reads the pin from config/toolchain/playwright.toml.
#>
param(
  [string]$RepoRoot = "",
  [string]$VersionOverride = ""
)

$ErrorActionPreference = "Stop"
if (-not $RepoRoot) {
  $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

function Get-TomlValue([string]$Text, [string]$Key) {
  if ($Text -match "(?m)^\s*$([regex]::Escape($Key))\s*=\s*`"([^`"]+)`"") {
    return $Matches[1]
  }
  throw "Missing key '$Key' in playwright.toml"
}

$pinPath = Join-Path $RepoRoot "config\toolchain\playwright.toml"
if (-not (Test-Path $pinPath)) {
  throw "Pin file not found: $pinPath"
}
$pinText = Get-Content -Raw -Path $pinPath
$package = Get-TomlValue $pinText "package"
$version = if ($VersionOverride) { $VersionOverride } else { Get-TomlValue $pinText "version" }

$browsersPath = Join-Path $RepoRoot "data\runtime\tools\playwright-browsers"
$metaDir = Join-Path $browsersPath "metadata"
New-Item -ItemType Directory -Force -Path $browsersPath, $metaDir | Out-Null

$python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
  throw "Repo venv Python missing: $python"
}

$env:PLAYWRIGHT_BROWSERS_PATH = $browsersPath
Write-Host "Installing $package Chromium into $browsersPath"
Write-Host "PLAYWRIGHT_BROWSERS_PATH=$env:PLAYWRIGHT_BROWSERS_PATH"

& $python -m playwright install chromium
if ($LASTEXITCODE -ne 0) { throw "playwright install chromium failed with exit $LASTEXITCODE" }

$verifyPy = @"
import os
os.environ['PLAYWRIGHT_BROWSERS_PATH'] = r'$browsersPath'
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    browser.close()
print('ok')
"@
$verifyOut = & $python -c $verifyPy 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) {
  throw "Chromium launch verification failed: $verifyOut"
}
if ($verifyOut.Trim() -notmatch "ok") {
  throw "Chromium launch verification did not print ok: $verifyOut"
}

$chromiumRevision = $null
$chromiumVersion = $null
try {
  $dirs = Get-ChildItem -Path $browsersPath -Directory -ErrorAction SilentlyContinue
  foreach ($d in $dirs) {
    if ($d.Name -match '^chromium-(\d+)$') {
      $chromiumRevision = $Matches[1]
      break
    }
  }
  # Best-effort version from INSTALLATION_COMPLETE or directory metadata is optional.
  if (Test-Path (Join-Path $browsersPath "chromium-$chromiumRevision")) {
    $chromiumVersion = "chromium-$chromiumRevision"
  }
} catch {
  $chromiumRevision = $null
}

$meta = [ordered]@{
  package = $package
  version = $version
  chromium_revision = $chromiumRevision
  chromium_version = $chromiumVersion
  browsers_path = $browsersPath
  installed_at = (Get-Date).ToUniversalTime().ToString("o")
  verified = $true
  personal_browsers_untouched = $true
}
$metaPath = Join-Path $metaDir "install.json"
$json = ($meta | ConvertTo-Json -Depth 4)
[System.IO.File]::WriteAllText($metaPath, $json, (New-Object System.Text.UTF8Encoding $false))

Write-Host "Verified Chromium launch"
Write-Host "Metadata: $metaPath"
Write-Host "Personal browsers were not modified."
