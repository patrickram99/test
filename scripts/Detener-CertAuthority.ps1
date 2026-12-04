$ErrorActionPreference = 'Stop'
$processFile = Join-Path $PSScriptRoot '..\.local\procesos.json'
if (Test-Path -LiteralPath $processFile) {
    foreach ($record in (Get-Content -Raw -LiteralPath $processFile | ConvertFrom-Json)) {
        $runningProcess = Get-Process -Id $record.id -ErrorAction SilentlyContinue
        if ($runningProcess -and $runningProcess.StartTime.ToUniversalTime().ToString('o') -eq $record.started) {
            Stop-Process -Id $runningProcess.Id
            Write-Output ("Detenido: " + $record.service)
        }
    }
}
