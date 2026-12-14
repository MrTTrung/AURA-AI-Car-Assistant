# Run the Vite dev server on http://localhost:5173 (proxies /api to the backend)
$ErrorActionPreference = 'Stop'
$frontend = Join-Path (Split-Path -Parent $PSScriptRoot) 'frontend'
Push-Location $frontend
try {
    npm run dev
} finally { Pop-Location }
