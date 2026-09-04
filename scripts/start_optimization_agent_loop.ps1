param(
    [string]$OutputDir = "runs\optimization_agent_v3_1",
    [int]$Workers = 8
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$script = Join-Path $projectRoot "scripts\run_alternating_v3_1_loop.py"
$logDir = Join-Path $projectRoot $OutputDir
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
& $python $script --output-dir $logDir --workers $Workers
