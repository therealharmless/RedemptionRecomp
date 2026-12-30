<#
.SYNOPSIS
Downloads and verifies the pinned portable tools for RedemptionRecomp.

.DESCRIPTION
Installs LLVM/Clang 23.1.7, Ninja 1.13.2, and ReXGlue SDK 0.16.1 into the
tools folder. Each archive is checked against its SHA-256 before extraction.
Existing tools are skipped when they already report the expected version.
Use -VerifyOnly to check existing tools without downloading anything.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup_tools.ps1

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup_tools.ps1 -VerifyOnly

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup_tools.ps1 -Tools ninja,sdk -Destination D:\temp\tools
#>

[CmdletBinding()]
param(
    [string]$Destination = "",

    [string[]]$Tools = @("all"),

    [switch]$VerifyOnly,

    [switch]$Force
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

if (-not $Destination) {
    $Destination = $PSScriptRoot
}

$AllowedTools = @("llvm", "ninja", "sdk")
$Selected = New-Object System.Collections.ArrayList
foreach ($item in $Tools) {
    foreach ($part in ($item -split ",")) {
        $name = $part.Trim().ToLowerInvariant()
        if (-not $name) {
            continue
        }
        if ($name -eq "all") {
            foreach ($allowed in $AllowedTools) {
                if (-not $Selected.Contains($allowed)) {
                    [void]$Selected.Add($allowed)
                }
            }
            continue
        }
        if ($AllowedTools -notcontains $name) {
            Write-Host "ERROR: Unknown tool '$name'. Use all, llvm, ninja, or sdk." -ForegroundColor Red
            exit 2
        }
        if (-not $Selected.Contains($name)) {
            [void]$Selected.Add($name)
        }
    }
}
if ($Selected.Count -eq 0) {
    Write-Host "ERROR: No tools selected." -ForegroundColor Red
    exit 2
}
$Tools = @($Selected.ToArray())

$Specs = [ordered]@{
    llvm = @{
        Name = "LLVM / Clang"
        Version = "23.1.7"
        Url = "https://github.com/llvm/llvm-project/releases/download/llvmorg-23.1.7/clang+llvm-23.1.7-x86_64-pc-windows-msvc.tar.zst"
        Sha256 = "525654af41500b4ead89a02f1657d23fc1351ffb3950a936155fd19bf77c5322"
        Archive = "clang+llvm-23.1.7-x86_64-pc-windows-msvc.tar.zst"
        Exe = "llvm\bin\clang-cl.exe"
        VersionArgs = @("--version")
        VersionPattern = "23\.1\.7"
    }
    ninja = @{
        Name = "Ninja"
        Version = "1.13.2"
        Url = "https://github.com/ninja-build/ninja/releases/download/v1.13.2/ninja-win.zip"
        Sha256 = "07fc8261b42b20e71d1720b39068c2e14ffcee6396b76fb7a795fb460b78dc65"
        Archive = "ninja-win.zip"
        Exe = "ninja\ninja.exe"
        VersionArgs = @("--version")
        VersionPattern = "1\.13\.2"
    }
    sdk = @{
        Name = "ReXGlue SDK"
        Version = "0.16.1"
        Url = "https://github.com/rexglue/rexglue-sdk/releases/download/v0.16.1/rexglue-sdk-0.16.1-win-amd64.zip"
        Sha256 = "f836f889e7d566bf5930a5902f7a863b820a2bba1e056a3199c490fda673cd38"
        Archive = "rexglue-sdk-0.16.1-win-amd64.zip"
        Exe = "rexglue-sdk\win-amd64\bin\rexglue.exe"
        VersionArgs = @("--version")
        VersionPattern = "0\.16\.1"
    }
}

function Get-ToolOutput([string]$ExePath, [string[]]$Arguments) {
    try {
        $output = & $ExePath @Arguments 2>&1 | Out-String
        return $output
    } catch {
        return ""
    }
}

function Test-Tool([string]$Key) {
    $spec = $Specs[$Key]
    $exePath = Join-Path $Destination $spec.Exe
    if (-not (Test-Path $exePath)) {
        return $false
    }
    $output = Get-ToolOutput $exePath $spec.VersionArgs
    return $output -match $spec.VersionPattern
}

function Assert-Tool([string]$Key) {
    $spec = $Specs[$Key]
    if (-not (Test-Tool $Key)) {
        throw "$($spec.Name) $($spec.Version) is not installed correctly at $(Join-Path $Destination $spec.Exe)."
    }
    Write-Host ("  OK: {0} {1}" -f $spec.Name, $spec.Version)
}

function Get-VerifiedArchive([string]$Key, [string]$CacheDir) {
    $spec = $Specs[$Key]
    $archivePath = Join-Path $CacheDir $spec.Archive
    if (Test-Path $archivePath) {
        $existingHash = (Get-FileHash -Path $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($existingHash -eq $spec.Sha256) {
            Write-Host ("  Using cached {0}" -f $spec.Archive)
            return $archivePath
        }
        Write-Host ("  Cached archive hash differs; downloading again")
        Remove-Item -Path $archivePath -Force
    }

    Write-Host ("  Downloading {0} ({1})" -f $spec.Name, $spec.Url)
    $partialPath = "$archivePath.part"
    if (Test-Path $partialPath) {
        Remove-Item -Path $partialPath -Force
    }
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $spec.Url -OutFile $partialPath
        $actualHash = (Get-FileHash -Path $partialPath -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actualHash -ne $spec.Sha256) {
            throw "SHA-256 mismatch for $($spec.Archive): got $actualHash, expected $($spec.Sha256)"
        }
        Move-Item -Path $partialPath -Destination $archivePath -Force
    } catch {
        if (Test-Path $partialPath) {
            Remove-Item -Path $partialPath -Force -ErrorAction SilentlyContinue
        }
        throw
    }
    Write-Host ("  SHA-256 OK: {0}" -f $spec.Sha256)
    return $archivePath
}

function Expand-ZipArchive([string]$ArchivePath, [string]$ExtractDir) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($ArchivePath, $ExtractDir)
}

function Expand-ZstdTarArchive([string]$ArchivePath, [string]$ExtractDir) {
    $systemTar = Join-Path $env:SystemRoot "System32\tar.exe"
    $tarExe = "tar.exe"
    if (Test-Path $systemTar) {
        $tarExe = $systemTar
    }
    & $tarExe -xf $ArchivePath -C $ExtractDir
    if ($LASTEXITCODE -ne 0) {
        throw "tar.exe could not extract $ArchivePath. Use Windows 11 tar.exe (bsdtar with zstd) or extract it manually into $ExtractDir."
    }
}

function Get-SingleSourceRoot([string]$ExtractDir, [string]$RequiredRelativePath) {
    if (Test-Path (Join-Path $ExtractDir $RequiredRelativePath)) {
        return $ExtractDir
    }
    $children = @(Get-ChildItem -Path $ExtractDir -Force)
    $dirs = @($children | Where-Object { $_.PSIsContainer })
    $files = @($children | Where-Object { -not $_.PSIsContainer })
    if ($dirs.Count -eq 1 -and $files.Count -eq 0) {
        $candidate = $dirs[0].FullName
        if (Test-Path (Join-Path $candidate $RequiredRelativePath)) {
            return $candidate
        }
    }
    return $null
}

function Install-Tool([string]$Key, [string]$ArchivePath, [string]$TempRoot) {
    $spec = $Specs[$Key]
    $extractDir = Join-Path $TempRoot ("extract-" + $Key)
    if (Test-Path $extractDir) {
        Remove-Item -Path $extractDir -Recurse -Force
    }
    New-Item -ItemType Directory -Path $extractDir -Force | Out-Null

    Write-Host ("  Extracting {0}" -f $spec.Archive)
    if ($spec.Archive.EndsWith(".zip")) {
        Expand-ZipArchive $ArchivePath $extractDir
    } else {
        Expand-ZstdTarArchive $ArchivePath $extractDir
    }

    if ($Key -eq "ninja") {
        $ninjaFile = Join-Path $extractDir "ninja.exe"
        if (-not (Test-Path $ninjaFile)) {
            $ninjaFile = Get-ChildItem -Path $extractDir -Filter "ninja.exe" -Recurse -File | Select-Object -First 1 -ExpandProperty FullName
        }
        if (-not $ninjaFile -or -not (Test-Path $ninjaFile)) {
            throw "ninja.exe was not found in $ArchivePath"
        }
        $ninjaDir = Join-Path $Destination "ninja"
        New-Item -ItemType Directory -Path $ninjaDir -Force | Out-Null
        Copy-Item -Path $ninjaFile -Destination (Join-Path $ninjaDir "ninja.exe") -Force
    } elseif ($Key -eq "sdk") {
        $source = Get-SingleSourceRoot $extractDir "bin\rexglue.exe"
        if (-not $source) {
            throw "win-amd64 was not found in the ReXGlue SDK archive."
        }
        $target = Join-Path $Destination "rexglue-sdk\win-amd64"
        if (Test-Path $target) {
            Remove-Item -Path $target -Recurse -Force
        }
        New-Item -ItemType Directory -Path $target -Force | Out-Null
        Copy-Item -Path (Join-Path $source "*") -Destination $target -Recurse -Force
    } elseif ($Key -eq "llvm") {
        $source = Get-SingleSourceRoot $extractDir "bin\clang-cl.exe"
        if (-not $source) {
            throw "LLVM bin\clang-cl.exe was not found in the LLVM archive."
        }
        $target = Join-Path $Destination "llvm"
        if (Test-Path $target) {
            Remove-Item -Path $target -Recurse -Force
        }
        New-Item -ItemType Directory -Path $target -Force | Out-Null
        Copy-Item -Path (Join-Path $source "*") -Destination $target -Recurse -Force
    }

    Remove-Item -Path $extractDir -Recurse -Force -ErrorAction SilentlyContinue
    Assert-Tool $Key
}

Write-Host ("Tools destination: {0}" -f $Destination)
if ($VerifyOnly) {
    $ok = $true
    foreach ($key in $Tools) {
        if (Test-Tool $key) {
            Assert-Tool $key
        } else {
            $spec = $Specs[$key]
            Write-Host ("  MISSING: {0} {1} at {2}" -f $spec.Name, $spec.Version, (Join-Path $Destination $spec.Exe))
            $ok = $false
        }
    }
    if (-not $ok) {
        exit 1
    }
    Write-Host "All requested tools passed verification."
    exit 0
}

$TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) "redemptionrecomp-tools"
$CacheDir = Join-Path $TempRoot "cache"
New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
New-Item -ItemType Directory -Path $CacheDir -Force | Out-Null
New-Item -ItemType Directory -Path $Destination -Force | Out-Null

foreach ($key in $Tools) {
    $spec = $Specs[$key]
    Write-Host ""
    Write-Host ("[{0}] {1} {2}" -f $key, $spec.Name, $spec.Version)
    if ((-not $Force) -and (Test-Tool $key)) {
        Write-Host ("  Already installed and verified; skipping. Use -Force to reinstall.")
        continue
    }
    $archive = Get-VerifiedArchive $key $CacheDir
    Install-Tool $key $archive $TempRoot
    Remove-Item -Path $archive -Force -ErrorAction SilentlyContinue
}

Write-Host ""
Write-Host "Tool setup complete. Load them with one of:"
Write-Host "  PowerShell: . .\tools\env.ps1"
Write-Host "  Git Bash:   source tools/env.sh"
Write-Host "  CMD:        call tools\env.cmd"
exit 0
