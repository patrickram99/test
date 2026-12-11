$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$sourceDir = Join-Path $projectRoot 'docs\entrega\latex'
$outputDir = Join-Path $projectRoot 'output\pdf'
if (-not (Get-Command tectonic -ErrorAction SilentlyContinue)) { throw 'Instala Tectonic para compilar las fuentes LaTeX.' }
New-Item -ItemType Directory -Force $outputDir | Out-Null
Push-Location $sourceDir
try {
    foreach ($document in @('Manual_Usuario_CertAuthority.tex', 'Memoria_Tecnica_CertAuthority.tex')) {
        & tectonic --outdir $outputDir $document
        if ($LASTEXITCODE -ne 0) { throw ('Error al compilar ' + $document) }
    }
} finally { Pop-Location }
Write-Output ('Documentos compilados en ' + $outputDir)
