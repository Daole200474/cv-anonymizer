param(
    [Parameter(Mandatory = $true)]
    [string]$DocumentId,
    [switch]$NoOpen
)

$ErrorActionPreference = "Stop"
$extractRoot = Split-Path -Parent $PSScriptRoot
$repositoryRoot = Split-Path -Parent (Split-Path -Parent $extractRoot)
$python = Join-Path $extractRoot ".venv\Scripts\python.exe"
$builder = Join-Path $extractRoot "src\cv_extraction\review\document.py"
$pdf = Join-Path $repositoryRoot "data\private\cv\anonymized\$DocumentId.pdf"
$json = Join-Path $repositoryRoot "data\private\cv\extracted\$DocumentId.json"
$output = Join-Path $repositoryRoot "data\private\cv\reviews\$DocumentId.review.html"

foreach ($path in @($python, $builder, $pdf, $json)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        Write-Error "REVIEW_INPUT_NOT_FOUND: $path"
        exit 1
    }
}

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $output) | Out-Null
& $python $builder --pdf $pdf --json $json --output $output
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "open=$output"
if (-not $NoOpen) {
    Start-Process -FilePath $output
}
