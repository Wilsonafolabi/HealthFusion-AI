$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$Py = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

& $Py -m pytest tests/test_supply_analysis.py tests/test_procurement_analysis.py tests/test_waste_analysis.py tests/test_environmental_analysis.py -v
exit $LASTEXITCODE
