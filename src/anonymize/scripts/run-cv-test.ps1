# Local-only helper. Run from the project root with: .\scripts\run-cv-test.ps1
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$inputDir = Join-Path $projectRoot "private_inputs"
$outputDir = Join-Path $projectRoot "private_outputs"
$reviewDir = Join-Path $projectRoot "protected_reviews"
$cli = Join-Path $projectRoot ".venv\Scripts\cv-anonymize.exe"
$viModel = Join-Path $projectRoot "models\ner\vi"
$enModel = Join-Path $projectRoot "models\ner\en"

if (-not (Test-Path -LiteralPath $cli -PathType Leaf)) {
    Write-Error "SETUP_REQUIRED: virtual environment or cv-anonymize command is missing."
    exit 1
}
if (-not (Test-Path -LiteralPath $inputDir -PathType Container)) {
    Write-Error "INPUT_NOT_FOUND: create private_inputs and put supported test CVs there."
    exit 1
}
if (-not (Test-Path -LiteralPath $reviewDir -PathType Container)) {
    Write-Error "PROTECTED_REVIEW_DIR_MISSING: create and restrict protected_reviews before review."
    exit 1
}
if ((Test-Path -LiteralPath $viModel -PathType Container) -and (Test-Path -LiteralPath $enModel -PathType Container)) {
    # These paths are local model weights; this does not enable network access.
    $env:CV_PRIVACY_VI_NER_MODEL = $viModel
    $env:CV_PRIVACY_EN_NER_MODEL = $enModel
}

$files = Get-ChildItem -LiteralPath $inputDir -File | Where-Object {
    $_.Extension.ToLowerInvariant() -in ".pdf", ".docx", ".png", ".txt"
}
if ($files.Count -eq 0) {
    Write-Error "NO_SUPPORTED_INPUT: private_inputs has no PDF, DOCX, PNG, or TXT file."
    exit 1
}

& $cli process --input $inputDir --output $outputDir
foreach ($file in $files) {
    & $cli review --input $file.FullName --output $reviewDir
}

Write-Output "done=1"
