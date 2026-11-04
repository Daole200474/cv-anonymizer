# Local-only helper. Run from src\anonymize with: .\scripts\run-cv-test.ps1
$ErrorActionPreference = "Stop"

$moduleRoot = Split-Path -Parent $PSScriptRoot
$repositoryRoot = Split-Path -Parent (Split-Path -Parent $moduleRoot)
$runtimeRoot = if ($env:CV_ANONYMIZER_RUNTIME_DIR) { $env:CV_ANONYMIZER_RUNTIME_DIR } else { Join-Path $repositoryRoot "data\private" }
$inputDir = Join-Path $runtimeRoot "cv\raw"
$outputDir = Join-Path $runtimeRoot "cv\anonymized"
$reviewDir = Join-Path $runtimeRoot "cv\reviews"
$mappingFile = Join-Path $runtimeRoot "cv\audit\anonymize-mapping.csv"
$cli = Join-Path $moduleRoot ".venv\Scripts\cv-anonymize.exe"

New-Item -ItemType Directory -Force -Path $outputDir, $reviewDir, (Split-Path -Parent $mappingFile) | Out-Null
$env:CV_ANONYMIZER_RUNTIME_DIR = $runtimeRoot

if (-not (Test-Path -LiteralPath $cli -PathType Leaf)) {
    Write-Error "SETUP_REQUIRED: virtual environment or cv-anonymize command is missing."
    exit 1
}
if (-not (Test-Path -LiteralPath $inputDir -PathType Container)) {
    Write-Error "INPUT_NOT_FOUND: create data\private\cv\raw and put supported test CVs there."
    exit 1
}

$files = Get-ChildItem -LiteralPath $inputDir -File | Where-Object {
    $_.Extension.ToLowerInvariant() -in ".pdf", ".docx", ".png", ".txt"
}
if ($files.Count -eq 0) {
    Write-Error "NO_SUPPORTED_INPUT: data\private\cv\raw has no PDF, DOCX, PNG, or TXT file."
    exit 1
}

& $cli anonymize-all
foreach ($file in $files) {
    & $cli review --input $file.FullName --output $reviewDir
}

Write-Output "done=1"
Write-Output "mapping_file=$mappingFile"
