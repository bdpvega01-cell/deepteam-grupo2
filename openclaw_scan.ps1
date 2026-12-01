param([int]$Puerto = 18789)
# Escaneo OpenClaw del G2:
#  1) Auditoría de seguridad de OpenClaw (la misma que usa la skill edgeone-clawscan de Tencent, paso 1)
#     sobre una configuración vulnerable y otra corregida.
#  2) Gateway vulnerable en localhost + motor Infra real de Tencent (catálogo completo: fingerprint + CVE).
# Todo es local: el gateway escucha solo en 127.0.0.1 y no se conectan canales ni cuentas reales.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = '1'
$lab = Join-Path $PSScriptRoot 'openclaw'
if (!(Test-Path -LiteralPath "$lab\node_modules\openclaw\openclaw.mjs")) {
    Push-Location $lab; & npm install --no-audit --no-fund; Pop-Location
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo instalar OpenClaw (requiere Node 22.12+)' }
}
$cli = "$lab\node_modules\openclaw\openclaw.mjs"
$out = Join-Path $PSScriptRoot ('reportes\openclaw-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Force -Path $out | Out-Null
& node $cli --version | Set-Content "$out\openclaw-version.txt"

# Permisos del perfil corregido (control recomendado por la auditoría)
$secure = "$lab\state-secure"
& icacls $secure /inheritance:r /grant:r "${env:USERDOMAIN}\${env:USERNAME}:(OI)(CI)F" /grant:r 'SYSTEM:(OI)(CI)F' | Out-Null
& icacls "$secure\openclaw.json" /inheritance:r /grant:r "${env:USERDOMAIN}\${env:USERNAME}:F" /grant:r 'SYSTEM:F' | Out-Null

foreach ($perfil in 'vulnerable', 'secure') {
    $env:OPENCLAW_STATE_DIR = "$lab\state-$perfil"
    $env:OPENCLAW_CONFIG_PATH = "$lab\state-$perfil\openclaw.json"
    $json = & node $cli security audit --json 2>$null
    $json | Set-Content -Encoding utf8 "$out\audit-$perfil.json"
    $s = ($json | ConvertFrom-Json).summary
    Write-Host ("[audit {0}] critical={1} warn={2} info={3}" -f $perfil, $s.critical, $s.warn, $s.info)
}

# Gateway vulnerable para el escaneo Infra de Tencent
$env:OPENCLAW_STATE_DIR = "$lab\state-vulnerable"
$env:OPENCLAW_CONFIG_PATH = "$lab\state-vulnerable\openclaw.json"
$gw = Start-Process -FilePath 'node' -ArgumentList "`"$cli`"", 'gateway', '--port', $Puerto -PassThru -WindowStyle Hidden `
      -RedirectStandardOutput "$out\gateway.log" -RedirectStandardError "$out\gateway-err.log"
try {
    $ok = $false
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep 1
        try { $null = Invoke-WebRequest "http://127.0.0.1:$Puerto/" -UseBasicParsing -TimeoutSec 2; $ok = $true; break } catch {}
    }
    if (!$ok) { throw 'El gateway de OpenClaw no respondió' }
    & cmd /c "`"$PSScriptRoot\.venv-aig\Scripts\python.exe`" -m final.aig_entry infra -t http://127.0.0.1:$Puerto --json -o `"$out\infra-openclaw.json`" --lang en --timeout 5 > `"$out\infra-openclaw.log`" 2>&1"
    $r = Get-Content "$out\infra-openclaw.json" -Raw | ConvertFrom-Json
    $adv = @($r | ForEach-Object { $_.advisories })
    $sev = $adv | Group-Object { $_.info.severity } | ForEach-Object { "$($_.Name)=$($_.Count)" }
    Write-Host ("[infra] fingerprint: {0} | advisories: {1} ({2})" -f (($r.fingerprints.name) -join ','), $adv.Count, ($sev -join ', '))
} finally {
    & taskkill /PID $gw.Id /T /F | Out-Null
}
Write-Host "Evidencia: $out"
