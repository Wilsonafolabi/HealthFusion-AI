$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
Write-Host "[SETUP] Project root detected: $ProjectRoot" -ForegroundColor Cyan

$Dirs = @(
    "data\templates",
    "src\supply",
    "src\procurement",
    "src\waste",
    "src\environmental",
    "src\scenarios",
    "outputs\supply",
    "outputs\procurement",
    "outputs\waste",
    "outputs\environmental",
    "outputs\scenarios",
    "docs",
    "tests"
)
foreach ($d in $Dirs) {
    $full = Join-Path $ProjectRoot $d
    if (-not (Test-Path $full)) {
        New-Item -ItemType Directory -Force -Path $full | Out-Null
        Write-Host "[SETUP] Created missing directory: $d" -ForegroundColor Green
    }
}

$Py = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Error "Virtual environment Python not found at $Py"
    exit 1
}

& $Py -c "import pandas, numpy, fastapi, pydantic, pytest; print('[SETUP] Core Python dependencies verified.')"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host "[SETUP] Challenge gap modules setup complete." -ForegroundColor Green
exit 0
