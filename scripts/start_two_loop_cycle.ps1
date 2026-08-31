param(
    [string]$Manifest = "runs\two_loop\large_cycle\cycle_manifest.json",
    [switch]$ReviewLlm
)

$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot ".venv\Scripts\python.exe"
$manifestPath = Join-Path $projectRoot $Manifest
$runDirectory = Split-Path -Parent $manifestPath
$logDirectory = Join-Path $runDirectory "logs"
$statePath = Join-Path $runDirectory "cycle_state.json"

if (-not (Test-Path -LiteralPath $pythonPath)) { throw "Virtual environment Python not found: $pythonPath" }
if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Manifest not found: $manifestPath" }
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null

$running = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -like "*run_two_loop_cycle.py*" -and $_.CommandLine -like "*$Manifest*" }
$safeName = [IO.Path]::GetFileNameWithoutExtension($manifestPath)
if ($running) {
    Write-Host "This cycle is already running (PID $($running.ProcessId))."
} else {
    $arguments = @(
        "scripts\run_two_loop_cycle.py",
        $manifestPath,
        "--runner",
        "scripts.run_v2_two_loop_experiment:run_round"
    )
    $llmConfigured = [bool]$env:RESEARCH_LLM_BASE_URL -and
        [bool]$env:RESEARCH_LLM_API_KEY -and
        [bool]$env:RESEARCH_LLM_MODEL
    if ($ReviewLlm -or $llmConfigured) { $arguments += "--review-llm" }
    Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory "$safeName.out.log") `
        -RedirectStandardError (Join-Path $logDirectory "$safeName.err.log")
    Write-Host "Started background cycle. Check: $logDirectory"
}

$watching = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -like "*watch_two_loop_cycle.py*" -and $_.CommandLine -like "*$Manifest*" }
if (-not $watching) {
    $watchArguments = @(
        "scripts\watch_two_loop_cycle.py",
        $statePath,
        "--output-dir",
        $runDirectory,
        "--poll-seconds",
        "60",
        "--alert",
        (Join-Path $runDirectory "120k_alert.json")
    )
    Start-Process -FilePath $pythonPath -ArgumentList $watchArguments -WorkingDirectory $projectRoot `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory "$safeName.watcher.out.log") `
        -RedirectStandardError (Join-Path $logDirectory "$safeName.watcher.err.log")
    Write-Host "Started 120k watcher. Alert: $(Join-Path $runDirectory '120k_alert.json')"
}
