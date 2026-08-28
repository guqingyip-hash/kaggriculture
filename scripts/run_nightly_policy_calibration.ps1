<#
Run a diverse, resumable real-rollout label collection overnight.

This deliberately does not evaluate all 1,000 genomes.  The selected ranks
cover the proxy's top, middle, and tail so a future surrogate learns where the
cheap proxy is correct and where it is misleading.

Usage:
  .\scripts\run_nightly_policy_calibration.ps1
  .\scripts\run_nightly_policy_calibration.ps1 -Resume
#>

param(
    [switch]$Resume
)

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

$ranks = '1,2,3,4,5,6,7,8,9,10,12,15,20,25,30,40,50,60,70,85,100,120,140,160,180,200,230,260,290,320,350,380,410,440,470,500,550,600,650,700,750,800,850,900,930,950,970,985,995,1000'
$arguments = @(
    'scripts\evaluate_policy_population.py',
    'runs\populations\mechanistic_population_20260826_1000.json',
    '--ranks', $ranks,
    '--opponents',
    'modern_hold_release',
    'modern_global_v5',
    'modern_town_demand',
    'modern_market_scarcity',
    'modern_optimization',
    '--seeds', '1',
    '--start-seed', '32000',
    '--output', 'runs\labels\nightly_calibration_20260826.jsonl'
)

if ($Resume) {
    $arguments += '--resume'
}

& .\.venv\Scripts\python.exe @arguments
exit $LASTEXITCODE
