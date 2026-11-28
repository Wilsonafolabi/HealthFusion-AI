param([double]$Budget = 320.0)
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$Py = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

$Code = @"
import json
from src.scenarios.resource_sustainability import compare_sustainability_scenarios, run_sustainability_allocation_comparison
sc = compare_sustainability_scenarios(save_outputs=True)
al = run_sustainability_allocation_comparison(total_budget=$Budget, save_outputs=True)
print(json.dumps({'banner': sc['simulation_banner'], 'scenarios_evaluated': len(sc['comparison_table']), 'allocation_strategies': len(al['strategy_comparison'])}, indent=2))
"@
& $Py -c $Code
exit $LASTEXITCODE
