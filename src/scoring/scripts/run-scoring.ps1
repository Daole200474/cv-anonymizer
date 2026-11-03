[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$CvDir,
    [Parameter(Mandatory = $true)][string]$Jd,
    [string]$WeightsJson = "",
    [string]$OutputDir = ""
)

$srcRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$repoRoot = Split-Path -Parent $srcRoot
$python = Join-Path $repoRoot "src\anonymize\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }
Push-Location $repoRoot
$arguments = @("-m", "src.scoring.cli", "--cv-dir", $CvDir, "--jd", $Jd)
if ($WeightsJson) { $arguments += @("--weights-json", $WeightsJson) }
if ($OutputDir) { $arguments += @("--output-dir", $OutputDir) }
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw "Scoring failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}
