param([string]$ProcurementCsvPath = "", [string]$WasteCsvPath = "")
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$Py = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

$Code = @"
import json
from src.procurement.procurement_analysis import get_procurement_status, validate_and_analyze_procurement_csv
from src.waste.waste_analysis import get_waste_status, validate_and_analyze_waste_csv
p = validate_and_analyze_procurement_csv(r'$ProcurementCsvPath', save_outputs=True) if r'$ProcurementCsvPath' else get_procurement_status()
w = validate_and_analyze_waste_csv(r'$WasteCsvPath', save_outputs=True) if r'$WasteCsvPath' else get_waste_status()
print(json.dumps({'procurement': p.get('provenance'), 'waste': w.get('provenance')}, indent=2))
"@
& $Py -c $Code
exit $LASTEXITCODE
