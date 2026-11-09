# Script khoi dong AWS Viewer tren may Local (Windows PowerShell)

$env:VIEWER_DATA_DIR = "$PSScriptRoot\data\test-viewer"
$env:VIEWER_USERNAME = 'dao'
$env:VIEWER_PASSWORD = '123456'
$env:VIEWER_PASSWORD_HASH = '$2b$12$ALEH9kI/MAMS3UJKcvzoYOEISJytA2i8lQw0dIFoelhjz.wAMgphu'
$env:VIEWER_SESSION_SECRET = 'local-demo-session-secret-123456789'
$env:VIEWER_COOKIE_SECURE = 'false'

Write-Host "=================================================="
Write-Host " Khoi dong AWS Viewer Local tai cong 8002"
Write-Host "=================================================="
Write-Host "Dia chi:   http://127.0.0.1:8002/"
Write-Host "Tai khoan: dao"
Write-Host "Mat khau:  123456"
Write-Host "Thong tin demo: Da nap 2 Job mau co 1 CV trung nhau"
Write-Host "=================================================="

& "$PSScriptRoot\src\anonymize\.venv\Scripts\python.exe" -m uvicorn src.anonymize.ui.viewer.app:app --host 127.0.0.1 --port 8002 --reload
