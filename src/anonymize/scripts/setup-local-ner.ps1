# One-time provisioning. This downloads model weights only; it never reads any CV.
$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-Error "SETUP_REQUIRED: create .venv first."
    exit 1
}
& $python -m pip install -e "${projectRoot}[ner]"
& $python (Join-Path $PSScriptRoot "bootstrap_local_ner.py")
Write-Output "Set these variables in the terminal before processing CVs:"
Write-Output "`$env:CV_PRIVACY_VI_NER_MODEL = `"$projectRoot\models\ner\vi`""
Write-Output "`$env:CV_PRIVACY_EN_NER_MODEL = `"$projectRoot\models\ner\en`""
