# Builds renodx-dynastywarriors6.addon32 (the DW6 Overhaul HDR addon).
#
# The addon source lives in src/hdr; RenoDX discovers addons under its own
# src/games, so this copies the folder (plus the overhaul's public API header)
# there, configures RenoDX's vs-x86 preset once, and builds only this target.
#
#   powershell -ExecutionPolicy Bypass -File tools\build_hdr_addon.ps1 [-Config Release|Debug]

param([string]$Config = "Release")
$ErrorActionPreference = "Stop"

$root   = Split-Path -Parent $PSScriptRoot
$renodx = Join-Path $root "external\renodx"
$dest   = Join-Path $renodx "src\games\dynastywarriors6"

if (-not (Test-Path (Join-Path $renodx "external\reshade\include\reshade.hpp"))) {
  Write-Host "Fetching RenoDX build dependencies..."
  git -C $renodx submodule update --init --depth 1 external/reshade external/Detours external/minhook external/json external/frozen external/gtl
  git -C (Join-Path $renodx "external\reshade") submodule update --init --depth 1 deps/imgui
}

if (-not (Test-Path (Join-Path $renodx "bin\slangc.exe"))) {
  Write-Host "Installing RenoDX shader tools (Slang, DXC) into external\renodx\bin..."
  Push-Location $renodx   # the setup script creates bin under the current directory
  try { & (Join-Path $renodx "scripts\setup-dev-env.ps1") -Install -Tools slang, dxc } finally { Pop-Location }
}

if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
New-Item -ItemType Directory -Force $dest | Out-Null
Copy-Item (Join-Path $root "src\hdr\*") $dest -Recurse
Copy-Item (Join-Path $root "include\dw6ov_api.h") $dest

$build = Join-Path $renodx "build32.vs"
if (-not (Test-Path (Join-Path $build "CMakeCache.txt"))) {
  cmake -S $renodx --preset vs-x86
  if ($LASTEXITCODE -ne 0) { throw "configure failed" }
} else {
  # Re-glob so new or renamed shader files are picked up.
  cmake $build
  if ($LASTEXITCODE -ne 0) { throw "reconfigure failed" }
}

cmake --build $build --config $Config --target dynastywarriors6 --parallel
if ($LASTEXITCODE -ne 0) { throw "build failed" }

$out = Get-ChildItem -Recurse $build -Filter "renodx-dynastywarriors6.addon32" | Sort-Object LastWriteTime | Select-Object -Last 1
$dist = Join-Path $root "build\dist"
New-Item -ItemType Directory -Force $dist | Out-Null
Copy-Item $out.FullName $dist
Write-Host "Built $($out.FullName) -> $dist"
