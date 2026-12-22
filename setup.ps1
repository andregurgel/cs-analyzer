# Prepara o ambiente. Os dados e o ambiente Python ficam fora do OneDrive.
$ErrorActionPreference = 'Stop'
$python = "$env:LOCALAPPDATA\cs-analyzer\venv\Scripts\python.exe"

function Invoke-Step([scriptblock]$Step) {
    & $Step
    if ($LASTEXITCODE -ne 0) { throw "Falhou: $Step" }
}

if (-not (Test-Path $python)) {
    Invoke-Step { python -m venv "$env:LOCALAPPDATA\cs-analyzer\venv" }
}
Invoke-Step { & $python -m pip install --quiet -r "$PSScriptRoot\backend\requirements-dev.txt" }

Push-Location "$PSScriptRoot\frontend"
try {
    Invoke-Step { npm ci --no-fund --no-audit }
    Invoke-Step { npm run build }
} finally {
    Pop-Location
}
& "$PSScriptRoot\atalho.ps1"
Write-Host 'Pronto. Abra o CS Analyzer pelo atalho.'
