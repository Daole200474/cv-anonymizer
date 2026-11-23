[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$issues = [System.Collections.Generic.List[string]]::new()

$allowedRootFiles = @(
    "AGENTS.md",
    "CONTRIBUTING.md",
    "README.md",
    ".env",
    ".env.example",
    ".gitignore",
    ".gitlab-ci.yml",
    "pyproject.toml"
)
$allowedRootDirectories = @(
    ".agents", ".claude", ".github", ".vscode", "data", "deploy", "docs", "report",
    "scripts", "src", ".git", ".pytest_cache", ".ruff_cache", "__pycache__", "tmp"
)

# Only inspect names at repository root. Never read .env or enumerate data/private.
Get-ChildItem -LiteralPath $repoRoot -Force | ForEach-Object {
    if ($_.PSIsContainer) {
        if ($_.Name -notin $allowedRootDirectories) {
            $issues.Add("Root folder '$($_.Name)' is outside the approved layout. Move it under its owning area; classify its purpose before choosing a destination.")
        }
    } elseif ($_.Name -notin $allowedRootFiles) {
        $suggestion = switch -Regex ($_.Extension.ToLowerInvariant()) {
            '^\.ps1$' { "Move a local launcher to scripts/local/ or a module-specific script to that module's scripts/ folder."; break }
            '^\.(py|pyi)$' { "Move source code under src/<owning-module>/; shared code used by multiple modules belongs in src/common/."; break }
            '^\.(json|ya?ml|toml|csv)$' { "Identify the owning module or data category; keep module-specific fixtures under that module's tests/fixtures/ and use synthetic data only."; break }
            '^\.md$' { "Move technical documentation to docs/ or keep a README beside the module it describes."; break }
            default { "Identify the file's owner and purpose, then place it in that area's documented folder." }
        }
        $issues.Add("Root file '$($_.Name)' is outside the approved layout. $suggestion")
    }
}

$requiredDirectories = @(
    "deploy", "docs", "report",
    "scripts/local", "src/anonymize", "src/anonymize/tests/fixtures", "src/common", "src/extract",
    "src/scoring", "src/ui"
)
foreach ($relativePath in $requiredDirectories) {
    if (-not (Test-Path -LiteralPath (Join-Path $repoRoot $relativePath) -PathType Container)) {
        $issues.Add("Required directory '$relativePath' is missing. Restore it or update the structure rule and module documentation together.")
    }
}

$privateRoot = Join-Path $repoRoot "data/private"
if (Test-Path -LiteralPath $privateRoot -PathType Container) {
    foreach ($relativePath in @("cv", "jd", "inputs", "results", "services")) {
        if (-not (Test-Path -LiteralPath (Join-Path $privateRoot $relativePath) -PathType Container)) {
            $issues.Add("data/private/$relativePath/ is missing from the local runtime layout. Create it only when that data category is needed.")
        }
    }
}

$stageRoot = Join-Path $repoRoot "src/extract/src/cv_extraction/stages"
$expectedStages = @(
    "stage_01_coordinate_extraction",
    "stage_02_gemini_enrichment",
    "stage_03_contract_validation",
    "stage_04_grid_zone_review"
)
foreach ($stage in $expectedStages) {
    if (-not (Test-Path -LiteralPath (Join-Path $stageRoot $stage) -PathType Container)) {
            $issues.Add("Extraction stage '$stage' is missing under src/extract/src/cv_extraction/stages/. Put importable stage packages there and update pipeline/stages.py.")
    }
}

$legacySamples = Join-Path $repoRoot "data/samples"
if (Test-Path -LiteralPath $legacySamples -PathType Container) {
    $issues.Add("data/samples/ is not part of the approved layout. Move each fixture to its owning module's tests/fixtures/ after confirming it is synthetic and safe.")
}

foreach ($legacyDataPath in @(
    "data/private/api",
    "data/private/import_staging",
    "data/private/scored",
    "data/private/evaluation-results",
    "data/private/ui.sqlite3"
)) {
    if (Test-Path -LiteralPath (Join-Path $repoRoot $legacyDataPath)) {
        $issues.Add("Legacy data path '$legacyDataPath' remains. Move API state/imports/results/database into services/, inputs/, or results/ as documented in data/README.md.")
    }
}
foreach ($legacyName in @("01-coordinate-extraction", "02-gemini-enrichment", "03-contract-validation", "04-grid-zone-review")) {
    $legacyPath = Join-Path $repoRoot "src/extract/src/cv_extraction/$legacyName"
    if (Test-Path -LiteralPath $legacyPath -PathType Container) {
        $legacyFiles = @(Get-ChildItem -LiteralPath $legacyPath -Force -Recurse -File)
        $legacySourceFiles = @($legacyFiles | Where-Object { $_.Extension -ne ".pyc" })
        if ($legacyFiles.Count -eq 0) {
            $issues.Add("Empty legacy stage folder '$legacyName' remains directly under cv_extraction/. Remove the empty folder after confirming it has no hidden files.")
        } elseif ($legacySourceFiles.Count -eq 0) {
            $issues.Add("Legacy stage folder '$legacyName' contains only Python bytecode cache. Confirm source was moved, then remove this generated cache folder.")
        } else {
            $issues.Add("Legacy stage folder '$legacyName' remains directly under cv_extraction/. Move its source into stages/stage_NN_<name>/ and update all imports.")
        }
    }
}

$legacyRotator = Join-Path $repoRoot "src/extract/src/key_rotator.py"
$sharedRotator = Join-Path $repoRoot "src/common/key_rotator.py"
if (Test-Path -LiteralPath $legacyRotator -PathType Leaf) {
    $issues.Add("Shared key_rotator.py is still under src/extract/. Move it to src/common/ and update every import plus runtime packaging.")
}
if (-not (Test-Path -LiteralPath $sharedRotator -PathType Leaf)) {
    $issues.Add("src/common/key_rotator.py is missing. Keep cross-module helpers in src/common/ and update imports.")
}

foreach ($legacyLauncher in @("run_viewer_local.ps1", "run-evaluation-lab.ps1")) {
    if (Test-Path -LiteralPath (Join-Path $repoRoot $legacyLauncher) -PathType Leaf) {
        $issues.Add("Local launcher '$legacyLauncher' remains in repository root. Move it to scripts/local/ and resolve repository root from the script location.")
    }
}

# Check tracked paths only; never read or enumerate data/private contents.
$trackedPrivate = & git -C $repoRoot ls-files -- data/private
if (@($trackedPrivate | Where-Object { Test-Path -LiteralPath (Join-Path $repoRoot $_) }).Count -gt 0) {
    $issues.Add("Git tracks one or more paths under data/private/. Remove them from version control without printing or opening their contents.")
}

$managerReview = Join-Path $repoRoot "src/scoring/manager_review"
if (Test-Path -LiteralPath $managerReview -PathType Container) {
    $managerFiles = @(Get-ChildItem -LiteralPath $managerReview -Force -Recurse -File)
    if ($managerFiles.Count -gt 0 -and @($managerFiles | Where-Object { $_.Extension -ne ".pyc" }).Count -eq 0) {
        $issues.Add("src/scoring/manager_review/ contains only Python bytecode cache. Confirm the feature source is gone, then remove this generated cache folder.")
    }
}

if ($issues.Count -eq 0) {
    Write-Output "Structure check passed: no known placement violations found."
    exit 0
}

Write-Output "Structure check found $($issues.Count) item(s) to review:"
foreach ($issue in $issues) {
    Write-Output "- $issue"
}
exit 1
