# UW-Madison CS DARS Degree Planner - One-time setup (PowerShell)
# Run from project root: .\setup.ps1

$ProjectRoot = $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "=== DARS Degree Planner Setup ===" -ForegroundColor Cyan

# Python venv
if (-not (Test-Path ".venv")) {
    Write-Host "Creating Python virtual environment..." -ForegroundColor Cyan
    python -m venv .venv
}
$activate = Join-Path $ProjectRoot ".venv\Scripts\Activate.ps1"
if (Test-Path $activate) {
    & $activate
}
Write-Host "Installing Python dependencies..." -ForegroundColor Cyan
pip install -r backend\requirements.txt
pip install pytest -q 2>$null

# Frontend
Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
Set-Location (Join-Path $ProjectRoot "frontend")
npm install
Set-Location $ProjectRoot

Write-Host ""
Write-Host "Setup complete. To run:" -ForegroundColor Green
Write-Host "  Backend:  .\run-backend.ps1" -ForegroundColor White
Write-Host "  Frontend: .\run-frontend.ps1  (in a second terminal)" -ForegroundColor White
Write-Host "  Tests:    pytest planner\tests\ -v" -ForegroundColor White
