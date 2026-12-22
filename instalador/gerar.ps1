# Gera o instalador para Windows. Tudo fica fora do OneDrive, em %LOCALAPPDATA%\cs-analyzer-build.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$build = "$env:LOCALAPPDATA\cs-analyzer-build"
$python = "$build\venv\Scripts\python.exe"

function Invoke-Step([scriptblock]$Step) {
    & $Step
    if ($LASTEXITCODE -ne 0) { throw "Falhou: $Step" }
}

$iscc = "$env:LOCALAPPDATA\Programs", ${env:ProgramFiles(x86)}, $env:ProgramFiles |
    ForEach-Object { "$_\Inno Setup 6\ISCC.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Instale o Inno Setup: winget install --id JRSoftware.InnoSetup -e' }

# Ambiente separado, so com o que vai no instalador.
if (-not (Test-Path $python)) { Invoke-Step { python -m venv "$build\venv" } }
Invoke-Step { & $python -m pip install --quiet --disable-pip-version-check -r "$root\backend\requirements.txt" pyinstaller==6.22.3 }

Push-Location "$root\frontend"
try {
    if (-not (Test-Path node_modules)) { Invoke-Step { npm ci --no-fund --no-audit } }
    Invoke-Step { npm run build }
} finally {
    Pop-Location
}
Invoke-Step { & $python "$PSScriptRoot\licencas.py" "$root\frontend\node_modules" "$root\LICENCAS.txt" }

# Vai junto para o usuario nao depender de baixar do GitHub. O SHA-256 e conferido.
$env:PYTHONPATH = "$root\backend"
Invoke-Step { & $python -c 'import sys, pathlib; from cs_analyzer.steam import boiler; boiler.install(pathlib.Path(sys.argv[1]))' "$build\boiler-writter" }
$env:PYTHONPATH = $null

$version = [regex]::Match((Get-Content "$root\backend\cs_analyzer\__init__.py" -Raw), '__version__ = "(.+?)"').Groups[1].Value
Invoke-Step { & $python "$PSScriptRoot\notas.py" $version "$build\notas-$version.md" }
Invoke-Step {
    & $python -m PyInstaller --noconfirm --clean --log-level ERROR --windowed --name 'CS Analyzer' `
        --icon "$root\cs-analyzer.ico" --paths "$root\backend" `
        --add-data "$root\frontend\dist;frontend\dist" `
        --add-data "$build\boiler-writter;boiler-writter" `
        --add-data "$root\backend\cs_analyzer\novidades.json;cs_analyzer" `
        --collect-all awpy --collect-submodules uvicorn --copy-metadata awpy `
        --copy-metadata keyring --hidden-import keyring.backends.Windows `
        --exclude-module cs_analyzer.ai.claude_code `
        --distpath "$build\app" --workpath "$build\work" --specpath "$build" `
        "$root\backend\cs_analyzer\__main__.py"
}
Invoke-Step { & $iscc /Q "/DVersao=$version" "/DOrigem=$build\app\CS Analyzer" "/DSaida=$build" "$PSScriptRoot\cs-analyzer.iss" }
Get-Item "$build\CS-Analyzer-Setup-$version.exe" | ForEach-Object { "$($_.FullName) ($([int]($_.Length / 1MB)) MB)" }
