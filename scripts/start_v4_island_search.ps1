$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

& .\.venv\Scripts\python.exe scripts\run_v4_island_search.py `
  --output-dir runs\optimization_agent_v4\island_search `
  --generations 20 --population-size 64 --seeds 2 --workers 8 `
  --v3-macro-panels runs\optimization_agent_v3_1\outer_030\macro\cycle_004\macro_panels.json `
  --v3-execution runs\optimization_agent_v3_1\outer_030\execution\execution_incumbent.json `
  --resume
