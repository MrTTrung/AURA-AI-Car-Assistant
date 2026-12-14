# Run every check: backend lint/format/tests, frontend lint/typecheck/tests/build.
# Exits non-zero on the first failure.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Invoke-Step([string]$name, [scriptblock]$block) {
    Write-Host "== $name ==" -ForegroundColor Cyan
    & $block
    if ($LASTEXITCODE -ne 0) { Write-Host "FAILED: $name" -ForegroundColor Red; exit $LASTEXITCODE }
}

Push-Location (Join-Path $root 'backend')
try {
    Invoke-Step 'backend: ruff check' { .\.venv\Scripts\ruff.exe check . }
    Invoke-Step 'backend: ruff format' { .\.venv\Scripts\ruff.exe format --check . }
    Invoke-Step 'backend: pytest' { .\.venv\Scripts\python.exe -m pytest -rs }
} finally { Pop-Location }

Push-Location (Join-Path $root 'frontend')
try {
    Invoke-Step 'frontend: lint' { npm run lint }
    Invoke-Step 'frontend: typecheck' { npm run typecheck }
    Invoke-Step 'frontend: test' { npm test }
    Invoke-Step 'frontend: build' { npm run build }
} finally { Pop-Location }

Write-Host 'All checks passed.' -ForegroundColor Green
