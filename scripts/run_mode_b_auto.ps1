<#
.SYNOPSIS
  Autonomous 70-Second RAS Shorts runner & Council CLI account switcher for `mode_b` (`creator-tools`).

.EXAMPLES
  # Check current council CLI account & quota buckets:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_mode_b_auto.ps1 -AuthStatus

  # Switch to a different account when council quota is exhausted:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_mode_b_auto.ps1 -SwitchCouncilAuth

  # Switch account headlessly (prints URL, paste code):
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_mode_b_auto.ps1 -SwitchCouncilAuth -NoBrowser

  # Run full hands-off cycle (sweep -> due -> 3-model council write -> render + hook_xray.html -> publish):
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_mode_b_auto.ps1 -UseRadar

  # Generate verified script + rendered MP4 + hook_xray.html locally without uploading:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_mode_b_auto.ps1 -RenderOnly -UseRadar

  # Register a daily Windows Scheduled Task at 17:30 local time:
  powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_mode_b_auto.ps1 -RegisterDailyTask -At "17:30"
#>
param(
    [string]$Channel = "mode_b",
    [ValidateSet("council", "claude", "codex")]
    [string]$Provider = "council",
    [string]$Topic = "",
    [switch]$UseRadar,
    [switch]$AuthStatus,
    [switch]$SwitchCouncilAuth,
    [switch]$NoBrowser,
    [switch]$RenderOnly,
    [switch]$DryRun,
    [switch]$Force,
    [switch]$RegisterDailyTask,
    [string]$At = "17:30"
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    $CommonGit = (& git -C $RepoRoot rev-parse --git-common-dir 2>$null)
    if ($CommonGit) {
        $MainRoot = (Resolve-Path (Join-Path $CommonGit "..")).Path
        $AltPython = Join-Path $MainRoot ".venv\Scripts\python.exe"
        if (Test-Path $AltPython) { $PythonExe = $AltPython }
    }
}
if (-not (Test-Path $PythonExe)) {
    throw "Missing virtualenv Python at $PythonExe"
}

if ($RegisterDailyTask) {
    $TaskName = "CreatorTools-ModeB-70s-Auto"
    $ScriptPath = $MyInvocation.MyCommand.Path
    $RadarFlag = if ($UseRadar) { " -UseRadar" } else { "" }
    $Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$ScriptPath`" -Channel $Channel -Provider $Provider$RadarFlag" -WorkingDirectory $RepoRoot
    $Trigger = New-ScheduledTaskTrigger -Daily -At $At
    $Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
    Write-Output ("REGISTERED_SCHEDULED_TASK: {0} daily at {1}" -f $TaskName, $At)
    exit 0
}

Push-Location $RepoRoot
$SpawnedOllama = $null
try {
    if ($AuthStatus -or $SwitchCouncilAuth) {
        $AuthArgs = @("-m", "studio", "council-auth")
        if ($SwitchCouncilAuth) { $AuthArgs += "--switch" }
        if ($NoBrowser) { $AuthArgs += "--no-browser" }
        & $PythonExe @AuthArgs
        exit $LASTEXITCODE
    }

    if (-not $DryRun) {
        $OllamaUp = $false
        try {
            Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2 -ErrorAction Stop | Out-Null
            $OllamaUp = $true
        } catch {
            $OllamaUp = $false
        }
        if (-not $OllamaUp) {
            $OllamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
            $OllamaExe = if ($OllamaCmd) { $OllamaCmd.Source } else { Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe" }
            if (Test-Path $OllamaExe) {
                $SpawnedOllama = Start-Process -FilePath $OllamaExe -ArgumentList "serve" -WindowStyle Hidden -PassThru
                for ($w = 0; $w -lt 20; $w++) {
                    Start-Sleep -Milliseconds 400
                    try {
                        Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2 -ErrorAction Stop | Out-Null
                        break
                    } catch {}
                }
            }
        }
    }

    $AutoArgs = @("-m", "studio", "auto", "--channel", $Channel, "--provider", $Provider)
    if ($Topic) { $AutoArgs += @("--topic", $Topic) }
    if ($UseRadar) { $AutoArgs += "--use-radar" }
    if ($RenderOnly) { $AutoArgs += "--render-only" }
    if ($DryRun) { $AutoArgs += "--dry-run" }
    if ($Force) { $AutoArgs += "--force" }

    $LogDir = Join-Path $RepoRoot "studio_data\logs"
    if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }
    $Stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
    $LogFile = Join-Path $LogDir ("auto-{0}-{1}.json" -f $Channel, $Stamp)

    $Output = & $PythonExe @AutoArgs
    $ExitCode = $LASTEXITCODE
    $Output | Out-File -FilePath $LogFile -Encoding utf8
    Write-Output $Output
    exit $ExitCode
}
finally {
    if ($null -ne $SpawnedOllama) {
        & taskkill /PID $SpawnedOllama.Id /T /F *> $null
    }
    Pop-Location
}
