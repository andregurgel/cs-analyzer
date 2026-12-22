# Cria o atalho "CS Analyzer" na Area de Trabalho e no Menu Iniciar.
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in 'Desktop', 'Programs') {
    $link = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath($folder)) 'CS Analyzer.lnk'))
    $link.TargetPath = "$env:LOCALAPPDATA\cs-analyzer\venv\Scripts\pythonw.exe"
    $link.Arguments = '-m cs_analyzer --background'
    $link.WorkingDirectory = "$PSScriptRoot\backend"
    $link.IconLocation = "$PSScriptRoot\cs-analyzer.ico"
    $link.Description = 'Analise das suas partidas de CS2'
    $link.Save()
}
Write-Host 'Atalho criado na Area de Trabalho e no Menu Iniciar.'
