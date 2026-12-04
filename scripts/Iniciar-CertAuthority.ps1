$ErrorActionPreference = 'Stop'
$projectRoot = Join-Path $PSScriptRoot '..'
$projectRoot = (Resolve-Path -LiteralPath $projectRoot).Path
$backendDir = Join-Path $projectRoot 'backend'
$frontendDir = Join-Path $projectRoot 'frontend'
$pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'
$nodeExe = (Get-Command node.exe).Source
$viteScript = Join-Path $frontendDir 'node_modules\vite\bin\vite.js'
$logDir = Join-Path $projectRoot '.local'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

foreach ($localPort in @(8000, 5173)) {
    $probe = New-Object System.Net.Sockets.TcpClient
    try {
        $probe.Connect('127.0.0.1', $localPort)
        throw "El puerto $localPort ya esta ocupado. Comprueba si CertAuthority ya esta abierto."
    } catch [System.Net.Sockets.SocketException] {
        # Puerto disponible.
    } finally { $probe.Dispose() }
}
if (-not (Test-Path -LiteralPath $viteScript)) { throw 'Faltan dependencias del frontend. Ejecuta npm install en test/frontend.' }

Push-Location $backendDir
try {
    & $pythonExe -c "from pathlib import Path; import secrets; p=Path('.env'); p.exists() or p.write_text('DATABASE_URL=sqlite:///laboratorio.db\nKEYS_DIR=./keys\nCA_KEY_PASSPHRASE='+secrets.token_urlsafe(48)+'\nPUBLIC_BASE_URL=http://localhost:5173\nCORS_ORIGINS=http://localhost:5173\n', encoding='utf-8')"
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo preparar la configuracion local.' }
    & $pythonExe -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron aplicar las migraciones.' }
} finally { Pop-Location }

$backendProcess = Start-Process -FilePath $pythonExe -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 8000' -WorkingDirectory $backendDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir 'api.out.log') -RedirectStandardError (Join-Path $logDir 'api.err.log') -PassThru
try {
    $previousApiTarget = $env:VITE_API_TARGET
    $env:VITE_API_TARGET = 'http://127.0.0.1:8000'
    $frontendProcess = Start-Process -FilePath $nodeExe -ArgumentList ('"' + $viteScript + '" --host 127.0.0.1 --port 5173 --strictPort') -WorkingDirectory $frontendDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir 'web.out.log') -RedirectStandardError (Join-Path $logDir 'web.err.log') -PassThru
} catch {
    Stop-Process -Id $backendProcess.Id -ErrorAction SilentlyContinue
    throw
} finally {
    $env:VITE_API_TARGET = $previousApiTarget
}
@(
    @{ id = $backendProcess.Id; started = $backendProcess.StartTime.ToUniversalTime().ToString('o'); service = 'api' },
    @{ id = $frontendProcess.Id; started = $frontendProcess.StartTime.ToUniversalTime().ToString('o'); service = 'web' }
) | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $logDir 'procesos.json')

$ready = $false
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    try {
        $apiResponse = Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 2
        $webResponse = Invoke-WebRequest 'http://127.0.0.1:5173' -UseBasicParsing -TimeoutSec 2
        if ($apiResponse.status -eq 'ok' -and $webResponse.StatusCode -eq 200) { $ready = $true; break }
    } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $ready) {
    Stop-Process -Id $backendProcess.Id,$frontendProcess.Id -ErrorAction SilentlyContinue
    throw "Los servicios no arrancaron correctamente. Revisa $logDir."
}
Write-Output 'CertAuthority iniciado: http://localhost:5173'
Write-Output 'API y Swagger: http://localhost:8000/docs'
