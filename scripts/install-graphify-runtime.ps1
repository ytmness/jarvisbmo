#Requires -Version 5.1
<#
.SYNOPSIS
  Install the pinned Graphify runtime into Jarvis data/runtime/tools/graphify.
.DESCRIPTION
  Uses UV_TOOL_DIR / UV_TOOL_BIN_DIR so the global Graphify install is never modified.
  Reads the pin from config/toolchain/graphify.toml.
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
  throw "Missing key '$Key' in graphify.toml"
}

$pinPath = Join-Path $RepoRoot "config\toolchain\graphify.toml"
if (-not (Test-Path $pinPath)) {
  throw "Pin file not found: $pinPath"
}
$pinText = Get-Content -Raw -Path $pinPath
$package = Get-TomlValue $pinText "package"
$version = if ($VersionOverride) { $VersionOverride } else { Get-TomlValue $pinText "version" }
$executable = Get-TomlValue $pinText "executable"

$toolRoot = Join-Path $RepoRoot "data\runtime\tools\graphify"
$envDir = Join-Path $toolRoot "env"
$binDir = Join-Path $toolRoot "bin"
$metaDir = Join-Path $toolRoot "metadata"

New-Item -ItemType Directory -Force -Path $envDir, $binDir, $metaDir | Out-Null

$env:UV_TOOL_DIR = $envDir
$env:UV_TOOL_BIN_DIR = $binDir

Write-Host "Installing $package==$version into $toolRoot"
Write-Host "UV_TOOL_DIR=$env:UV_TOOL_DIR"
Write-Host "UV_TOOL_BIN_DIR=$env:UV_TOOL_BIN_DIR"

cmd /c "uv tool uninstall $package >nul 2>&1"
& uv tool install "${package}==${version}"
if ($LASTEXITCODE -ne 0) { throw "uv tool install failed with exit $LASTEXITCODE" }

$exeName = if ($env:OS -match "Windows") { "$executable.exe" } else { $executable }
$exePath = Join-Path $binDir $exeName
if (-not (Test-Path $exePath)) {
  throw "Expected executable missing: $exePath"
}

$verOut = & $exePath --version 2>&1 | Out-String
$verOut = $verOut.Trim()
if ($verOut -notmatch [regex]::Escape($version)) {
  throw "Version mismatch. Expected $version, got: $verOut"
}

$hash = (Get-FileHash -Algorithm SHA256 -Path $exePath).Hash
$meta = [ordered]@{
  package = $package
  version = $version
  executable = $exePath
  installed_at = (Get-Date).ToUniversalTime().ToString("o")
  install_source = "uv tool"
  uv_tool_dir = $envDir
  uv_tool_bin_dir = $binDir
  sha256 = $hash
  verified = $true
  global_path_unused = $true
}
$metaPath = Join-Path $metaDir "install.json"
$json = ($meta | ConvertTo-Json -Depth 4)
[System.IO.File]::WriteAllText($metaPath, $json, (New-Object System.Text.UTF8Encoding $false))

Write-Host "Verified: $verOut"
Write-Host "Metadata: $metaPath"
Write-Host "Global Graphify was not modified."
