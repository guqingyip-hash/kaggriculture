param(
    [string]$Manifest = "runs\two_loop\large_cycle\cycle_manifest.json",
    [switch]$ReviewLlm
)

$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot ".venv\Scripts\python.exe"
$manifestPath = Join-Path $projectRoot $Manifest
$runDirectory = Split-Path -Parent $manifestPath
$logDirectory = Join-Path $runDirectory "logs"

if (-not (Test-Path -LiteralPath $pythonPath)) { throw "Virtual environment Python not found: $pythonPath" }
if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Manifest not found: $manifestPath" }
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null

$running = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -like "*run_two_loop_cycle.py*" -and $_.CommandLine -like "*$Manifest*" }
if ($running) {
    Write-Host "This cycle is already running (PID $($running.ProcessId))."
    exit 0
}

$arguments = @(
    "scripts\run_two_loop_cycle.py",
    $manifestPath,
    "--runner",
    "scripts.run_v2_two_loop_experiment:run_round"
)
if ($ReviewLlm) { $arguments += "--review-llm" }

$safeName = [IO.Path]::GetFileNameWithoutExtension($manifestPath)
Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot `
    -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory "$safeName.out.log") `
    -RedirectStandardError (Join-Path $logDirectory "$safeName.err.log")
Write-Host "Started background cycle. Check: $logDirectory"
