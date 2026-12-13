# BoardPact 目标验收表

> 对应赛事要求：真实接入嘉立创EDA工程、实际可用、可复现、至少 3 个可运行测试案例。

## 验收环境

- 嘉立创EDA专业版桌面客户端 `V4.1.128`（CLI built-in）
- Python 3.12（项目仅使用标准库）
- Windows 11

## 验收项

| 编号 | 验收目标 | 运行命令 | 预期结果 | 实测 |
|---|---|---|---|---|
| TC-01 | 真实接入 `.eprj3`：调用官方 CLI 无头打开真实工程并导出网表，生成板级契约 | `python -m boardpact contract demo/board/prompt-badge-4layer -o .boardpact/contract.json` | MCU=`CH32V203C8T6`，294 器件，74 网络，3 条总线（I2C1/I2C2/SPI） | ✅ 通过（真实工程） |
| TC-02 | 真实固件审计：对带 5 类预埋错误的固件输出可解释错误 | `python -m boardpact check --contract demo/badge.contract.json --firmware demo/badge-firmware` | 7 errors / 1 warning；包含 `PIN_UNCONNECTED`、`PIN_RESERVED`、`PIN_ROLE_MISMATCH`、`BUS_PIN_MISMATCH`、`I2C_ADDR_MISMATCH`、`PIN_STRAPPING`；退出码 1 | ✅ 通过 |
| TC-03 | 修复后回归：同一契约下修复版固件零问题 | `python -m boardpact check --contract demo/badge.contract.json --firmware demo/badge-firmware-fixed` | 0 errors / 0 warnings；退出码 0 | ✅ 通过 |
| TC-04 | 改版影响分析：两条契约 diff 找到移动的引脚及受影响固件行 | `python tests/cases/tc04_revision_diff.py` | 输出 `PA0: KEY -> KEY2`，并定位 `board_config.h:1` | ✅ 通过 |
| TC-05 | MCP 协议：AI 客户端可发现并调用三个工具 | `python tests/cases/tc05_mcp_protocol.py` | `initialize` 成功；tools 包含 `boardpact_contract` / `boardpact_check` / `boardpact_inspect` | ✅ 通过 |

## 一键跑全部验收

```bash
python tests/cases/run_all.py
```

预期最后一行：

```text
5/5 acceptance cases passed
```

## 真实工程范围

- `demo/board/prompt-badge-4layer`：嘉立创EDA官方 AI 设计案例的 32×8 LED 徽章工程，294 个器件，真实 `.eprj3` 文件夹工程，不是预设 JSON。
- 契约提取通过官方 CLI 的 `SCH_Netlist.getNetlist('JLCEDA')` 完成；`demo/badge.contract.json` 是真实运行产物，可用于无 EDA 环境的 `check` 回归。
- 另附 `real-board-audit`（本机工作目录）记录用户自己的 `ProPrj_stm32学习板` 的 `.epro2` 转换与真实固件审计结果，不放入公开仓库，避免泄露个人工程。

## 测试分层

| 层级 | 命令 | 说明 |
|---|---|---|
| 单元测试 | `python -m unittest discover -s tests -v` | 11 项：契约推断、固件扫描、规则、diff、MCP |
| 验收案例 | `python tests/cases/run_all.py` | 5 项端到端案例，其中 TC-01 需要 EDA 客户端 |
| CI | GitHub Actions | Windows runner 跑单元测试 + 离线契约回归 |
