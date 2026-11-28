param([string]$CsvPath = "")
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$Py = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

$Code = @"
import json
from src.supply.inventory_analysis import get_supply_status, validate_and_analyze_supply_csv
res = validate_and_analyze_supply_csv(r'$CsvPath', save_outputs=True) if r'$CsvPath' else get_supply_status()
print(json.dumps({'has_measured_data': res.get('has_measured_data'), 'provenance': res.get('provenance'), 'summary': res.get('summary')}, indent=2))
"@
& $Py -c $Code
exit $LASTEXITCODE
