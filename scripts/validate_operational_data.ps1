param(
    [Parameter(Mandatory=$true)][ValidateSet("supply","procurement","waste","environmental")][string]$Domain,
    [Parameter(Mandatory=$true)][string]$CsvPath
)
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$Py = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $CsvPath)) {
    Write-Error "CSV file not found: $CsvPath"
    exit 1
}

$Code = @"
import json, sys
from src.supply.inventory_analysis import validate_and_analyze_supply_csv
from src.procurement.procurement_analysis import validate_and_analyze_procurement_csv
from src.waste.waste_analysis import validate_and_analyze_waste_csv
from src.environmental.environmental_analysis import validate_and_analyze_environmental_csv

fn = {
    'supply': validate_and_analyze_supply_csv,
    'procurement': validate_and_analyze_procurement_csv,
    'waste': validate_and_analyze_waste_csv,
    'environmental': validate_and_analyze_environmental_csv,
}['$Domain']

res = fn(r'$CsvPath', save_outputs=True)
print(json.dumps(res['validation'], indent=2))
sys.exit(0 if res['is_valid'] else 2)
"@
& $Py -c $Code
exit $LASTEXITCODE
