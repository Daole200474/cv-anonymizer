# Khởi động Phòng Đánh giá LLM (LLM Evaluation Lab) trên localhost
[CmdletBinding()]
param(
    [int]$Port = 8001,
    [switch]$NoBrowser
)

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$pythonExe = Join-Path $repoRoot "src\anonymize\.venv\Scripts\python.exe"

if (-not (Test-Path $pythonExe)) {
    Write-Error "Không tìm thấy môi trường Python ảo tại $pythonExe. Vui lòng cài đặt trước."
    exit 1
}

$url = "http://127.0.0.1:$Port/evaluation-lab"
Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host " PHONG DANH GIA & SO KHOP CV - JD BANG MO HINH LLM (LOCAL LAB)" -ForegroundColor Green
Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "URL truy cap: $url" -ForegroundColor Yellow
Write-Host "Ho tro: Google Gemini, OpenAI (GPT), Anthropic Claude" -ForegroundColor Gray
Write-Host "Co the nhap API Key truc tiep tren giao dien hoac thiet lap bien moi truong." -ForegroundColor Gray
Write-Host "Bam Ctrl + C de dung may chu khi hoan tat." -ForegroundColor Gray
Write-Host "-----------------------------------------------------------------" -ForegroundColor Cyan

if (-not $NoBrowser) {
    Start-Process $url
}

Push-Location $repoRoot
try {
    & $pythonExe -m uvicorn src.ui.app:app --reload --host 127.0.0.1 --port $Port
} finally {
    Pop-Location
}
