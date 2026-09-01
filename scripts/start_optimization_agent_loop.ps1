param(
    [string]$OutputDir = "runs\optimization_agent_loop",
    [string]$BootstrapReview = "runs\execution_incumbent_e2e6_20260901\llm_review_after_incumbent.json",
    [int]$Workers = 8
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) { throw "Virtual environment Python not found: $Python" }
if (-not (Test-Path -LiteralPath (Join-Path $Root $BootstrapReview))) { throw "Bootstrap review not found: $BootstrapReview" }
& $Python (Join-Path $PSScriptRoot "run_optimization_agent_loop.py") --output-dir $OutputDir --bootstrap-review $BootstrapReview --max-cycles 0 --workers $Workers
exit $LASTEXITCODE
