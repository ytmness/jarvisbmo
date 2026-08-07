#Requires -Version 5.1
<#
.SYNOPSIS
  Install a Graphify version into an isolated eval environment.
#>
param(
  [Parameter(Mandatory = $true)][string]$Version,
  [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"
if (-not $RepoRoot) {
  $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}
$package = "graphifyy"
$evalRoot = Join-Path $RepoRoot "data\runtime\tools\graphify-eval\$Version"
$envDir = Join-Path $evalRoot "env"
$binDir = Join-Path $evalRoot "bin"
$metaDir = Join-Path $evalRoot "metadata"
$outRoot = Join-Path $evalRoot "out"

New-Item -ItemType Directory -Force -Path $envDir, $binDir, $metaDir, $outRoot | Out-Null

$env:UV_TOOL_DIR = $envDir
$env:UV_TOOL_BIN_DIR = $binDir

Write-Host "Installing $package==$Version into $evalRoot"
cmd /c "uv tool uninstall $package >nul 2>&1"
& uv tool install "${package}==${Version}"
if ($LASTEXITCODE -ne 0) { throw "uv tool install failed" }

$exe = Join-Path $binDir "graphify.exe"
$verOut = (& $exe --version 2>&1 | Out-String).Trim()
if ($verOut -notmatch [regex]::Escape($Version)) {
  throw "Version mismatch: $verOut"
}
$hash = (Get-FileHash -Algorithm SHA256 -Path $exe).Hash
@{
  package = $package
  version = $Version
  executable = $exe
  sha256 = $hash
  installed_at = (Get-Date).ToUniversalTime().ToString("o")
  verified = $true
} | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $metaDir "install.json")

Write-Host "OK $verOut @ $exe"
