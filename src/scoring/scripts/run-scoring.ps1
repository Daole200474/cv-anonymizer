[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$CvDir,
    [Parameter(Mandatory = $true)][string]$Jd,
    [string]$WeightsJson = "",
    [string]$OutputDir = "",
    [switch]$NormalizeOnly
)

$srcRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$repoRoot = Split-Path -Parent $srcRoot
$python = Join-Path $repoRoot "src\anonymize\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }
Push-Location $repoRoot
$arguments = @("-m", "src.scoring.cli", "--cv-dir", $CvDir, "--jd", $Jd)
if ($WeightsJson) {
    # Keep the JSON as one native-process argument on Windows. Passing the
    # option and value as two array items can strip embedded quotes before
    # Python receives the argument.
    $arguments += "--weights-json=$WeightsJson"
}
if ($OutputDir) { $arguments += @("--output-dir", $OutputDir) }
if ($NormalizeOnly) { $arguments += "--normalize-only" }
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw "Scoring failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}
