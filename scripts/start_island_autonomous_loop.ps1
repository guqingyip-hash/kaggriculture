param(
    [string]$OutputDir = "runs\autonomous_island_loop",
    [int]$MaxCycles = 3,
    [switch]$ReviewLlm,
    [switch]$Resume
)

$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot ".venv\Scripts\python.exe"
$outputPath = Join-Path $projectRoot $OutputDir
$controlPath = Join-Path $outputPath "autonomous_state.json"
$stdoutPath = Join-Path $outputPath "autonomous_loop.stdout.log"
$stderrPath = Join-Path $outputPath "autonomous_loop.stderr.log"

if (-not (Test-Path -LiteralPath $pythonPath)) { throw "Virtual environment Python not found: $pythonPath" }
New-Item -ItemType Directory -Force -Path $outputPath | Out-Null

$running = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -like "*run_island_autonomous_loop.py*" -and $_.CommandLine -like "*$OutputDir*" }
if ($running) {
    Write-Host "This autonomous loop is already running (PID $($running.ProcessId))."
    exit 0
}

$arguments = @(
    "scripts\run_island_autonomous_loop.py",
    "--output-dir", $outputPath,
    "--max-cycles", $MaxCycles,
    "--workers", "8"
)
if ($ReviewLlm) { $arguments += "--review-llm" }
if ($Resume) { $arguments += "--resume" }

Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot `
    -WindowStyle Hidden -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath
Write-Host "Started autonomous island loop."
Write-Host "Control: $controlPath"
Write-Host "Stdout: $stdoutPath"
Write-Host "Stderr: $stderrPath"
