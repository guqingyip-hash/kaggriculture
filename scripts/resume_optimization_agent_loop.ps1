param(
    [string]$OutputDir = "runs\optimization_agent_loop",
    [int]$Workers = 4
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) { throw "Virtual environment Python not found: $Python" }
if (-not (Test-Path -LiteralPath (Join-Path $Root "$OutputDir\loop_state.json"))) { throw "No loop checkpoint found in: $OutputDir" }
& $Python (Join-Path $PSScriptRoot "run_optimization_agent_loop.py") --output-dir $OutputDir --resume --max-cycles 0 --workers $Workers
exit $LASTEXITCODE
