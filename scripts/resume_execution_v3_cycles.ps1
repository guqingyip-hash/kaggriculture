param(
    [string]$OutputDir = "runs\execution_v3_full\cycle_loop_20_v3_1_20260902",
    [int]$Cycles = 20,
    [int]$Workers = 8
)

# Power-loss/manual-stop recovery entry point for the fixed-macro V3.1
# execution search.  Episode IDs already flushed to JSONL are skipped.
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

& .\.venv\Scripts\python.exe scripts\run_execution_v3_cycles.py `
    runs\execution_v3_full\macro_panels.json `
    --output-dir $OutputDir `
    --cycles $Cycles `
    --population-size 64 `
    --seeds 2 `
    --workers $Workers `
    --resume

exit $LASTEXITCODE
