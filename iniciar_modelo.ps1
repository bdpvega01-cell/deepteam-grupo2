param([string]$Modelo = 'qwen2.5:1.5b')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
$ollama = Join-Path $PSScriptRoot '.tools\ollama\ollama.exe'
if (!(Test-Path -LiteralPath $ollama)) { throw 'Ejecuta instalar.ps1 primero' }
$env:OLLAMA_MODELS = Join-Path $PSScriptRoot '.tools\models'
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_MAX_LOADED_MODELS = '1'
try { $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3 }
catch {
    $serverProcess=Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $PSScriptRoot '.tools\ollama-stdout.log') -RedirectStandardError (Join-Path $PSScriptRoot '.tools\ollama-stderr.log')
    $serverProcess.Id | Set-Content -LiteralPath '.tools\ollama.pid'
    $ready = $false
    for ($i=0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try { $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 2; $ready=$true; break } catch {}
    }
    if (!$ready) { throw 'Ollama no inició. Revisa .tools\ollama-stderr.log' }
}
$installedModels=(Invoke-RestMethod 'http://127.0.0.1:11434/api/tags' -TimeoutSec 5).models.name
if ($installedModels -contains $Modelo) {
    Write-Host "Usando modelo ya descargado: $Modelo"
} else {
    & $ollama pull $Modelo
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo descargar el modelo' }
}
if ($Modelo -eq 'qwen2.5:1.5b') {
    & $ollama create g2-local -f Modelfile
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el perfil del modelo' }
}
if ($Modelo -eq 'qwen2.5:3b') {
    & $ollama create g2-scanner -f Modelfile.scan
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el perfil de 3B' }
    Write-Host "Para evaluar con 3B configura: `$env:G2_MODEL='g2-scanner'"
}
Write-Host "Modelo listo. El perfil predeterminado del laboratorio es g2-local."
