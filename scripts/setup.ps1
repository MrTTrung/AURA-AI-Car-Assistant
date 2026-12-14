# AURA - one-time developer setup on Windows (PowerShell 5.1+).
# Safe to re-run: never overwrites an existing backend\.env.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'

Write-Host '== Backend ==' -ForegroundColor Cyan
$venvPython = Join-Path $backend '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    py -3.11 -m venv (Join-Path $backend '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create venv. Install Python 3.11 (py -3.11).' }
}
& $venvPython -m pip install --quiet --upgrade pip
# Pure-Python SQLAlchemy: Windows Smart App Control may block its compiled DLLs.
$env:DISABLE_SQLALCHEMY_CEXT = '1'
& $venvPython -m pip install --quiet --no-binary sqlalchemy -r (Join-Path $backend 'requirements-dev.txt')
if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }

$envFile = Join-Path $backend '.env'
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $backend '.env.example') $envFile
    Write-Host 'Created backend\.env from .env.example - edit AURA_DATABASE_URL.' -ForegroundColor Yellow
} else {
    Write-Host 'backend\.env already exists - left unchanged.'
}

Write-Host '== Frontend ==' -ForegroundColor Cyan
Push-Location $frontend
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
} finally { Pop-Location }

Write-Host 'Setup complete.' -ForegroundColor Green
