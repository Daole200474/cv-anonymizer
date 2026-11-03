[CmdletBinding()]
param()
$extractRoot = Split-Path -Parent $PSScriptRoot
$page = Join-Path $extractRoot "ui\ranking-dashboard.html"
if (-not (Test-Path -LiteralPath $page)) { throw "Không tìm thấy ranking dashboard: $page" }
Start-Process -FilePath $page
Write-Output "open=$page"
