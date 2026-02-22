# UW-Madison CS DARS Degree Planner - Run Frontend (PowerShell)
# Run from project root: .\run-frontend.ps1

$ProjectRoot = $PSScriptRoot
$FrontendDir = Join-Path $ProjectRoot "frontend"

if (-not (Test-Path $FrontendDir)) {
    Write-Error "Frontend folder not found: $FrontendDir"
    exit 1
}

Set-Location $FrontendDir

# Install npm dependencies if node_modules missing
if (-not (Test-Path "node_modules")) {
    Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
    npm install
}

Write-Host "Starting frontend at http://localhost:5173" -ForegroundColor Green
Write-Host "Ensure backend is running on port 8000 for API calls." -ForegroundColor Yellow
npm run dev
