<#
.SYNOPSIS
Apply the RedemptionRecomp Xenos performance patch to ReXGlue 0.16.1 sources and build the patched D3D12 Xenos module.

.DESCRIPTION
The script needs a full ReXGlue v0.16.1 source checkout (tag v0.16.1) with all
Git submodules initialized. It applies
patches\rexglue-sdk-0.16.1-rdr1-xenos-opt.patch when the patch is not already
applied, configures the SDK with its win-amd64 preset, builds the
rexgpu-xenos-d3d12 target, and copies the resulting DLL into the RedemptionRecomp
build output folder. The script does not replace other SDK DLLs.

.PARAMETER SdkSource
Path to the ReXGlue v0.16.1 source checkout.

.PARAMETER Config
Build configuration: Release (default) or RelWithDebInfo.

.PARAMETER TargetDir
Folder that receives the patched DLL. Defaults to
boot-test\out\build\win-amd64\<Config> under the repository root.

.PARAMETER SkipPatch
Build the source tree without applying or checking the project patch.

.PARAMETER CheckOnly
Run the source, patch, submodule, and tool checks and print the commands without
configuring or building.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\build_xenos_patch.ps1 -SdkSource C:\src\rexglue-sdk

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\build_xenos_patch.ps1 -SdkSource C:\src\rexglue-sdk -Config RelWithDebInfo -CheckOnly
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$SdkSource,

    [ValidateSet("Release", "RelWithDebInfo")]
    [string]$Config = "Release",

    [string]$TargetDir = "",

    [switch]$SkipPatch,

    [switch]$CheckOnly
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"

function Stop-WithError([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 2
}

function Resolve-FullPath([string]$Path) {
    if ([System.IO.Path]::IsPathRooted($Path)) {
        return [System.IO.Path]::GetFullPath($Path)
    }
    return [System.IO.Path]::GetFullPath((Join-Path (Get-Location).Path $Path))
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
$PatchFile = Join-Path $RepoRoot "patches\rexglue-sdk-0.16.1-rdr1-xenos-opt.patch"
$SdkSource = Resolve-FullPath $SdkSource

if ($TargetDir.Trim().Length -eq 0) {
    $TargetDir = Join-Path $RepoRoot "boot-test\out\build\win-amd64\$Config"
}
$TargetDir = Resolve-FullPath $TargetDir

if (-not (Test-Path -LiteralPath (Join-Path $SdkSource "CMakePresets.json"))) {
    Stop-WithError "ReXGlue source not found at $SdkSource (missing CMakePresets.json)."
}
if (-not (Test-Path -LiteralPath (Join-Path $SdkSource ".git"))) {
    Stop-WithError "The SDK source folder must be a Git checkout: $SdkSource"
}
if (-not $SkipPatch -and -not (Test-Path -LiteralPath $PatchFile)) {
    Stop-WithError "Patch file not found: $PatchFile"
}

$git = Get-Command git -ErrorAction SilentlyContinue
if (-not $git) {
    Stop-WithError "git was not found on PATH."
}

$missingSubmodules = @()
$submoduleStatus = & git -C $SdkSource submodule status 2>$null
if ($LASTEXITCODE -ne 0) {
    Stop-WithError "git submodule status failed in $SdkSource"
}
foreach ($line in $submoduleStatus) {
    if ($line -match "^\s*-\S+\s+(\S+)") {
        $missingSubmodules += $Matches[1]
    }
}
if ($missingSubmodules.Count -gt 0) {
    Stop-WithError ("SDK submodules are not initialized: " + ($missingSubmodules -join ", ") +
        ". Run 'git -C `"$SdkSource`" submodule update --init --recursive' first.")
}

if (-not $SkipPatch) {
    & git -C $SdkSource apply --reverse --check $PatchFile 2>$null | Out-Null
    $alreadyApplied = ($LASTEXITCODE -eq 0)
    if ($alreadyApplied) {
        Write-Host "Patch is already applied: $PatchFile"
    }
    else {
        & git -C $SdkSource apply --check $PatchFile
        if ($LASTEXITCODE -ne 0) {
            Stop-WithError "The patch does not apply cleanly to $SdkSource. Use a clean ReXGlue v0.16.1 checkout."
        }
        if (-not $CheckOnly) {
            & git -C $SdkSource apply $PatchFile
            if ($LASTEXITCODE -ne 0) {
                Stop-WithError "git apply failed."
            }
            Write-Host "Applied patch: $PatchFile"
        }
        else {
            Write-Host "Patch applies cleanly: $PatchFile"
        }
    }
}

$toolDirs = @(
    (Join-Path $RepoRoot "tools\llvm\bin"),
    (Join-Path $RepoRoot "tools\ninja"),
    (Join-Path $RepoRoot "tools\rexglue-sdk\win-amd64\bin")
)
foreach ($dir in $toolDirs) {
    if (Test-Path -LiteralPath $dir) {
        $env:PATH = "$dir;$env:PATH"
    }
}
foreach ($tool in @("cmake", "clang", "clang++")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Stop-WithError "$tool was not found on PATH after adding the repository tool folders."
    }
}

$buildDir = Join-Path $SdkSource "out\build\win-amd64"
$dllName = if ($Config -eq "Release") { "rexgpu-xenos-d3d12.dll" } else { "rexgpu-xenos-d3d12rd.dll" }

Write-Host "SDK source: $SdkSource"
Write-Host "Build folder: $buildDir"
Write-Host "Target DLL: $dllName -> $TargetDir"
Write-Host "Commands:"
Write-Host "  cmake --preset win-amd64"
Write-Host "  cmake --build out/build/win-amd64 --config $Config --target rexgpu-xenos-d3d12 -j 6"

if ($CheckOnly) {
    Write-Host "CheckOnly: no build was started."
    exit 0
}

Push-Location $SdkSource
try {
    & cmake --preset win-amd64
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "CMake configure failed."
    }
    & cmake --build "out\build\win-amd64" --config $Config --target rexgpu-xenos-d3d12 -j 6
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "CMake build failed."
    }
}
finally {
    Pop-Location
}

$dllCandidates = @(
    (Join-Path $buildDir "$Config\$dllName"),
    (Join-Path $buildDir "$dllName")
)
$dllPath = $null
foreach ($candidate in $dllCandidates) {
    if (Test-Path -LiteralPath $candidate) {
        $dllPath = $candidate
        break
    }
}
if (-not $dllPath) {
    $searchNames = @($dllName)
    if ($Config -eq "RelWithDebInfo") {
        $searchNames += "rexgpu-xenos-d3d12.dll"
    }
    foreach ($name in $searchNames) {
        $found = Get-ChildItem -LiteralPath $buildDir -Recurse -Filter $name -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -notmatch "\\CMakeFiles\\" } | Select-Object -First 1
        if ($found) {
            $dllPath = $found.FullName
            break
        }
    }
}
if (-not $dllPath) {
    Stop-WithError "The build finished but $dllName was not found under $buildDir."
}
if (-not (Test-Path -LiteralPath $TargetDir)) {
    New-Item -ItemType Directory -Path $TargetDir -Force | Out-Null
}

$destination = Join-Path $TargetDir $dllName
Copy-Item -LiteralPath $dllPath -Destination $destination -Force
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $destination).Hash.ToLowerInvariant()
Write-Host "Copied $dllPath"
Write-Host "Installed $destination"
Write-Host "SHA-256: $hash"
