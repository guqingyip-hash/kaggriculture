param(
    [Parameter(Mandatory = $true)]
    [int]$InstallerPid,
    [string]$EnvironmentName = "kaggriculture-ml",
    [string]$RunsRoot = "runs\optimization_agent_v3_1",
    [string]$OutputDir = "runs\neural_surrogate_v1\gpu_20260905",
    [ValidateRange(1, 240)]
    [int]$TimeoutMinutes = 90
)

<#
One-shot handoff from a CUDA PyTorch installation to a shadow-model training
run.  It refuses to train on CPU: a failed CUDA verification is a terminal
error, not a silent fallback.  The competition entry point is never invoked.
#>

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = "C:\Users\spsye\anaconda3\envs\$EnvironmentName\python.exe"
$trainer = Join-Path $projectRoot "scripts\train_joint_neural_surrogate.py"
$deadline = (Get-Date).AddMinutes($TimeoutMinutes)

while (Get-Process -Id $InstallerPid -ErrorAction SilentlyContinue) {
    if ((Get-Date) -gt $deadline) {
        throw "Timed out waiting for CUDA PyTorch installer PID $InstallerPid"
    }
    Start-Sleep -Seconds 30
}

$verification = & $python -c "import json, torch; ok = bool(torch.cuda.is_available()); print(json.dumps({'torch': torch.__version__, 'cuda': torch.version.cuda, 'available': ok, 'device': torch.cuda.get_device_name(0) if ok else None}))"
$cuda = $verification | Select-Object -Last 1 | ConvertFrom-Json
if (-not $cuda.available) {
    throw "CUDA verification failed after installation: $verification"
}
Write-Output "GPU verified: $($cuda.device), CUDA $($cuda.cuda), Torch $($cuda.torch)"

& $python $trainer $RunsRoot `
    --output-dir $OutputDir --epochs 40 --batch-size 2048 `
    --max-pairs 60000 --device cuda
