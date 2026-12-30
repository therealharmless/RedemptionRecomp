<#
.SYNOPSIS
Runs the 300 second town performance test and saves counters, CPU samples, and screenshots.

.DESCRIPTION
Launches the RelWithDebInfo build with TU9, uses held mouse inputs to reach
Armadillo Station, then captures two 20-second CPU samples 20 seconds apart.
After accepting the save it sends A (RMB) taps for the intro skip window,
then waits in town. It saves the perf counter CSV,
stdout/stderr logs, thread CPU samples, screenshots, and a JSON/Markdown
summary. The summary fails if the last 600 frames do not match the town
workload.

The test uses a real desktop window and moves the pointer. Close other apps
before using it. Run it from an interactive desktop, not a service. It needs an
existing single-player save and the TU9 files prepared by tools\prepare_tu9.py.

Defaults match the tested run: 300 second exit limit, 16 seconds for the
intro skip, 175 second town wait, and 20 second CPU sample window. Use
-Exe and -RunDir to test another build.

.PARAMETER Tag
Name used in the output folder. A timestamp is added to each run.

.PARAMETER RunSeconds
Time limit passed to --perf.exit_after_seconds.

.PARAMETER IntroSkipSeconds
Time after accepting the save to send A taps that skip the opening intro.

.PARAMETER TownWaitSeconds
Wait after the intro skip before the first town sample.

.PARAMETER CpuSampleSeconds
Time between the town1 and town2 CPU samples.

.PARAMETER Exe
Game executable. Defaults to the RelWithDebInfo build under boot-test/logs.

.PARAMETER RunDir
Working folder for the game. Defaults to the RelWithDebInfo boot-test folder.

.PARAMETER OutputDir
Folder for run outputs. Defaults to boot-test/logs/town-perf.

.PARAMETER DryRun
Checks files and prints the plan. Does not start the game or move the pointer.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_town_test.ps1

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_town_test.ps1 -Tag baseline -DryRun
#>

[CmdletBinding()]
param(
    [string]$Tag = "town300",

    [ValidateRange(60, 3600)]
    [int]$RunSeconds = 300,

    [ValidateRange(0, 60)]
    [int]$IntroSkipSeconds = 16,

    [ValidateRange(10, 3000)]
    [int]$TownWaitSeconds = 175,

    [ValidateRange(5, 300)]
    [int]$CpuSampleSeconds = 20,

    [ValidateRange(5, 300)]
    [int]$TitleWaitSeconds = 38,

    [ValidateRange(1, 120)]
    [int]$MenuWaitSeconds = 14,

    [ValidateRange(1, 120)]
    [int]$SelectWaitSeconds = 8,

    [string]$Exe = "",

    [string]$RunDir = "",

    [string]$ExtraArgs = "",

    [string]$OutputDir = "",

    [switch]$DryRun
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
$BootDir = Join-Path $RepoRoot "boot-test"

if ($RunDir.Trim().Length -eq 0) {
    $RunDir = Join-Path $BootDir "logs\relwithdebinfo-project\boot-test"
}
$RunDir = Resolve-FullPath $RunDir

if ($Exe.Trim().Length -eq 0) {
    $Exe = Join-Path $RunDir "out\build\win-amd64\RelWithDebInfo\RedemptionRecomp.exe"
}
$Exe = Resolve-FullPath $Exe

if ($OutputDir.Trim().Length -eq 0) {
    $OutputDir = Join-Path $BootDir "logs\town-perf"
}
$OutputDir = Resolve-FullPath $OutputDir

$cleanTag = ($Tag -replace "[^A-Za-z0-9._-]", "_").Trim("_")
if ($cleanTag.Length -eq 0) {
    $cleanTag = "town"
}
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$RunTag = "$cleanTag-$Stamp"
$RunOut = Join-Path $OutputDir $RunTag
$CsvPath = Join-Path $RunOut "counters.csv"
$StdoutPath = Join-Path $RunOut "stdout.log"
$StderrPath = Join-Path $RunOut "stderr.log"

# Requirements.
if (-not (Test-Path $Exe)) {
    Stop-WithError "Missing build: $Exe. Build the project first or pass -Exe."
}
if (-not (Test-Path $RunDir)) {
    Stop-WithError "Missing run folder: $RunDir."
}
$required = @(
    (Join-Path $RunDir "assets\default.xex"),
    (Join-Path $RunDir "assets\default.xexp"),
    (Join-Path $RunDir "title-update\tu9-altpatch\default.xexp"),
    (Join-Path $RunDir "title-update\tu9-altpatch\dlcpatch0_xenon.rpf"),
    (Join-Path $RunDir "title-update\tu9-altpatch\patch0_xenon.rpf")
)
foreach ($path in $required) {
    if (-not (Test-Path $path)) {
        Stop-WithError "Missing TU9 file: $path. Run tools\prepare_tu9.py or check -RunDir."
    }
}

$estimatedLastSample = $TitleWaitSeconds + $MenuWaitSeconds + $SelectWaitSeconds + $IntroSkipSeconds + $TownWaitSeconds + $CpuSampleSeconds + 10
if ($RunSeconds -lt $estimatedLastSample) {
    Stop-WithError "RunSeconds ($RunSeconds) is too short for this schedule. Use at least $estimatedLastSample seconds."
}

$ArgList = @(
    "--title.game_root=assets",
    "--runtime.title_memory_mb=0",
    "--hid.mnk_mode=true",
    "--hid.background_input=true",
    "--hid.keybind_start=LMB",
    "--hid.keybind_a=RMB",
    "--hid.keybind_b=MMB",
    "--title.update_root=title-update/tu9-altpatch",
    "--perf.counters_csv=`"$CsvPath`"",
    "--perf.exit_after_seconds=$RunSeconds"
)
if ($ExtraArgs.Trim().Length -gt 0) {
    $ArgList += ($ExtraArgs.Trim() -split "\s+")
}

Write-Host ("Town test: {0}" -f $RunTag)
Write-Host ("Executable: {0}" -f $Exe)
Write-Host ("Run folder: {0}" -f $RunDir)
Write-Host ("Output folder: {0}" -f $RunOut)
Write-Host ("Schedule: title {0} s, menu {1} s, select {2} s, intro skip {3} s, town {4} s, CPU sample {5} s, exit limit {6} s" -f $TitleWaitSeconds, $MenuWaitSeconds, $SelectWaitSeconds, $IntroSkipSeconds, $TownWaitSeconds, $CpuSampleSeconds, $RunSeconds)
Write-Host ("Last town sample expected at about {0} s; limit leaves about {1} s margin." -f $estimatedLastSample, ($RunSeconds - $estimatedLastSample))
Write-Host ("Arguments: {0}" -f ($ArgList -join " "))

if ($DryRun) {
    Write-Host "Dry run complete. No game process was started."
    exit 0
}

$existing = Get-Process -Name "RedemptionRecomp" -ErrorAction SilentlyContinue
if ($existing) {
    Stop-WithError "RedemptionRecomp is already running. Close it before the town test."
}

New-Item -ItemType Directory -Path $RunOut -Force | Out-Null

Add-Type -AssemblyName System.Drawing
if (-not ("TownPerfNative" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public struct TownPerfRECT {
    public int Left;
    public int Top;
    public int Right;
    public int Bottom;
}

public struct TownPerfPOINT {
    public int X;
    public int Y;
}

public static class TownPerfNative {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool attach);
    [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr hWnd, out TownPerfRECT rect);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr hWnd, ref TownPerfPOINT point);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extraInfo);
    [DllImport("kernel32.dll", SetLastError=true)] public static extern IntPtr OpenThread(uint dwDesiredAccess, bool bInheritHandle, uint dwThreadId);
    [DllImport("kernel32.dll", SetLastError=true)] public static extern bool CloseHandle(IntPtr hObject);
    [DllImport("kernel32.dll")] public static extern int GetThreadDescription(IntPtr hThread, out IntPtr ppszThreadDescription);
    [DllImport("kernel32.dll")] public static extern IntPtr LocalFree(IntPtr hMem);
}
"@
}

function Focus-Window([IntPtr]$Hwnd) {
    [void][TownPerfNative]::ShowWindow($Hwnd, 5)
    $foreground = [TownPerfNative]::GetForegroundWindow()
    $foregroundPid = [uint32]0
    $foregroundThread = [TownPerfNative]::GetWindowThreadProcessId($foreground, [ref]$foregroundPid)
    $currentThread = [TownPerfNative]::GetCurrentThreadId()
    $attached = $false
    if ($foregroundThread -ne 0 -and $foregroundThread -ne $currentThread) {
        $attached = [TownPerfNative]::AttachThreadInput($currentThread, $foregroundThread, $true)
    }
    try {
        [void][TownPerfNative]::BringWindowToTop($Hwnd)
        [void][TownPerfNative]::SetForegroundWindow($Hwnd)
    } finally {
        if ($attached) {
            [void][TownPerfNative]::AttachThreadInput($currentThread, $foregroundThread, $false)
        }
    }
    Start-Sleep -Milliseconds 200
}

function Get-ClientArea([IntPtr]$Hwnd) {
    $rect = New-Object TownPerfRECT
    if (-not [TownPerfNative]::GetClientRect($Hwnd, [ref]$rect)) {
        throw "GetClientRect failed."
    }
    $origin = New-Object TownPerfPOINT
    $origin.X = 0
    $origin.Y = 0
    if (-not [TownPerfNative]::ClientToScreen($Hwnd, [ref]$origin)) {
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
    [void][TownPerfNative]::SetCursorPos($area.CenterX, $area.CenterY)
    Start-Sleep -Milliseconds 150
    $down = [uint32]0
    $up = [uint32]0
    switch ($Button) {
        "LMB" { $down = 0x0002; $up = 0x0004 }
        "RMB" { $down = 0x0008; $up = 0x0010 }
        "MMB" { $down = 0x0020; $up = 0x0040 }
        default { throw "Unknown mouse button: $Button" }
    }
    [TownPerfNative]::mouse_event($down, 0, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds $HoldMs
    [TownPerfNative]::mouse_event($up, 0, 0, 0, [UIntPtr]::Zero)
    Write-Host ("[{0:HH:mm:ss}] {1} input {2}" -f (Get-Date), $RunTag, $Button)
}

function Send-IntroSkip([IntPtr]$Hwnd, [int]$Seconds) {
    if ($Seconds -le 0) {
        return
    }
    Focus-Window $Hwnd
    $area = Get-ClientArea $Hwnd
    if ($area.Width -lt 64 -or $area.Height -lt 64) {
        throw "Game window has no visible area."
    }
    [void][TownPerfNative]::SetCursorPos($area.CenterX, $area.CenterY)
    $start = Get-Date
    $deadline = $start.AddSeconds($Seconds)
    $taps = 0
    $lastTap = [datetime]::MinValue
    while ((Get-Date) -lt $deadline) {
        if (((Get-Date) - $lastTap).TotalMilliseconds -ge 800) {
            [TownPerfNative]::mouse_event(0x0008, 0, 0, 0, [UIntPtr]::Zero)
            Start-Sleep -Milliseconds 140
            [TownPerfNative]::mouse_event(0x0010, 0, 0, 0, [UIntPtr]::Zero)
            $taps++
            $lastTap = Get-Date
        }
        Start-Sleep -Milliseconds 100
    }
    Write-Host ("[{0:HH:mm:ss}] {1} intro skip after {2:N1} s with {3} A taps" -f (Get-Date), $RunTag, ((Get-Date) - $start).TotalSeconds, $taps)
}

function Save-Shot([IntPtr]$Hwnd, [string]$Path) {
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
        Write-Host ("[{0:HH:mm:ss}] {1} saved {2}" -f (Get-Date), $RunTag, (Split-Path -Leaf $Path))
        return $true
    } catch {
        Write-Host ("[{0:HH:mm:ss}] {1} screenshot failed: {2}" -f (Get-Date), $RunTag, $_.Exception.Message) -ForegroundColor Yellow
        return $false
    }
}

function Get-ThreadCpuSamples([System.Diagnostics.Process]$Process) {
    $Process.Refresh()
    $items = New-Object System.Collections.ArrayList
    foreach ($t in $Process.Threads) {
        $name = ""
        $h = [TownPerfNative]::OpenThread(0x1000, $false, [uint32]$t.Id)
        if ($h -ne [IntPtr]::Zero) {
            try {
                $ptr = [IntPtr]::Zero
                $hr = [TownPerfNative]::GetThreadDescription($h, [ref]$ptr)
                if ($hr -eq 0 -and $ptr -ne [IntPtr]::Zero) {
                    $name = [Runtime.InteropServices.Marshal]::PtrToStringUni($ptr)
                    [void][TownPerfNative]::LocalFree($ptr)
                }
            } finally {
                [void][TownPerfNative]::CloseHandle($h)
            }
        }
        [void]$items.Add([pscustomobject]@{
            Id = [int]$t.Id
            Cpu = [double]$t.TotalProcessorTime.TotalSeconds
            Name = $name
        })
    }
    return @($items.ToArray())
}

function Save-ThreadSamples([object[]]$Samples, [string]$Label, [string]$Path) {
    $sorted = @($Samples | Sort-Object Cpu -Descending)
    $lines = New-Object System.Collections.ArrayList
    foreach ($item in $sorted) {
        [void]$lines.Add(("tid={0} cpu={1:N3}s name={2}" -f $item.Id, $item.Cpu, $item.Name))
    }
    $lines | Set-Content -Path $Path -Encoding UTF8
    if ($sorted.Count -gt 0) {
        Write-Host ("[{0:HH:mm:ss}] THREAD {1} top tid={2} cpu={3:N3}s name={4}" -f (Get-Date), $Label, $sorted[0].Id, $sorted[0].Cpu, $sorted[0].Name)
    }
}

function Get-ProcessSample([System.Diagnostics.Process]$Process, [string]$Label, [string]$ThreadFile) {
    $Process.Refresh()
    $cpu = [math]::Round($Process.TotalProcessorTime.TotalSeconds, 3)
    $ws = [math]::Round($Process.WorkingSet64 / 1MB, 1)
    $threads = @(Get-ThreadCpuSamples $Process)
    Save-ThreadSamples $threads $Label $ThreadFile
    Write-Host ("[{0:HH:mm:ss}] {1} process cpu={2:N3}s ws={3:N0}MB threads={4}" -f (Get-Date), $Label, $cpu, $ws, $threads.Count)
    return [pscustomobject]@{
        Label = $Label
        Cpu = $cpu
        WorkingSetMb = $ws
        Threads = $threads
    }
}

function Get-NumberStats([object[]]$Rows, [string]$Column) {
    $values = New-Object System.Collections.Generic.List[double]
    foreach ($row in $Rows) {
        $prop = $row.PSObject.Properties[$Column]
        if ($null -eq $prop) {
            continue
        }
        $text = [string]$prop.Value
        if ($text.Length -eq 0 -or $text -eq "nan" -or $text -eq "NaN") {
            continue
        }
        $value = 0.0
        if ([double]::TryParse($text, [System.Globalization.NumberStyles]::Float, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$value)) {
            $values.Add($value)
        }
    }
    if ($values.Count -eq 0) {
        return $null
    }
    $sorted = @($values.ToArray() | Sort-Object)
    $n = $sorted.Count
    $mean = ($sorted | Measure-Object -Average).Average
    if (($n % 2) -eq 1) {
        $median = $sorted[[int][math]::Floor($n / 2)]
    } else {
        $median = ($sorted[$n / 2 - 1] + $sorted[$n / 2]) / 2.0
    }
    return [pscustomobject]@{
        mean = [math]::Round($mean, 3)
        median = [math]::Round($median, 3)
        min = [math]::Round($sorted[0], 3)
        max = [math]::Round($sorted[$n - 1], 3)
        samples = $n
    }
}

function Format-Stat($Stat) {
    if ($null -eq $Stat) {
        return "n/a"
    }
    return ("{0:N3} / {1:N3}" -f $Stat.mean, $Stat.median)
}

$runStart = Get-Date
$failures = New-Object System.Collections.ArrayList
$proc = $null
$hwnd = [IntPtr]::Zero
$town1 = $null
$town2 = $null
$topDeltas = @()
$shots = [ordered]@{}
$csvSummary = $null
$lastFrameCount = 0
$frameCount = 0
$exitCode = $null
$threadFile1 = Join-Path $RunOut "threads-town1.txt"
$threadFile2 = Join-Path $RunOut "threads-town2.txt"

try {
    Write-Host ("[{0:HH:mm:ss}] starting {1}" -f (Get-Date), $RunTag)
    $proc = Start-Process -FilePath $Exe -ArgumentList $ArgList -WorkingDirectory $RunDir -PassThru -RedirectStandardOutput $StdoutPath -RedirectStandardError $StderrPath

    $windowDeadline = (Get-Date).AddSeconds(45)
    while ((Get-Date) -lt $windowDeadline) {
        $proc.Refresh()
        if ($proc.HasExited) {
            throw "Process exited before opening a window."
        }
        if ($proc.MainWindowHandle -ne [IntPtr]::Zero) {
            $hwnd = $proc.MainWindowHandle
            break
        }
        Start-Sleep -Milliseconds 250
    }
    if ($hwnd -eq [IntPtr]::Zero) {
        throw "Game window did not appear within 45 seconds."
    }
    Write-Host ("[{0:HH:mm:ss}] window pid={1}" -f (Get-Date), $proc.Id)

    Start-Sleep -Seconds $TitleWaitSeconds
    if (Save-Shot $hwnd (Join-Path $RunOut "title.png")) { $shots["title"] = "title.png" } else { [void]$failures.Add("Missing title screenshot.") }

    Send-MouseHold $hwnd "LMB" 700
    Start-Sleep -Seconds $MenuWaitSeconds
    if (Save-Shot $hwnd (Join-Path $RunOut "menu.png")) { $shots["menu"] = "menu.png" } else { [void]$failures.Add("Missing menu screenshot.") }

    Send-MouseHold $hwnd "RMB" 700
    Start-Sleep -Seconds $SelectWaitSeconds
    if (Save-Shot $hwnd (Join-Path $RunOut "select.png")) { $shots["select"] = "select.png" } else { [void]$failures.Add("Missing select screenshot.") }

    Send-MouseHold $hwnd "RMB" 700
    Send-IntroSkip $hwnd $IntroSkipSeconds
    Start-Sleep -Seconds $TownWaitSeconds
    $proc.Refresh()
    if ($proc.HasExited) {
        throw "Process exited before the town1 sample."
    }
    $town1 = Get-ProcessSample $proc "town1" $threadFile1
    $town1 | Add-Member -NotePropertyName ElapsedSeconds -NotePropertyValue ([math]::Round(((Get-Date) - $runStart).TotalSeconds, 1))
    if (Save-Shot $hwnd (Join-Path $RunOut "town1.png")) { $shots["town1"] = "town1.png" } else { [void]$failures.Add("Missing town1 screenshot.") }

    Start-Sleep -Seconds $CpuSampleSeconds
    $proc.Refresh()
    if ($proc.HasExited) {
        throw "Process exited before the town2 sample."
    }
    $town2 = Get-ProcessSample $proc "town2" $threadFile2
    $town2 | Add-Member -NotePropertyName ElapsedSeconds -NotePropertyValue ([math]::Round(((Get-Date) - $runStart).TotalSeconds, 1))
    if (Save-Shot $hwnd (Join-Path $RunOut "town2.png")) { $shots["town2"] = "town2.png" } else { [void]$failures.Add("Missing town2 screenshot.") }

    $town1ById = @{}
    foreach ($item in $town1.Threads) {
        $town1ById[[int]$item.Id] = $item
    }
    $deltas = New-Object System.Collections.ArrayList
    foreach ($item in $town2.Threads) {
        $previous = $town1ById[[int]$item.Id]
        if ($null -ne $previous) {
            [void]$deltas.Add([pscustomobject]@{
                Id = [int]$item.Id
                Name = $item.Name
                StartCpu = [math]::Round([double]$previous.Cpu, 3)
                EndCpu = [math]::Round([double]$item.Cpu, 3)
                Delta = [math]::Round([double]$item.Cpu - [double]$previous.Cpu, 3)
            })
        }
    }
    $topDeltas = @($deltas | Sort-Object Delta -Descending | Select-Object -First 5)
    if ($topDeltas.Count -gt 0) {
        $top = $topDeltas[0]
        Write-Host ("[{0:HH:mm:ss}] top CPU delta: tid={1} delta={2:N3}s ({3:N3} -> {4:N3}) name={5}" -f (Get-Date), $top.Id, $top.Delta, $top.StartCpu, $top.EndCpu, $top.Name)
    }

    $waitLimit = (Get-Date).AddSeconds(45)
    while (-not $proc.HasExited -and (Get-Date) -lt $waitLimit) {
        Start-Sleep -Milliseconds 500
    }
    if (-not $proc.HasExited) {
        Write-Host ("[{0:HH:mm:ss}] exit limit wait expired, closing the game" -f (Get-Date)) -ForegroundColor Yellow
        [void]$proc.CloseMainWindow()
        if (-not $proc.WaitForExit(5000)) {
            $proc.Kill()
            [void]$proc.WaitForExit(5000)
        }
    }
} catch {
    [void]$failures.Add("Script or process error: $($_.Exception.Message)")
    Write-Host ("ERROR: {0}" -f $_.Exception.Message) -ForegroundColor Red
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
        try {
            $proc.Refresh()
            if ($proc.HasExited) {
                $exitCode = $proc.ExitCode
            }
        } catch {
            $exitCode = $null
        }
    }
}

if ($null -eq $town1) {
    [void]$failures.Add("Town1 sample was not captured.")
}
if ($null -eq $town2) {
    [void]$failures.Add("Town2 sample was not captured.")
}
if ($null -ne $exitCode -and $exitCode -ne 0) {
    [void]$failures.Add("Game exited with code $exitCode.")
}

# Parse the counter CSV after the game has closed so the file is complete.
if (Test-Path $CsvPath) {
    try {
        $frameRows = @(Import-Csv -Path $CsvPath)
        $frameCount = $frameRows.Count
        $lastRows = @($frameRows | Select-Object -Last 600)
        $lastFrameCount = $lastRows.Count
        $counterColumns = @(
            "fps",
            "frame_time_us",
            "draw_calls",
            "vertices_processed",
            "shared_memory_upload_bytes",
            "shared_memory_upload_ranges",
            "textures_loaded",
            "texture_load_bytes",
            "texture_cache_hits",
            "texture_cache_misses",
            "texture_binding_resets",
            "vertex_fetch_range_requests",
            "render_target_update_repeats",
            "render_target_update_fast_paths"
        )
        $stats = [ordered]@{}
        foreach ($column in $counterColumns) {
            $stats[$column] = Get-NumberStats $lastRows $column
        }
        $csvSummary = [ordered]@{
            counters_csv = "counters.csv"
            total_frames = $frameCount
            last_frames = $lastFrameCount
            stats = $stats
        }
    } catch {
        [void]$failures.Add("Could not parse counters CSV: $($_.Exception.Message)")
    }
} else {
    [void]$failures.Add("Missing counters CSV: $CsvPath")
}

$sceneCheck = $null
$minTownDrawCalls = 4500.0
$minTownVertices = 3800000.0
if ($null -ne $csvSummary) {
    $sceneDrawStat = $csvSummary.stats["draw_calls"]
    $sceneVertStat = $csvSummary.stats["vertices_processed"]
    if ($null -ne $sceneDrawStat -and $null -ne $sceneVertStat) {
        $isTownLike = ($sceneDrawStat.mean -ge $minTownDrawCalls) -and ($sceneVertStat.mean -ge $minTownVertices)
        $sceneCheck = [ordered]@{
            town_like = $isTownLike
            draw_calls_mean = $sceneDrawStat.mean
            vertices_mean = $sceneVertStat.mean
            min_draw_calls = $minTownDrawCalls
            min_vertices = $minTownVertices
        }
        if (-not $isTownLike) {
            [void]$failures.Add(("Last 600 frames look like the intro, not Armadillo Station (draw_calls mean={0:N1}, vertices mean={1:N0}). Check town1.png and town2.png." -f $sceneDrawStat.mean, $sceneVertStat.mean))
        }
    }
}

$duration = [math]::Round(((Get-Date) - $runStart).TotalSeconds, 1)
$completed = ($null -ne $town1) -and ($null -ne $town2) -and ($null -ne $csvSummary) -and ($null -ne $sceneCheck) -and $sceneCheck.town_like -and ($failures.Count -eq 0)
$result = "completed"
if (-not $completed) {
    $result = "failed"
}

$summary = [ordered]@{
    test = "town"
    tag = $cleanTag
    run_tag = $RunTag
    started = $runStart.ToString("o")
    duration_s = $duration
    result = $result
    failures = @($failures.ToArray())
    exit_code = $exitCode
    game_exit_limit_s = $RunSeconds
    schedule = [ordered]@{
        title_wait_s = $TitleWaitSeconds
        menu_wait_s = $MenuWaitSeconds
        select_wait_s = $SelectWaitSeconds
        intro_skip_s = $IntroSkipSeconds
        town_wait_s = $TownWaitSeconds
        cpu_sample_s = $CpuSampleSeconds
    }
    executable = $Exe
    run_dir = $RunDir
    arguments = $ArgList
    output_dir = $RunOut
    samples = [ordered]@{
        town1 = $town1
        town2 = $town2
    }
    top_cpu_deltas = @($topDeltas)
    scene_check = $sceneCheck
    counters = $csvSummary
    files = [ordered]@{
        counters_csv = "counters.csv"
        stdout_log = "stdout.log"
        stderr_log = "stderr.log"
        threads_town1 = "threads-town1.txt"
        threads_town2 = "threads-town2.txt"
        screenshots = $shots
    }
}
$jsonPath = Join-Path $RunOut "summary.json"
$mdPath = Join-Path $RunOut "summary.md"
$summary | ConvertTo-Json -Depth 9 | Set-Content -Path $jsonPath -Encoding UTF8

$md = New-Object System.Collections.ArrayList
[void]$md.Add("# Town performance test $RunTag")
[void]$md.Add("")
[void]$md.Add("- Result: **$result**")
[void]$md.Add("- Started: $($runStart.ToString('o'))")
[void]$md.Add("- Duration: $duration s (exit limit $RunSeconds s)")
[void]$md.Add("- Schedule: title $TitleWaitSeconds s, menu $MenuWaitSeconds s, select $SelectWaitSeconds s, intro skip $IntroSkipSeconds s, town wait $TownWaitSeconds s, CPU sample $CpuSampleSeconds s")
if ($null -ne $sceneCheck) {
    $sceneText = "fail"
    if ($sceneCheck.town_like) {
        $sceneText = "pass"
    }
    [void]$md.Add(("- Town scene check: {0} (draw calls mean {1:N1}, vertices mean {2:N0})" -f $sceneText, $sceneCheck.draw_calls_mean, $sceneCheck.vertices_mean))
}
if ($null -ne $exitCode) {
    [void]$md.Add("- Game exit code: $exitCode")
}
if ($failures.Count -gt 0) {
    [void]$md.Add("- Failures: $($failures -join '; ')")
}
[void]$md.Add("")
[void]$md.Add("## CPU samples")
[void]$md.Add("")
[void]$md.Add("| Sample | Elapsed (s) | Process CPU (s) | Working set (MB) | Threads |")
[void]$md.Add("| :--- | ---: | ---: | ---: | ---: |")
foreach ($sample in @($town1, $town2)) {
    if ($null -ne $sample) {
        [void]$md.Add(("| {0} | {1:N1} | {2:N3} | {3:N1} | {4} |" -f $sample.Label, $sample.ElapsedSeconds, $sample.Cpu, $sample.WorkingSetMb, $sample.Threads.Count))
    }
}
if ($topDeltas.Count -gt 0) {
    [void]$md.Add("")
    [void]$md.Add("### Top CPU deltas")
    [void]$md.Add("")
    [void]$md.Add("| Thread | CPU town1 (s) | CPU town2 (s) | Delta (s) | Name |")
    [void]$md.Add("| ---: | ---: | ---: | ---: | :--- |")
    foreach ($item in $topDeltas) {
        [void]$md.Add(("| {0} | {1:N3} | {2:N3} | {3:N3} | {4} |" -f $item.Id, $item.StartCpu, $item.EndCpu, $item.Delta, $item.Name))
    }
}
if ($null -ne $csvSummary) {
    [void]$md.Add("")
    [void]$md.Add("## Last $lastFrameCount frames (of $frameCount)")
    [void]$md.Add("")
    [void]$md.Add("| Counter | Mean | Median | Min | Max |")
    [void]$md.Add("| :--- | ---: | ---: | ---: | ---: |")
    foreach ($column in @($csvSummary.stats.Keys)) {
        $stat = $csvSummary.stats[$column]
        if ($null -eq $stat) {
            [void]$md.Add("| $column | n/a | n/a | n/a | n/a |")
        } else {
            [void]$md.Add(("| {0} | {1:N3} | {2:N3} | {3:N3} | {4:N3} |" -f $column, $stat.mean, $stat.median, $stat.min, $stat.max))
        }
    }
}
[void]$md.Add("")
[void]$md.Add("## Files")
[void]$md.Add("")
foreach ($name in @("counters.csv", "stdout.log", "stderr.log", "threads-town1.txt", "threads-town2.txt", "summary.json")) {
    [void]$md.Add("- ``$name``")
}
foreach ($shotName in @($shots.Values)) {
    [void]$md.Add("- ``$shotName``")
}
$md | Set-Content -Path $mdPath -Encoding UTF8

Write-Host ("[{0:HH:mm:ss}] done result={1} duration={2:N1}s csv={3} summary={4}" -f (Get-Date), $result, $duration, (Test-Path $CsvPath), $mdPath)
if ($null -ne $sceneCheck) {
    $sceneText = "fail"
    if ($sceneCheck.town_like) {
        $sceneText = "pass"
    }
    Write-Host ("  Town scene check: {0} (draw calls mean={1:N1}, vertices mean={2:N0})" -f $sceneText, $sceneCheck.draw_calls_mean, $sceneCheck.vertices_mean)
}
if ($null -ne $csvSummary) {
    $fpsStat = $csvSummary.stats["fps"]
    $frameStat = $csvSummary.stats["frame_time_us"]
    $drawStat = $csvSummary.stats["draw_calls"]
    $vertStat = $csvSummary.stats["vertices_processed"]
    if ($null -ne $fpsStat) {
        Write-Host ("  FPS mean={0:N3} median={1:N3} min={2:N3} max={3:N3}" -f $fpsStat.mean, $fpsStat.median, $fpsStat.min, $fpsStat.max)
    }
    if ($null -ne $frameStat) {
        Write-Host ("  Frame time mean={0:N1} us" -f $frameStat.mean)
    }
    if ($null -ne $drawStat -and $null -ne $vertStat) {
        Write-Host ("  Draw calls mean={0:N1}; vertices mean={1:N0}" -f $drawStat.mean, $vertStat.mean)
    }
}

if ($failures.Count -gt 0) {
    foreach ($failure in $failures) {
        Write-Host ("  failure: {0}" -f $failure) -ForegroundColor Red
    }
    exit 1
}
exit 0
