param([switch]$OmitirOllama)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'
function Run-PythonStep([string[]]$Arguments) {
    & python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Falló python $Arguments" }
}
$environments = @(
    @{ Name='.venv'; Requirements='requirements-deepteam.txt' },
    @{ Name='.venv-aig'; Requirements='requirements-final.txt' },
    @{ Name='.venv-model'; Requirements='requirements-model.txt' }
)
foreach ($item in $environments) {
    if (!(Test-Path -LiteralPath "$($item.Name)\Scripts\python.exe")) {
        Run-PythonStep -Arguments @('-m','venv',$item.Name)
    }
    & "$($item.Name)\Scripts\python.exe" -m pip install -r $item.Requirements
    if ($LASTEXITCODE -ne 0) { throw "Falló instalación de $($item.Name)" }
    & "$($item.Name)\Scripts\python.exe" -m pip check
    if ($LASTEXITCODE -ne 0) { throw "Dependencias incompatibles en $($item.Name)" }
}
if (!$OmitirOllama -and !(Test-Path -LiteralPath '.tools\ollama\ollama.exe')) {
    New-Item -ItemType Directory -Force -Path '.tools' | Out-Null
    Invoke-WebRequest -Uri 'https://ollama.com/download/ollama-windows-amd64.zip' -OutFile '.tools\ollama.zip'
    Expand-Archive -LiteralPath '.tools\ollama.zip' -DestinationPath '.tools\ollama' -Force
}
& '.venv\Scripts\python.exe' g2.py fixtures
Write-Host 'Instalación completa. Ejecuta .\iniciar_modelo.ps1 y luego .\ejecutar_final.ps1'
