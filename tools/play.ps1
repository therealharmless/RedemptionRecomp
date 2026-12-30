<#
.SYNOPSIS
Launches RedemptionRecomp with the tested input preset.

.DESCRIPTION
Uses the keyboard as an Xbox controller (hid.mnk_mode=true). Hold keys for
about 0.5 to 0.7 seconds. Return is Start, Space is A, and Backspace is B.
Use -MousePad for the tested mouse-button mapping: LMB=Start, RMB=A, MMB=B.

In auto mode the script uses TU9 when assets\default.xexp and the files in
title-update\tu9-altpatch exist. Otherwise it runs the separate base build
created by tools\build_base_test.ps1, because ReXGlue rejects the base
executable with TU9 generated code.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\play.ps1

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\play.ps1 -MousePad

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\play.ps1 -Mode base
#>

[CmdletBinding()]
param(
    [ValidateSet("auto", "tu9", "base")]
    [string]$Mode = "auto",

    [switch]$MousePad,

    [string]$ExtraArgs = "",

    [switch]$DryRun
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BootDir = Join-Path $RepoRoot "boot-test"
$Exe = Join-Path $BootDir "out\build\win-amd64\Debug\RedemptionRecomp.exe"
$BaseProjectBoot = Join-Path $BootDir "logs\base-project\boot-test"
$BaseExe = Join-Path $BaseProjectBoot "out\build\win-amd64\Debug\RedemptionRecomp.exe"
$AssetsDir = Join-Path $BootDir "assets"
$UpdateRel = "title-update/tu9-altpatch"
$UpdateDir = Join-Path $BootDir "title-update\tu9-altpatch"

function Stop-WithError([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 2
}

if (-not (Test-Path $Exe)) {
    Stop-WithError "Missing build: $Exe. Build the project first."
}
if (-not (Test-Path (Join-Path $AssetsDir "default.xex"))) {
    Stop-WithError "Missing boot-test/assets/default.xex."
}

$assetsXexp = Join-Path $AssetsDir "default.xexp"
$tu9Files = @(
    $assetsXexp,
    (Join-Path $UpdateDir "default.xexp"),
    (Join-Path $UpdateDir "dlcpatch0_xenon.rpf"),
    (Join-Path $UpdateDir "patch0_xenon.rpf")
)
$tu9Ready = $true
foreach ($path in $tu9Files) {
    if (-not (Test-Path $path)) {
        $tu9Ready = $false
    }
}

if ($Mode -eq "auto") {
    if ($tu9Ready) {
        $Mode = "tu9"
    } else {
        $Mode = "base"
    }
}
if ($Mode -eq "tu9" -and -not $tu9Ready) {
    Stop-WithError "TU9 files are incomplete. Run tools\prepare_tu9.py or use -Mode base."
}

$gameRootRel = "assets"
$RunDir = $BootDir
$RunExe = $Exe
$argsList = @(
    "--runtime.title_memory_mb=0",
    "--hid.mnk_mode=true"
)

if ($Mode -eq "tu9") {
    $argsList += "--title.update_root=$UpdateRel"
    Write-Host "Using Title Update 9 (0.0.9.1) with the repaired patch0_xenon.rpf."
} else {
    if ((-not (Test-Path $BaseExe)) -or (-not (Test-Path (Join-Path $BaseProjectBoot "assets\default.xex")))) {
        Stop-WithError "Base build not found. Run tools\build_base_test.ps1 first, or provide TU9 files."
    }
    if (Test-Path (Join-Path $BaseProjectBoot "assets\default.xexp")) {
        Stop-WithError "Base build assets contain default.xexp. Rebuild with tools\build_base_test.ps1 -Force."
    }
    $RunDir = $BaseProjectBoot
    $RunExe = $BaseExe
    Write-Host "Using base game build (no title update)."
}

$argsList = @("--title.game_root=$gameRootRel") + $argsList
if ($MousePad) {
    $argsList += @(
        "--hid.background_input=true",
        "--hid.keybind_start=LMB",
        "--hid.keybind_a=RMB",
        "--hid.keybind_b=MMB"
    )
    Write-Host "Input preset: LMB=Start, RMB=A, MMB=B (hold about 0.5 to 0.7 seconds)."
} else {
    Write-Host "Input preset: Return=Start, Space=A, Backspace=B (hold about 0.5 to 0.7 seconds)."
}

$extra = @()
if ($ExtraArgs.Trim().Length -gt 0) {
    $extra = $ExtraArgs.Trim() -split "\s+"
}
$finalArgs = $argsList + $extra

Write-Host ("Game root: {0}" -f $gameRootRel)
Write-Host ("Running: {0} {1}" -f $RunExe, ($finalArgs -join " "))
if ($DryRun) {
    Write-Host "Dry run complete. No game process was started."
    exit 0
}

Push-Location $RunDir
try {
    & $RunExe @finalArgs
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
