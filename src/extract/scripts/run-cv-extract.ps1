param(
    [ValidateSet("layout-gemini", "pymupdf", "baseline", "docling", "mineru", "auto")]
    [string]$Reader = "layout-gemini",
    [switch]$Llm
)

$ErrorActionPreference = "Stop"

# Integrated terminals can inherit an old process environment. Fall back to
# the persistent Windows User variables so the default layout-gemini reader can run.
if ([string]::IsNullOrWhiteSpace($env:LLM_API_KEY)) {
    $env:LLM_API_KEY = [Environment]::GetEnvironmentVariable("LLM_API_KEY", "User")
}
if ([string]::IsNullOrWhiteSpace($env:LLM_MODEL)) {
    $env:LLM_MODEL = [Environment]::GetEnvironmentVariable("LLM_MODEL", "User")
}

$extractRoot = Split-Path -Parent $PSScriptRoot
$repositoryRoot = Split-Path -Parent (Split-Path -Parent $extractRoot)
$python = Join-Path $extractRoot ".venv\Scripts\python.exe"
$runner = Join-Path $PSScriptRoot "run_extract.py"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Write-Error "SETUP_REQUIRED: create src\extract\.venv and install extraction dependencies first."
    exit 1
}
if (-not (Test-Path -LiteralPath $runner -PathType Leaf)) {
    Write-Error "RUNNER_NOT_FOUND: src\extract\scripts\run_extract.py is missing."
    exit 1
}

$arguments = @("--reader", $Reader)
if ($Llm) { $arguments += "--llm" }
& $python $runner @arguments
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$outputDir = Join-Path $repositoryRoot "data\private\cv\extracted"
Write-Output "done=1"
Write-Output "reader=$Reader"
Write-Output "output=$outputDir"
