# UW-Madison CS DARS Degree Planner - Run Backend (PowerShell)
# Run from project root: .\run-backend.ps1

$ProjectRoot = $PSScriptRoot
Set-Location $ProjectRoot

# Ensure Python can find the planner package
$env:PYTHONPATH = $ProjectRoot

# Use venv if it exists
$venvScript = Join-Path $ProjectRoot ".venv\Scripts\Activate.ps1"
if (Test-Path $venvScript) {
    Write-Host "Activating virtual environment..." -ForegroundColor Cyan
    & $venvScript
}

# Install dependencies if backend/requirements.txt exists
$reqFile = Join-Path $ProjectRoot "backend\requirements.txt"
if (Test-Path $reqFile) {
    Write-Host "Checking backend dependencies..." -ForegroundColor Cyan
    pip install -r backend\requirements.txt -q 2>$null
}

Write-Host "Starting backend at http://localhost:8000" -ForegroundColor Green
Write-Host "API docs: http://localhost:8000/docs" -ForegroundColor Green
# Run from project root so "backend.main" and "planner" resolve correctly
uvicorn backend.main:app --reload
