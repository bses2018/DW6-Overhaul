# Copies the built DW6 Overhaul files into the game folder (default: "DW6 PC").
#
#   powershell -ExecutionPolicy Bypass -File tools\install.ps1 [-GameDir <path>] [-Uninstall]
#
# Installs dinput8.dll (the overhaul) and renodx-dynastywarriors6.addon32 (HDR).
# ReShade itself is not bundled: install it separately (see README).
# Uninstall removes only the files this script adds; settings
# (dw6overhaul.ini) and logs are kept unless -Purge is also given.

param(
  [string]$GameDir,
  [switch]$Uninstall,
  [switch]$Purge
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $GameDir) { $GameDir = Join-Path $root "DW6 PC" }
if (-not (Test-Path (Join-Path $GameDir "DW6_WIN.exe"))) { throw "DW6_WIN.exe not found in $GameDir" }

$files = @{
  "dinput8.dll"                     = Join-Path $root "build\x86\src\Release\dinput8.dll"
  "renodx-dynastywarriors6.addon32" = Join-Path $root "build\dist\renodx-dynastywarriors6.addon32"
}

if ($Uninstall) {
  $names = @($files.Keys)
  if ($Purge) { $names += "dw6overhaul.ini", "dw6overhaul_music.ini", "dw6overhaul.log" }
  foreach ($name in $names) {
    $path = Join-Path $GameDir $name
    if (Test-Path $path) { Remove-Item $path; Write-Host "removed $name" }
  }
  return
}

foreach ($name in $files.Keys) {
  $src = $files[$name]
  if (-not (Test-Path $src)) { Write-Warning "$name not built yet ($src) - skipped"; continue }
  Copy-Item $src (Join-Path $GameDir $name) -Force
  Write-Host "installed $name"
}

if (-not (Test-Path (Join-Path $GameDir "d3d9.dll"))) {
  Write-Host ""
  Write-Host "ReShade is not installed yet. For HDR, install 'ReShade with full add-on support' for"
  Write-Host "DW6_WIN.exe with the Direct3D 9 API (it becomes d3d9.dll). Everything else works without it."
}

# Let the controller drive ReShade's menu (D-pad/A/B) when it is opened (Home,
# or ReShade's LB+RB+Start). The overhaul's own menu is L3+R3 / F10.
# Native height of the tallest active display (Screen.Bounds is DPI-scaled).
$height = (Get-CimInstance Win32_VideoController | Measure-Object CurrentVerticalResolution -Maximum).Maximum
foreach ($ini in @("ReShade.ini", "ReShade2.ini")) {
  $p = Join-Path $GameDir $ini
  if (-not (Test-Path $p)) { continue }
  $text = Get-Content $p -Raw
  if ($text -match '(?m)^GamepadNavigation=') {
    $text = $text -replace '(?m)^GamepadNavigation=.*$', 'GamepadNavigation=1'
  } elseif ($text -match '(?m)^\[INPUT\]') {
    $text = $text -replace '(?m)^\[INPUT\]\r?$', "[INPUT]`r`nGamepadNavigation=1"
  } else {
    $text += "`r`n[INPUT]`r`nGamepadNavigation=1`r`n"
  }
  # A layout saved before the overhaul's page existed leaves that page as a
  # floating window over the Home tab. Clearing the layout makes ReShade
  # rebuild its default one, which docks every add-on page as a tab.
  if ($text -match '(?m)^Window=.+' -and $text -notmatch '\[Window\]\[DW6 Overhaul\]') {
    $text = $text -replace '(?m)^Docking=.*$', 'Docking=' -replace '(?m)^Window=.*$', 'Window='
    Write-Host "reset ReShade window layout in $ini (adds the DW6 Overhaul tab)"
  }
  # ReShade's 13 px default font is unreadable on a 4K screen.
  if ($height -ge 2000 -and $text -match '(?m)^FontSize=13\.0+\r?$') {
    $text = $text -replace '(?m)^FontSize=13\.0+', 'FontSize=26.000000' -replace '(?m)^EditorFontSize=13\.0+', 'EditorFontSize=26.000000'
    Write-Host "raised ReShade font size for a ${height}p screen in $ini"
  }
  Set-Content -Path $p -Value $text -NoNewline -Encoding ascii
  Write-Host "enabled controller navigation in $ini"
}
