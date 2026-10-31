[CmdletBinding()]
param()

$extractRoot = Split-Path -Parent $PSScriptRoot
$dashboard = Join-Path $extractRoot "ui\candidate-dashboard.html"

if (-not (Test-Path -LiteralPath $dashboard)) {
    throw "Không tìm thấy dashboard: $dashboard"
}

Start-Process -FilePath $dashboard
Write-Output "open=$dashboard"
