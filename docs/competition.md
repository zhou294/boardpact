# BoardPact 参赛提交材料（草稿）

## 基本信息

| 项 | 内容 |
|---|---|
| 作品名称 | **BoardPact · 板约** |
| 参赛赛道 | AI Agent 赛道 |
| 作品形态 | Agent Skill + CLI Workflow |
| 参赛话题 | `#嘉立创EDA AI生态热身赛` |
| 一句话介绍 | 从 `.eprj3` 提取板级契约，审计现有嵌入式固件中的 GPIO/总线/地址/启动脚错误，并作为 CI 门禁阻止“固件接错板子”。 |
| 开源仓库 | https://github.com/zhou294/boardpact |
| 演示视频 | 待录制 |
| 是否使用多模型 | 核心规则引擎为确定性实现，不依赖模型；可作为任意 AI 编程助手的 Skill 使用 |
| 可运行测试 | `python tests/cases/run_all.py`（5/5），详见 `docs/acceptance.md` |

## 作品简介（可直接用于提交页）

AI 写固件很快，但它不知道你的板子长什么样。原理图改版、引脚复用、I2C 地址变化、BOOT/SWD 专用脚误用——这些错误编译器不会报，AI 编程助手也不会知道。

BoardPact（板约）通过嘉立创EDA专业版官方 CLI 读取 `.eprj3` 工程，提取 MCU 引脚表、网络、电源轨、I2C/SPI/UART 总线和外设地址，生成机器可读的板级契约；再扫描现有固件源码（ESP-IDF / Arduino / STM32 HAL / CH32），逐条核对 GPIO、总线、地址和 MCU 电气约束，输出带 `file:line` 证据的审计报告，并可作为 CI 门禁与 SARIF 报告。

它不是“又一个引脚映射生成器”，而是**固件-硬件契约的持续校验器**：别人帮你写对一次，BoardPact 帮你每次都别写错。

## 核心亮点（评审点）

1. **真实工程验证**：使用嘉立创EDA官方 AI 设计案例中的 32×8 LED 徽章工程（294 器件、48 脚 CH32V203C8T6）作为演示输入，非玩具工程。
2. **0 侵入接入现有固件**：不要求重写工程、不生成 BSP、不替换构建系统；只读源码，直接给出 `file:line`。
3. **可执行的硬件契约**：`boardpact.contract.json` 是机器可读、带哈希、可 diff 的板级事实源；可生成 `board_pins.h`。
4. **确定性规则引擎**：10+ 条规则，覆盖引脚存在性/悬空/用途冲突、SWD/BOOT/Flash 专用脚、Strapping、仅输入脚、I2C 地址冲突、I2C 上拉、ADC2/WiFi 等。
5. **CI 原生**：`--fail-on error` + SARIF + JSON，可直接卡住 PR；HTML 报告适合评审和归档。
6. **Agent Skill**：给任意 AI 编程助手一份“可执行的硬件记忆”，先读契约再写代码，提交前自动审计。
7. **改版影响分析**：`boardpact diff` 列出引脚/器件变化及受影响的固件引用，专治“板子改版固件忘了同步”。
8. **MCP 服务**：`boardpact mcp` 以 stdio 暴露三个工具，任意支持 MCP 的 AI 客户端都能直接调用，不需要写额外适配层。

## 3 分钟演示脚本

### 0:00–0:20 痛点

> “AI 写固件很快，但编译器不知道你的板子长什么样。LED 从 PA5 挪到 PB0、I2C 地址从 0x70 改成 0x71、把 SWDIO 当 GPIO——这些错误都要等打样回来才炸。”

### 0:20–0:45 工程与问题

- 打开嘉立创EDA，展示 `demo/board/prompt-badge-4layer` 原理图（294 器件、CH32V203C8T6、双 HT16K33、LSM6DS3TR-C）。
- 展示 `demo/badge-firmware/src/board_config.h`：故意写错的引脚宏。

### 0:45–1:30 一条命令生成契约 + 报告

```bash
python -m boardpact probe demo/board/prompt-badge-4layer \
  --firmware demo/badge-firmware \
  --format html -o demo/report.html
```

- 终端显示：MCU CH32V203C8T6、294 器件、74 网络、3 条总线。
- 打开 `demo/report.html`：7 errors / 1 warning，逐条展示：
  - `PA2` 悬空仍被当 LED；
  - `PA13` 是 SWDIO；
  - `PB2` 是 BOOT1；
  - `PB8/PB9` 不是 I2C1；
  - HT16K33 地址 `0x71` ≠ `0x70`。

### 1:30–2:10 修复对照

- 切到 `demo/badge-firmware-fixed`，运行：

```bash
python -m boardpact check --contract demo/badge.contract.json \
  --firmware demo/badge-firmware-fixed
```

- 显示 `✅ 通过，0 错误 0 警告`。

### 2:10–2:40 CI 门禁 + 改版分析

```bash
python -m boardpact check --contract demo/badge.contract.json \
  --firmware demo/badge-firmware --format sarif -o demo.sarif --fail-on error
```

- 显示退出码 1；GitHub Actions 中即卡住 PR。
- 展示 `boardpact diff --old v1.json --new v2.json --firmware ...` 输出受影响的固件行。

### 2:40–3:00 Agent Skill

- 打开 `skills/boardpact/SKILL.md`：AI 编程助手在写代码前读契约、写代码时只用真实引脚、提交前跑审计。
- 结束语：“让 AI 真正读懂工程，让工具真正解决问题。”

## 提交检查清单

- [ ] GitHub 仓库公开，README 含 `#嘉立创EDA AI生态热身赛`
- [ ] 演示视频上传 B 站/腾讯视频，标题含作品名与话题
- [ ] 仓库包含 `demo/board`（或提供下载说明）、`demo/badge-firmware`、`demo/badge-firmware-fixed`
- [ ] README 快速开始命令可复现
- [ ] 测试通过：`python -m unittest discover -s tests -v`
- [ ] License / NOTICE 完整
