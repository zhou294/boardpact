# BoardPact terminal demo (real commands, no mock output)
$Host.UI.RawUI.WindowTitle = "BoardPact Demo"
$ErrorActionPreference = "Continue"
chcp 65001 > $null
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

function Show-Step($text) {
    Write-Host ""
    Write-Host ("=" * 76) -ForegroundColor DarkCyan
    Write-Host "  $text" -ForegroundColor Cyan
    Write-Host ("=" * 76) -ForegroundColor DarkCyan
    Write-Host ""
}

Clear-Host
Write-Host "BoardPact / 板约" -ForegroundColor Green
Write-Host "演示将在 3 秒后开始..." -ForegroundColor DarkGray
Start-Sleep -Seconds 3
Write-Host "固件-硬件契约审计 · 真实运行演示" -ForegroundColor Gray
Write-Host ""
Start-Sleep -Seconds 2

Set-Location "C:\Users\34172\.zcode\workspace\draft-91f962b6-96f1-4e04-905b-31d664e9cff0\boardpact"

Show-Step "1. 环境检查：嘉立创EDA专业版 CLI"
Write-Host "PS> python -m boardpact doctor" -ForegroundColor Yellow
python -m boardpact doctor
Start-Sleep -Seconds 2

Show-Step "2. 从真实 .eprj3 工程提取板级契约（官方 CLI headless）"
Write-Host "PS> python -m boardpact contract demo/board/prompt-badge-4layer -o demo/live.contract.json" -ForegroundColor Yellow
python -m boardpact contract demo/board/prompt-badge-4layer -o demo/live.contract.json
Start-Sleep -Seconds 2

Show-Step "3. 审计带错固件：真实运行结果"
Write-Host "PS> python -m boardpact check --contract demo/badge.contract.json --firmware demo/badge-firmware --format text" -ForegroundColor Yellow
python -m boardpact check --contract demo/badge.contract.json --firmware demo/badge-firmware --format text
Start-Sleep -Seconds 3

Show-Step "4. 修复版回归：0 错误 0 警告"
Write-Host "PS> python -m boardpact check --contract demo/badge.contract.json --firmware demo/badge-firmware-fixed" -ForegroundColor Yellow
python -m boardpact check --contract demo/badge.contract.json --firmware demo/badge-firmware-fixed
Start-Sleep -Seconds 3

Show-Step "5. 改版影响分析：定位受影响的固件行"
Write-Host "PS> python tests/cases/tc04_revision_diff.py" -ForegroundColor Yellow
python tests/cases/tc04_revision_diff.py
Start-Sleep -Seconds 4

Write-Host ""
Write-Host "演示结束：所有命令均为真实执行，报告见 demo/report.html" -ForegroundColor Green
Start-Sleep -Seconds 5
