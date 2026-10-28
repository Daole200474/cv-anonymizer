param(
    [ValidateSet("pymupdf", "baseline", "docling", "mineru", "auto")]
    [string]$Reader = "pymupdf"
)

$ErrorActionPreference = "Stop"

$extractRoot = $PSScriptRoot
$repositoryRoot = Split-Path -Parent (Split-Path -Parent $extractRoot)
$python = Join-Path $extractRoot ".venv\Scripts\python.exe"
$runner = Join-Path $extractRoot "run_extract.py"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-Error "SETUP_REQUIRED: create src\extract\.venv and install extraction dependencies first."
    exit 1
}
if (-not (Test-Path -LiteralPath $runner -PathType Leaf)) {
    Write-Error "RUNNER_NOT_FOUND: src\extract\run_extract.py is missing."
    exit 1
}

& $python $runner --reader $Reader
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$outputDir = Join-Path $repositoryRoot "data\private\extracted"
Write-Output "done=1"
Write-Output "reader=$Reader"
Write-Output "output=$outputDir"
