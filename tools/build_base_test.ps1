<#
.SYNOPSIS
Builds a separate base-game boot test without TU9 generated code.

.DESCRIPTION
ReXGlue verifies that the game executable matches the generated code. The main
boot-test build is translated from the TU9-patched executable, so it cannot run
the unpatched base default.xex. This helper copies the project files to the
ignored folder boot-test\logs\base-project, hardlinks the base game files
(without default.xexp), runs codegen, and builds the base executable there.
Existing saves and caches from the main Debug build are copied when present.

Use tools\play.ps1 -Mode base or tools\run_smoke_test.ps1 -Mode base afterward.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\build_base_test.ps1
#>

[CmdletBinding()]
param(
    [switch]$Force
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$MainBoot = Join-Path $RepoRoot "boot-test"
$ToolsDir = Join-Path $RepoRoot "tools"
$OutRoot = Join-Path $MainBoot "logs\base-project"
$OutBoot = Join-Path $OutRoot "boot-test"
$BaseExe = Join-Path $OutBoot "out\build\win-amd64\Debug\RedemptionRecomp.exe"
$MainAssets = Join-Path $MainBoot "assets"

function Stop-WithError([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 2
}

if (-not (Test-Path (Join-Path $MainAssets "default.xex"))) {
    Stop-WithError "Missing boot-test/assets/default.xex."
}
foreach ($tool in @("llvm\bin\clang-cl.exe", "ninja\ninja.exe", "rexglue-sdk\win-amd64\bin\rexglue.exe")) {
    if (-not (Test-Path (Join-Path $ToolsDir $tool))) {
        Stop-WithError "Missing tool tools/$tool. Run tools\setup_tools.ps1 first."
    }
}

if ((-not $Force) -and (Test-Path $BaseExe)) {
    Write-Host "Base build already exists: $BaseExe"
    Write-Host "Use -Force to rebuild."
    exit 0
}

Write-Host "Preparing base build folder: $OutRoot"
if (-not (Test-Path $OutBoot)) {
    New-Item -ItemType Directory -Path $OutBoot -Force | Out-Null
}
foreach ($file in @("CMakeLists.txt", "CMakePresets.json", "RedemptionRecomp_manifest.toml")) {
    Copy-Item -Path (Join-Path $MainBoot $file) -Destination (Join-Path $OutBoot $file) -Force
}
$srcOut = Join-Path $OutBoot "src"
if (Test-Path $srcOut) {
    Remove-Item -Path $srcOut -Recurse -Force
}
Copy-Item -Path (Join-Path $MainBoot "src") -Destination $srcOut -Recurse -Force

$assetsOut = Join-Path $OutBoot "assets"
if (-not (Test-Path $assetsOut)) {
    New-Item -ItemType Directory -Path $assetsOut -Force | Out-Null
}
Get-ChildItem -Path $assetsOut -File -Force -ErrorAction SilentlyContinue | Remove-Item -Force
$baseFiles = Get-ChildItem -Path $MainAssets -File | Where-Object {
    $_.Name -ne "default.xexp" -and $_.Name -ne "default.xexpp"
}
foreach ($file in $baseFiles) {
    New-Item -ItemType HardLink -Path (Join-Path $assetsOut $file.Name) -Target $file.FullName | Out-Null
}
if (-not (Test-Path (Join-Path $assetsOut "default.xex"))) {
    Stop-WithError "Base assets are missing default.xex."
}
if (Test-Path (Join-Path $assetsOut "default.xexp")) {
    Stop-WithError "Base assets must not contain default.xexp."
}

$env:PATH = "$(Join-Path $ToolsDir 'llvm\bin');$(Join-Path $ToolsDir 'ninja');$(Join-Path $ToolsDir 'rexglue-sdk\win-amd64\bin');$env:PATH"
$sdkPath = Join-Path $ToolsDir "rexglue-sdk\win-amd64"
$env:CMAKE_PREFIX_PATH = "$sdkPath;$env:CMAKE_PREFIX_PATH"

Write-Host "Base codegen (unpatched default.xex, no title update) ..."
Push-Location $OutBoot
try {
    & rexglue codegen
    if ($LASTEXITCODE -ne 0) {
        throw "rexglue codegen failed with exit code $LASTEXITCODE"
    }
    Write-Host "Configuring base build ..."
    & cmake --preset win-amd64
    if ($LASTEXITCODE -ne 0) {
        throw "cmake configure failed with exit code $LASTEXITCODE"
    }
    Write-Host "Building base Debug executable ..."
    & cmake --build --preset win-amd64-debug -j 6
    if ($LASTEXITCODE -ne 0) {
        throw "cmake build failed with exit code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}

if (-not (Test-Path $BaseExe)) {
    Stop-WithError "Base build finished without producing $BaseExe."
}

$mainUser = Join-Path $MainBoot "out\build\win-amd64\Debug\user"
$baseUser = Join-Path $OutBoot "out\build\win-amd64\Debug\user"
if (Test-Path $mainUser) {
    if (Test-Path $baseUser) {
        Remove-Item -Path $baseUser -Recurse -Force
    }
    Copy-Item -Path $mainUser -Destination $baseUser -Recurse -Force
    Write-Host "Copied existing saves and shader cache into the base build."
}

Write-Host ""
Write-Host "Base build ready: $BaseExe"
Write-Host "GUI build output from base codegen is expected. Use tools\play.ps1 -Mode base or tools\run_smoke_test.ps1 -Mode base."
exit 0
