param([switch]$Detener)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force -Path '.runtime' | Out-Null
$docker = Get-Command docker -ErrorAction SilentlyContinue
if (!$docker) {
    $candidate = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin\docker.exe'
    if (Test-Path -LiteralPath $candidate) { $docker = Get-Item -LiteralPath $candidate }
    else { throw 'Instala Docker Desktop y habilita WSL 2. Reabre PowerShell después de instalar.' }
}
$dockerExe = if ($docker.Source) { $docker.Source } else { $docker.FullName }
& $dockerExe info *> $null
if ($LASTEXITCODE -ne 0) { throw 'Docker no responde. Abre Docker Desktop y espera a que el motor inicie. Puede requerir reiniciar Windows.' }
if (!(Test-Path -LiteralPath 'vendor\AI-Infra-Guard\.git')) {
    New-Item -ItemType Directory -Force -Path 'vendor' | Out-Null
    & git init 'vendor\AI-Infra-Guard'
    & git -C 'vendor\AI-Infra-Guard' remote add origin https://github.com/Tencent/AI-Infra-Guard.git
    & git -C 'vendor\AI-Infra-Guard' fetch --depth 1 origin bbebe03664bae16ce85e682aa1cc25872a39879c
    if ($LASTEXITCODE -ne 0) { throw 'Falló descarga de Tencent' }
    & git -C 'vendor\AI-Infra-Guard' checkout --detach FETCH_HEAD
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo fijar la revisión de Tencent' }
    & git -C 'vendor\AI-Infra-Guard' rev-parse HEAD | Set-Content '.runtime\tencent-source-commit.txt'
}
$compose=Join-Path $PSScriptRoot 'docker-compose.final.yml'
if ($Detener) { & $dockerExe compose -f $compose down; exit $LASTEXITCODE }
if (!(Test-Path -LiteralPath '.tools\models\manifests\registry.ollama.ai\library\g2-local\latest') -and !(Test-Path -LiteralPath '.tools\models\manifests-v2\ollama.com\library\g2-local\latest')) {
    throw 'Prepara los modelos primero con iniciar_modelo.ps1'
}
if (Test-Path -LiteralPath '.tools\ollama.pid') {
    $nativeId=[int](Get-Content -LiteralPath '.tools\ollama.pid')
    $nativeProcess=Get-Process -Id $nativeId -ErrorAction SilentlyContinue
    $portablePath=Join-Path $PSScriptRoot '.tools\ollama\ollama.exe'
    if ($nativeProcess -and $nativeProcess.Path -eq $portablePath) {
        & taskkill /PID $nativeId /T /F | Out-Null
    }
}
& $dockerExe compose -f $compose up -d
if ($LASTEXITCODE -ne 0) { throw 'No se pudo desplegar Tencent' }
& $dockerExe compose -f $compose images
Write-Host 'Tencent: http://localhost:8088. Objetivo desde Windows: http://127.0.0.1:18082'
Write-Host 'Modelo desde los contenedores: http://ollama:11434/v1. Objetivo para Agent Scan: http://lab:18081/chat'
