param(
    [string]$OutputDir = "runs\optimization_agent_v3_1",
    [int]$Workers = 8,
    [int]$TargetOuterCycles = 100,
    [ValidateRange(10, 300)]
    [int]$PollSeconds = 30
)

<#
Continue an existing unattended controller through its expected period limit.

It deliberately resumes only after `research_period_completed`.  A 120k Gate,
data-integrity pause, or API/LLM failure needs human review and is never
overridden by this supervisor.
#>

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$controller = Join-Path $projectRoot "scripts\run_alternating_v3_1_loop.py"
$root = Join-Path $projectRoot $OutputDir
$statusPath = Join-Path $root "status.json"

while ($true) {
    if (-not (Test-Path -LiteralPath $statusPath)) {
        throw "Missing controller status: $statusPath"
    }
    $status = Get-Content -LiteralPath $statusPath -Raw | ConvertFrom-Json
    $completed = [int]$status.outer_iteration

    if ($completed -ge $TargetOuterCycles) {
        Write-Output "Target reached: $completed / $TargetOuterCycles outer cycles."
        exit 0
    }

    if ($status.status -eq "running") {
        Start-Sleep -Seconds $PollSeconds
        continue
    }

    if ($status.status -eq "stopped" -and $status.stop_reason -eq "research_period_completed") {
        Write-Output "Extending normal research-period completion at outer $completed."
        & $python $controller --output-dir $root --workers $Workers `
            --max-outer-cycles $TargetOuterCycles --resume
        continue
    }

    throw "Controller stopped without an automatic-resume authorization: $($status.stop_reason)"
}
