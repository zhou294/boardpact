# BoardPact end-to-end demo (Windows PowerShell)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

python -m boardpact probe demo/board/prompt-badge-4layer `
  --firmware demo/badge-firmware `
  --contract-out demo/badge.contract.json `
  --format html -o demo/report.html
if ($LASTEXITCODE -ne 0) { Write-Host "(expected: demo firmware contains planted bugs)" }

Write-Host ""
Write-Host "Broken firmware report: demo/report.html"

python -m boardpact check `
  --contract demo/badge.contract.json `
  --firmware demo/badge-firmware-fixed `
  --format text
