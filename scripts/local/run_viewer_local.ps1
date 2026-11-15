# Script khoi dong AWS Viewer tren may Local (Windows PowerShell)

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$env:VIEWER_DATA_DIR = Join-Path $repoRoot "data\test-viewer"
$env:VIEWER_COOKIE_SECURE = 'false'

$requiredVariables = @("VIEWER_USERNAME", "VIEWER_PASSWORD_HASH", "VIEWER_SESSION_SECRET")
$missingVariables = @($requiredVariables | Where-Object { [string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($_)) })
if ($missingVariables.Count -gt 0) {
    Write-Error "Set these local-only environment variables before starting the viewer: $($missingVariables -join ', ')"
    exit 1
}

Write-Host "=================================================="
Write-Host " Khoi dong AWS Viewer Local tai cong 8002"
Write-Host "=================================================="
Write-Host "Dia chi:   http://127.0.0.1:8002/"
Write-Host "Thong tin dang nhap: lay tu bien moi truong local"
Write-Host "=================================================="

Push-Location $repoRoot
try {
    & (Join-Path $repoRoot "src\anonymize\.venv\Scripts\python.exe") -m uvicorn src.anonymize.ui.viewer.app:app --host 127.0.0.1 --port 8002 --reload
} finally {
    Pop-Location
}
