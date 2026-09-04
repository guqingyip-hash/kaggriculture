param(
    [string]$OutputDir = "runs\optimization_agent_v3_1",
    [int]$Workers = 8,
    # The default deliberately extends a completed research period.
    # It does not override a 120k or safety Gate.
    [int]$MaxOuterCycles = 100
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$script = Join-Path $projectRoot "scripts\run_alternating_v3_1_loop.py"
$logDir = Join-Path $projectRoot $OutputDir
& $python $script --output-dir $logDir --workers $Workers `
    --max-outer-cycles $MaxOuterCycles --resume
