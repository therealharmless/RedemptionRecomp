<#
.SYNOPSIS
Runs the RedemptionRecomp boot smoke test and saves screenshots and a summary.

.DESCRIPTION
Launches the Debug build, drives the existing save from the title screen to
town with held mouse inputs, opens and closes the pause menu, and checks the
log for GPU or crash errors. Screenshots are saved for visual review.

The test uses a real desktop window and moves the pointer. Close other apps
before using it. Run it from an interactive desktop, not a service. It needs an
existing single-player save: TU9 shows the game selection screen and Accept
loads the save, while base mode loads the save directly from Single Player.

.PARAMETER Mode
tu9 uses assets\default.xexp and title-update\tu9-altpatch. base uses the
separate base build under logs\base-project created by build_base_test.ps1,
because ReXGlue rejects base default.xex with TU9 generated code.

.PARAMETER Runs
Number of back-to-back runs.

.PARAMETER DryRun
Checks files and prints the plan. Does not start the game or move the pointer.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_smoke_test.ps1 -Mode tu9 -Runs 2

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_smoke_test.ps1 -Mode base -DryRun
#>

[CmdletBinding()]
param(
    [ValidateSet("tu9", "base")]
    [string]$Mode = "tu9",

    [ValidateRange(1, 20)]
    [int]$Runs = 1,

    [ValidateRange(5, 600)]
    [int]$TitleWaitSeconds = 38,

    [ValidateRange(60, 1800)]
    [int]$IntroWaitSeconds = 405,

    [ValidateRange(5, 1800)]
    [int]$PostResumeSeconds = 45,

    [switch]$DryRun
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BootDir = Join-Path $RepoRoot "boot-test"
$Exe = Join-Path $BootDir "out\build\win-amd64\Debug\RedemptionRecomp.exe"
$AssetsDir = Join-Path $BootDir "assets"
$LogsDir = Join-Path $BootDir "logs"
$UpdateRel = "title-update/tu9-altpatch"
$UpdateDir = Join-Path $BootDir "title-update\tu9-altpatch"
$ReXLogDir = Join-Path $BootDir "out\build\win-amd64\Debug\logs"
$StageStamp = Get-Date -Format "yyyyMMdd-HHmmss"

function Stop-WithError([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 2
}

$BaseProjectBoot = Join-Path $BootDir "logs\base-project\boot-test"
$BaseExe = Join-Path $BaseProjectBoot "out\build\win-amd64\Debug\RedemptionRecomp.exe"
$RunDir = $BootDir
$RunExe = $Exe
$ReXLogDir = Join-Path $BootDir "out\build\win-amd64\Debug\logs"
$RexLogRelPrefix = "boot-test/out/build/win-amd64/Debug/logs/"
$LaunchExeRel = "boot-test/out/build/win-amd64/Debug/RedemptionRecomp.exe"

# Requirements.
if (-not (Test-Path $Exe)) {
    Stop-WithError "Missing build: $Exe. Build the project first."
}
if (-not (Test-Path (Join-Path $AssetsDir "default.xex"))) {
    Stop-WithError "Missing boot-test/assets/default.xex. Copy your own game files first."
}
if (-not (Test-Path $LogsDir)) {
    New-Item -ItemType Directory -Path $LogsDir | Out-Null
}

$GameRootRel = "assets"
if ($Mode -eq "tu9") {
    $required = @(
        (Join-Path $AssetsDir "default.xexp"),
        (Join-Path $UpdateDir "default.xexp"),
        (Join-Path $UpdateDir "dlcpatch0_xenon.rpf"),
        (Join-Path $UpdateDir "patch0_xenon.rpf")
    )
    foreach ($path in $required) {
        if (-not (Test-Path $path)) {
            Stop-WithError "Missing TU9 file: $path. Run tools\prepare_tu9.py first."
        }
    }
} else {
    if (-not (Test-Path $BaseExe)) {
        Stop-WithError "Missing base build: $BaseExe. Run tools\build_base_test.ps1 first."
    }
    $baseAssets = Join-Path $BaseProjectBoot "assets"
    if (-not (Test-Path (Join-Path $baseAssets "default.xex"))) {
        Stop-WithError "Missing base assets: $baseAssets\default.xex. Run tools\build_base_test.ps1 first."
    }
    if (Test-Path (Join-Path $baseAssets "default.xexp")) {
        Stop-WithError "Base assets must not contain default.xexp. Rebuild with tools\build_base_test.ps1 -Force."
    }
    $RunDir = $BaseProjectBoot
    $RunExe = $BaseExe
    $ReXLogDir = Join-Path $BaseProjectBoot "out\build\win-amd64\Debug\logs"
    $RexLogRelPrefix = "boot-test/logs/base-project/boot-test/out/build/win-amd64/Debug/logs/"
    $LaunchExeRel = "boot-test/logs/base-project/boot-test/out/build/win-amd64/Debug/RedemptionRecomp.exe"
}

$ArgList = @(
    "--title.game_root=$GameRootRel",
    "--runtime.title_memory_mb=0",
    "--hid.mnk_mode=true",
    "--hid.background_input=true",
    "--hid.keybind_start=LMB",
    "--hid.keybind_a=RMB",
    "--hid.keybind_b=MMB"
)
if ($Mode -eq "tu9") {
    $ArgList += "--title.update_root=$UpdateRel"
}

$totalSeconds = $TitleWaitSeconds + 15 + 8 + $IntroWaitSeconds + 20 + 10 + $PostResumeSeconds
Write-Host ("Smoke mode: {0}; runs: {1}; game root: {2}" -f $Mode, $Runs, $GameRootRel)
Write-Host ("Arguments: {0}" -f ($ArgList -join " "))
Write-Host ("Expected time per run: about {0:N0} seconds plus screenshots" -f $totalSeconds)

if ($DryRun) {
    Write-Host "Dry run complete. No game process was started."
    exit 0
}

$existing = Get-Process -Name "RedemptionRecomp" -ErrorAction SilentlyContinue
if ($existing) {
    Stop-WithError "RedemptionRecomp is already running. Close it before the smoke test."
}

Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public struct SmokeRECT {
    public int Left;
    public int Top;
    public int Right;
    public int Bottom;
}

public struct SmokePOINT {
    public int X;
    public int Y;
}

public static class SmokeNative {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool attach);
    [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr hWnd, out SmokeRECT rect);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr hWnd, ref SmokePOINT point);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extraInfo);
}
"@

function Focus-Window([IntPtr]$Hwnd) {
    [void][SmokeNative]::ShowWindow($Hwnd, 5)
    $foreground = [SmokeNative]::GetForegroundWindow()
    $foregroundPid = [uint32]0
    $foregroundThread = [SmokeNative]::GetWindowThreadProcessId($foreground, [ref]$foregroundPid)
    $currentThread = [SmokeNative]::GetCurrentThreadId()
    $attached = $false
    if ($foregroundThread -ne 0 -and $foregroundThread -ne $currentThread) {
        $attached = [SmokeNative]::AttachThreadInput($currentThread, $foregroundThread, $true)
    }
    try {
        [void][SmokeNative]::BringWindowToTop($Hwnd)
        [void][SmokeNative]::SetForegroundWindow($Hwnd)
    } finally {
        if ($attached) {
            [void][SmokeNative]::AttachThreadInput($currentThread, $foregroundThread, $false)
        }
    }
    Start-Sleep -Milliseconds 200
}

function Get-ClientArea([IntPtr]$Hwnd) {
    $rect = New-Object SmokeRECT
    if (-not [SmokeNative]::GetClientRect($Hwnd, [ref]$rect)) {
        throw "GetClientRect failed."
    }
    $origin = New-Object SmokePOINT
    $origin.X = 0
    $origin.Y = 0
    if (-not [SmokeNative]::ClientToScreen($Hwnd, [ref]$origin)) {
        throw "ClientToScreen failed."
    }
    return @{
        X = $origin.X
        Y = $origin.Y
        Width = $rect.Right - $rect.Left
        Height = $rect.Bottom - $rect.Top
        CenterX = $origin.X + [int](($rect.Right - $rect.Left) / 2)
        CenterY = $origin.Y + [int](($rect.Bottom - $rect.Top) / 2)
    }
}

function Send-MouseHold([IntPtr]$Hwnd, [string]$Button, [int]$HoldMs) {
    Focus-Window $Hwnd
    $area = Get-ClientArea $Hwnd
    if ($area.Width -lt 64 -or $area.Height -lt 64) {
        throw "Game window has no visible area."
    }
    [void][SmokeNative]::SetCursorPos($area.CenterX, $area.CenterY)
    Start-Sleep -Milliseconds 150
    $down = [uint32]0
    $up = [uint32]0
    switch ($Button) {
        "LMB" { $down = 0x0002; $up = 0x0004 }
        "RMB" { $down = 0x0008; $up = 0x0010 }
        "MMB" { $down = 0x0020; $up = 0x0040 }
        default { throw "Unknown mouse button: $Button" }
    }
    [SmokeNative]::mouse_event($down, 0, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds $HoldMs
    [SmokeNative]::mouse_event($up, 0, 0, 0, [UIntPtr]::Zero)
    Write-Host ("    input: {0} held {1} ms" -f $Button, $HoldMs)
}

function Save-WindowShot([IntPtr]$Hwnd, [string]$Path) {
    try {
        Focus-Window $Hwnd
        $area = Get-ClientArea $Hwnd
        if ($area.Width -lt 64 -or $area.Height -lt 64) {
            return $false
        }
        $bitmap = New-Object System.Drawing.Bitmap($area.Width, $area.Height)
        $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
        try {
            $graphics.CopyFromScreen($area.X, $area.Y, 0, 0, $bitmap.Size)
            $bitmap.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png)
        } finally {
            $graphics.Dispose()
            $bitmap.Dispose()
        }
        return $true
    } catch {
        Write-Host ("    screenshot failed: {0}" -f $_.Exception.Message) -ForegroundColor Yellow
        return $false
    }
}

function Get-ProcessInfo([System.Diagnostics.Process]$Process) {
    try {
        $Process.Refresh()
        if (-not $Process.HasExited) {
            return @{
                Alive = $true
                Responding = $Process.Responding
                WorkingSetMb = [math]::Round($Process.WorkingSet64 / 1MB, 1)
                CpuSeconds = [math]::Round($Process.TotalProcessorTime.TotalSeconds, 1)
            }
        }
    } catch {
        # Fall through to exited state.
    }
    return @{ Alive = $false; Responding = $false; WorkingSetMb = $null; CpuSeconds = $null }
}

function Add-Stage(
    [System.Diagnostics.Process]$Process,
    [IntPtr]$Hwnd,
    [string]$Name,
    [string]$Label,
    [System.Collections.ArrayList]$Stages,
    [datetime]$StartTime
) {
    $shotName = "smoke-$Mode-r$RunIndex-$StageStamp-$Name.png"
    $shotFull = Join-Path $LogsDir $shotName
    $shotRel = "boot-test/logs/$shotName"
    $ok = Save-WindowShot $Hwnd $shotFull
    $info = Get-ProcessInfo $Process
    $elapsed = [math]::Round(((Get-Date) - $StartTime).TotalSeconds, 1)
    $shotValue = $null
    if ($ok) {
        $shotValue = $shotRel
    }
    $entry = [ordered]@{
        name = $Name
        label = $Label
        elapsed_s = $elapsed
        screenshot = $shotValue
        process_alive = $info.Alive
        responding = $info.Responding
        working_set_mb = $info.WorkingSetMb
        cpu_s = $info.CpuSeconds
    }
    [void]$Stages.Add($entry)
    Write-Host ("  [{0,7:N1}s] {1,-16} alive={2} responding={3} ws={4} MB" -f $elapsed, $Name, $info.Alive, $info.Responding, $info.WorkingSetMb)
}

function Read-SharedText([string]$Path) {
    if (-not $Path -or -not (Test-Path $Path)) {
        return ""
    }
    $reader = $null
    $stream = $null
    try {
        $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        $reader = New-Object System.IO.StreamReader($stream)
        return $reader.ReadToEnd()
    } catch {
        return ""
    } finally {
        if ($reader) {
            $reader.Dispose()
        }
        if ($stream) {
            $stream.Dispose()
        }
    }
}

function Find-ReXLog([datetime]$Since) {
    if (-not (Test-Path $ReXLogDir)) {
        return $null
    }
    $candidate = Get-ChildItem -Path $ReXLogDir -Filter "RedemptionRecomp_*.log" -File -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -ge $Since.AddSeconds(-5) } |
        Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if ($candidate) {
        return $candidate.FullName
    }
    return $null
}

$script:anyFailure = $false
$fatalPattern = "Graphics device lost|D3D12 device removed|HRESULT 0x887A0006|DEVICE_HUNG|crash report|BeginSubmission failed|title failed|Unhandled exception|Access violation"
$errorLevelPattern = '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+ [CE] '
$warningLevelPattern = '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+ W '

for ($RunIndex = 1; $RunIndex -le $Runs; $RunIndex++) {
    $runStart = Get-Date
    $runTag = "{0}-r{1}-{2}" -f $Mode, $RunIndex, $StageStamp
    $stdoutName = "smoke-$runTag.stdout.log"
    $stderrName = "smoke-$runTag.stderr.log"
    $stdoutPath = Join-Path $LogsDir $stdoutName
    $stderrPath = Join-Path $LogsDir $stderrName
    $stages = New-Object System.Collections.ArrayList
    $failures = New-Object System.Collections.ArrayList
    $rexLogPath = $null
    $proc = $null
    $hwnd = [IntPtr]::Zero

    Write-Host ("`n=== Run {0}/{1} ({2}) ===" -f $RunIndex, $Runs, $Mode)

    try {
        $proc = Start-Process -FilePath $RunExe -ArgumentList $ArgList -WorkingDirectory $RunDir -PassThru -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
        $windowDeadline = (Get-Date).AddSeconds(40)
        while ((Get-Date) -lt $windowDeadline) {
            $proc.Refresh()
            if ($proc.HasExited) {
                throw "Process exited before opening a window (exit code $($proc.ExitCode))."
            }
            if ($proc.MainWindowHandle -ne [IntPtr]::Zero) {
                break
            }
            Start-Sleep -Milliseconds 250
        }
        $proc.Refresh()
        if ($proc.MainWindowHandle -eq [IntPtr]::Zero) {
            throw "Game window did not appear within 40 seconds."
        }
        $hwnd = $proc.MainWindowHandle
        Write-Host ("  window: hwnd=0x{0:X}, pid={1}" -f $hwnd.ToInt64(), $proc.Id)

        Start-Sleep -Seconds $TitleWaitSeconds
        Add-Stage $proc $hwnd "title" "Title screen" $stages $runStart

        Send-MouseHold $hwnd "LMB" 700
        Start-Sleep -Seconds 14
        Add-Stage $proc $hwnd "menu" "Main menu" $stages $runStart

        Send-MouseHold $hwnd "RMB" 700
        if ($Mode -eq "tu9") {
            Start-Sleep -Seconds 8
            Add-Stage $proc $hwnd "game-select" "Game selection" $stages $runStart
            Send-MouseHold $hwnd "RMB" 700
        }
        Start-Sleep -Seconds 25
        Add-Stage $proc $hwnd "intro" "Intro start" $stages $runStart

        $introRest = $IntroWaitSeconds - 25
        if ($introRest -gt 0) {
            Start-Sleep -Seconds $introRest
        }
        Add-Stage $proc $hwnd "town" "Town gameplay" $stages $runStart

        Start-Sleep -Seconds 20
        Add-Stage $proc $hwnd "town-stable" "Town after 20 seconds" $stages $runStart

        Send-MouseHold $hwnd "LMB" 700
        Start-Sleep -Seconds 5
        Add-Stage $proc $hwnd "pause" "Pause menu" $stages $runStart

        Send-MouseHold $hwnd "MMB" 700
        Start-Sleep -Seconds 5
        Add-Stage $proc $hwnd "resumed" "Gameplay after pause" $stages $runStart

        Start-Sleep -Seconds $PostResumeSeconds
        Add-Stage $proc $hwnd "after-resume" "After resume wait" $stages $runStart
    } catch {
        [void]$failures.Add("Script or process error: $($_.Exception.Message)")
        Write-Host ("  ERROR: {0}" -f $_.Exception.Message) -ForegroundColor Red
    } finally {
        if ($proc) {
            try {
                $proc.Refresh()
                if (-not $proc.HasExited) {
                    [void]$proc.CloseMainWindow()
                    if (-not $proc.WaitForExit(4000)) {
                        $proc.Kill()
                        [void]$proc.WaitForExit(5000)
                    }
                }
            } catch {
                # Best effort cleanup.
            }
        }
    }

    $stageLast = $null
    if ($stages.Count -gt 0) {
        $stageLast = $stages[$stages.Count - 1]
    }
    if ($stageLast -and (-not $stageLast.process_alive)) {
        [void]$failures.Add("Process was not alive at the last stage.")
    }
    if ($stageLast -and $stageLast.process_alive -and (-not $stageLast.responding)) {
        [void]$failures.Add("Process was not responding at the last stage.")
    }
    foreach ($stage in $stages) {
        if (-not $stage.process_alive) {
            [void]$failures.Add("Process exited before stage '$($stage.name)'.")
            break
        }
        if (-not $stage.screenshot) {
            [void]$failures.Add("Missing screenshot for stage '$($stage.name)'.")
        }
    }

    $rexLogPath = Find-ReXLog $runStart
    $rexText = Read-SharedText $rexLogPath
    $stdoutText = Read-SharedText $stdoutPath
    $stderrText = Read-SharedText $stderrPath
    # ReXGlue repeats its log lines on stdout. Keep each exact line once, in
    # source order (runtime log, then stdout, then stderr), so shared lines do
    # not inflate the counts.
    $seenLines = [System.Collections.Generic.HashSet[string]]::new()
    $logLines = New-Object System.Collections.ArrayList
    foreach ($sourceText in @($rexText, $stdoutText, $stderrText)) {
        foreach ($line in ($sourceText -split "`r?`n")) {
            if ($line.Length -gt 0 -and $seenLines.Add($line)) {
                [void]$logLines.Add($line)
            }
        }
    }

    $fatalMatches = New-Object System.Collections.ArrayList
    $errorLines = New-Object System.Collections.ArrayList
    $warningLines = New-Object System.Collections.ArrayList
    foreach ($line in $logLines) {
        if ($line -match $fatalPattern) {
            [void]$fatalMatches.Add($line)
        }
        if ($line -match $errorLevelPattern) {
            [void]$errorLines.Add($line)
        }
        if ($line -match $warningLevelPattern) {
            [void]$warningLines.Add($line)
        }
    }
    $hookSeen = $false
    foreach ($line in $logLines) {
        if ($line -match "RedemptionRecomp: xstart hook entered") {
            $hookSeen = $true
            break
        }
    }
    if ($fatalMatches.Count -gt 0) {
        [void]$failures.Add("Fatal log pattern found ($($fatalMatches.Count) lines).")
    }
    if ($errorLines.Count -gt 0) {
        [void]$failures.Add("Error or critical log lines found ($($errorLines.Count) lines).")
    }

    $duration = [math]::Round(((Get-Date) - $runStart).TotalSeconds, 1)
    $result = "pass"
    if ($failures.Count -gt 0) {
        $result = "fail"
        $script:anyFailure = $true
    }

    $rexLogRel = $null
    if ($rexLogPath) {
        $rexLogRel = $RexLogRelPrefix + (Split-Path -Leaf $rexLogPath)
    }
    $updateRootValue = $null
    if ($Mode -eq "tu9") {
        $updateRootValue = $UpdateRel
    }
    $summary = [ordered]@{
        mode = $Mode
        run = $RunIndex
        runs_requested = $Runs
        started = $runStart.ToString("o")
        duration_s = $duration
        result = $result
        failure_reasons = @($failures.ToArray())
        manual_review_required = $true
        launch = [ordered]@{
            executable = $LaunchExeRel
            arguments = $ArgList
            game_root = $GameRootRel
            update_root = $updateRootValue
        }
        startup_hook_seen = $hookSeen
        fatal_match_count = $fatalMatches.Count
        fatal_matches = @($fatalMatches | Select-Object -First 10)
        error_level_count = $errorLines.Count
        error_samples = @($errorLines | Select-Object -First 10)
        warning_level_count = $warningLines.Count
        warning_samples = @($warningLines | Select-Object -First 10)
        rex_log = $rexLogRel
        stdout_log = "boot-test/logs/$stdoutName"
        stderr_log = "boot-test/logs/$stderrName"
        stages = @($stages.ToArray())
    }
    $jsonPath = Join-Path $LogsDir "smoke-$runTag.json"
    $mdPath = Join-Path $LogsDir "smoke-$runTag.md"
    $summary | ConvertTo-Json -Depth 7 | Set-Content -Path $jsonPath -Encoding UTF8

    $md = New-Object System.Collections.ArrayList
    [void]$md.Add("# Smoke test $Mode run $RunIndex")
    [void]$md.Add("")
    [void]$md.Add("- Result: **$result** (screenshots need visual review)")
    [void]$md.Add("- Started: $($runStart.ToString('o'))")
    [void]$md.Add("- Duration: $duration s")
    [void]$md.Add("- Startup hook seen: $hookSeen")
    [void]$md.Add("- Fatal matches: $($fatalMatches.Count)")
    [void]$md.Add("- Error/critical lines: $($errorLines.Count)")
    [void]$md.Add("- Warnings: $($warningLines.Count)")
    if ($rexLogRel) {
        [void]$md.Add("- ReXGlue log: ``$rexLogRel``")
    }
    [void]$md.Add("")
    [void]$md.Add("## Stages")
    foreach ($stage in $stages) {
        $shotText = "(no screenshot)"
        if ($stage.screenshot) {
            $shotText = "``$($stage.screenshot)``"
        }
        [void]$md.Add(("- {0:N1} s: {1} ({2}); alive={3}; responding={4}; working set={5} MB; {6}" -f $stage.elapsed_s, $stage.name, $stage.label, $stage.process_alive, $stage.responding, $stage.working_set_mb, $shotText))
    }
    if ($warningLines.Count -gt 0) {
        [void]$md.Add("")
        [void]$md.Add("## Warning Samples")
        foreach ($warning in @($warningLines | Select-Object -First 10)) {
            [void]$md.Add("- $warning")
        }
    }
    if ($failures.Count -gt 0) {
        [void]$md.Add("")
        [void]$md.Add("## Failures")
        foreach ($failure in $failures) {
            [void]$md.Add("- $failure")
        }
    }
    $md | Set-Content -Path $mdPath -Encoding UTF8

    Write-Host ("Run {0}: {1} ({2:N1} s). Summary: {3}" -f $RunIndex, $result, $duration, $jsonPath)
    Write-Host ("  warnings: {0}" -f $warningLines.Count)
    Write-Host ("  screenshots: boot-test/logs/smoke-{0}-*.png" -f $runTag)
    if ($failures.Count -gt 0) {
        foreach ($failure in $failures) {
            Write-Host ("  failure: {0}" -f $failure) -ForegroundColor Red
        }
    }
}

if ($script:anyFailure) {
    exit 1
}
exit 0
