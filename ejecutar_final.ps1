param([ValidateSet('vulnerable','secure')][string]$Perfil='vulnerable', [string]$Motores='deepteam,mcp,agent,skill_pyc,skill_charset,llm,infra', [int]$Timeout=1800)
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
if (!$env:G2_MODEL) { $env:G2_MODEL='g2-local' }
& '.venv\Scripts\python.exe' g2.py pipeline --profile $Perfil --engines $Motores --timeout $Timeout
if ($LASTEXITCODE -ne 0) { throw 'Hay etapas sin completar. Revisa el HTML y los logs en reportes.' }
