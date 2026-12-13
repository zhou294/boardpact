# Demo 说明

本目录包含 BoardPact 的可复现演示数据。

## 目录

| 路径 | 说明 |
|---|---|
| `board/prompt-badge-4layer/` | 嘉立创EDA官方 AI 设计案例的 32×8 LED 徽章 `.eprj3` 工程（CH32V203C8T6，294 个器件） |
| `badge-firmware/` | 故意包含 5 类“固件漂移”错误的 CH32 固件 |
| `badge-firmware-fixed/` | 修复后的对照固件 |
| `badge.contract.json` | 由官方 CLI 从上述 `.eprj3` 工程真实提取的板级契约 |
| `run_demo.sh` / `run_demo.ps1` | 一键运行脚本 |
| `record_demo.ps1` | 录屏演示用脚本（真实执行所有命令） |
| `boardpact-demo.mp4` | 约 72 秒的真实运行录屏（终端 + 报告预览） |

## 运行

```bash
# 需要嘉立创EDA专业版桌面客户端（CLI）
python -m boardpact probe board/prompt-badge-4layer \
  --firmware badge-firmware \
  --contract-out badge.contract.json \
  --format html -o report.html --fail-on none

# 修复版回归（无需 EDA）
python -m boardpact check --contract badge.contract.json \
  --firmware badge-firmware-fixed
```

预期：

- `badge-firmware`：7 errors + 1 warning；
- `badge-firmware-fixed`：0 errors + 0 warnings。

## 预埋错误

| 位置 | 错误 | 对应规则 |
|---|---|---|
| `src/board_config.h:33` | `STATUS_LED_PIN` 定义在 PA2，原理图悬空 | `PIN_UNCONNECTED` |
| `src/board_config.h:37` | `DEBUG_LED_PIN` 使用 PA13（SWDIO） | `PIN_RESERVED` |
| `src/board_config.h:41` | `BOOT_LED_PIN` 使用 PB2（BOOT1） | `PIN_ROLE_MISMATCH` / `PIN_STRAPPING` |
| `src/board_config.h:45` | `AUX_I2C` 使用 PB8/PB9，原理图 I2C1 为 PB6/PB7 | `BUS_PIN_MISMATCH` / `PIN_UNCONNECTED` |
| `src/board_config.h:51` | `HT16K33_ADDR` 写成 `0x71`，器件默认 `0x70` | `I2C_ADDR_MISMATCH` |
