# BoardPact · 板约

> **让 AI 写的固件，永远对得上原理图。**
>
> 从嘉立创EDA `.eprj3` 工程提取「板级契约」，审计现有嵌入式固件中的 GPIO / 总线 / 地址 / 启动脚错误，并作为 CI 门禁阻止“固件接错板子”。
>
> 参赛话题：`#嘉立创EDA AI生态热身赛` ｜ AI Agent 赛道（Agent Skill + CLI Workflow）
>
> 本项目于赛事期间立项，Git 提交与开发记录见 [docs/development-log.md](docs/development-log.md)。

---

## 1. 问题：AI 写固件很快，但它不知道你的板子长什么样

嵌入式开发中最贵的一类错误，不是编译错误，而是**固件和硬件悄然脱节**：

- 原理图改版把 LED 从 `PA5` 挪到 `PB0`，固件里还是 `PA5`；
- 复制了另一块板的 I2C 初始化，SDA/SCL 接在悬空脚上；
- 传感器地址从 `0x70` 改成 `0x71`，驱动里没改；
- 把 `PA13`（SWDIO）当普通 GPIO 用，烧录一次就失联；
- 输出脚落在 BOOT/Strapping 引脚上，上电偶尔不启动，实验室复现不了。

这些问题编译器不会报，AI 编程助手更不会知道——**除非你把板子的真实连接关系交给它**。BoardPact 做的就是这件事。

## 2. 是什么

BoardPact（板约）是一个**硬件-固件契约审计工具**，由三部分组成：

1. **板级契约提取器**：调用嘉立创EDA专业版官方 CLI（headless），从 `.eprj3` 工程导出 JLCEDA 网表，生成机器可读的 `boardpact.contract.json`。
2. **固件扫描器**：扫描现有固件源码（ESP-IDF / Arduino / STM32 HAL / CH32 HAL），提取所有 GPIO、I2C 地址、I2C/SPI/UART 总线引用，带 `file:line` 证据。
3. **确定性规则引擎**：把固件事实与板级契约逐条比对，输出可解释、可修复、可作为 CI 门禁的审计报告。

它**不生成固件、不重画原理图、不替代 DRC**。它只做一件事：**在烧录之前证明固件没有背叛硬件。**

## 3. 为什么不是又一个“引脚映射工具”

| | 常见的引脚映射/BSP 生成工具 | BoardPact |
|---|---|---|
| 输入 | `.eprj3` | `.eprj3` + **你已有的固件仓库** |
| 主要动作 | 生成 `MX_GPIO_Init()` / `board_pins.h` | **审计现有代码**，也可生成头文件 |
| 适用阶段 | 新项目起步 | **已有项目 / 每次提交 / 每次改版** |
| 输出 | 代码模板 | `file:line` 问题清单 + 修复建议 + SARIF/CI 退出码 |
| 价值 | 省一次手抄 | **持续防止固件与硬件漂移** |
| 侵入性 | 需要按它的方式组织工程 | **0 侵入**，不要求改固件架构 |

一句话：别人帮你“写对一次”，BoardPact 帮你“每次都别写错”。

> **为什么不让大模型直接读网表？** 引脚号、I2C 地址、Strapping 约束必须是零幻觉的。BoardPact 把「确定性事实层」（CLI 网表 → 契约 → 规则）和「AI 推理层」（Agent Skill 负责编排、解释、修复）分开：模型负责理解意图，规则负责守住真相。这也是它能安全接入现有工程的原因。

## 4. 核心能力

### 4.1 从 `.eprj3` 提取板级契约

```bash
boardpact contract demo/board/prompt-badge-4layer -o .boardpact/contract.json
```

- 官方 CLI 无头打开工程（`lceda-pro open --headless true`）
- 通过 `SCH_Netlist.getNetlist('JLCEDA')` 导出网表
- 识别 MCU、引脚表、网络、电源轨、I2C/SPI/UART 总线和外设
- 生成带稳定哈希的契约，便于版本管理

没有 EDA 客户端的 CI 机器可从已保存的 JLCEDA 网表 JSON 构建契约：

```bash
boardpact contract --netlist badge.netlist.json -o .boardpact/contract.json
```

旧的 `.epro2` / `.epru` 打包工程可先用实验性转换器展开为 `.eprj3`：

```bash
boardpact import-epro2 ProPrj_stm32学习板.epro2 -o stm32_board.eprj3
boardpact contract stm32_board.eprj3 -o stm32_board.contract.json
```

### 4.2 审计现有固件

```bash
boardpact check --contract .boardpact/contract.json --firmware ./firmware
```

当前内置规则：

| 规则 | 级别 | 说明 |
|---|---|---|
| `PIN_NOT_ON_MCU` | error | 固件用了 MCU 上不存在的引脚 |
| `PIN_UNCONNECTED` | error/warning | 固件操作了原理图上悬空的引脚 |
| `PIN_ROLE_MISMATCH` | error | 引脚用途与网络推断角色不一致（LED vs 按键 vs SDA…） |
| `PIN_RESERVED` | error | 使用了 SWDIO/SWCLK/NRST/BOOT0 等专用脚 |
| `PIN_STRAPPING` | warning | 把 BOOT/Strapping 脚当输出用 |
| `PIN_FLASH` | error | 使用了 Flash/PSRAM 专用脚 |
| `PIN_INPUT_ONLY` | error | 把仅输入引脚当输出 |
| `PIN_ROLE_CONFLICT` | error | 同一引脚在固件里被赋予多种用途 |
| `BUS_PIN_MISMATCH` | error | I2C/SPI/UART 引脚与原理图不一致 |
| `I2C_ADDR_MISMATCH` | error | I2C 从机地址与原理图器件不符 |
| `I2C_ADDRESS_CONFLICT` | error | 同一总线上两个器件地址冲突 |
| `I2C_PULLUP_MISSING` | warning | I2C 总线疑似缺少上拉 |
| `ADC2_WIFI_CONFLICT` | warning | Wi-Fi 开启时使用 ADC2 引脚（ESP32） |
| `MCU_POWER_UNCONNECTED` | warning | MCU 电源/地引脚悬空 |

### 4.3 CI 门禁

```bash
boardpact check --contract .boardpact/contract.json --firmware ./firmware \
  --format sarif -o boardpact.sarif --fail-on error
```

- `--fail-on error`：有错误级问题返回 1，可直接卡住 PR
- `--format sarif`：GitHub Code Scanning / 通用 SARIF 查看器
- `--format json`：给下游 Agent / 看板消费
- `--format html`：生成可分享的单文件审计报告

### 4.4 改版影响分析

```bash
boardpact diff --old v1.contract.json --new v2.contract.json --firmware ./firmware
```

输出引脚网络变化、器件变化、网络增删，并列出**哪些固件文件引用了被改动的引脚**，解决“板子改版后固件忘了同步”的经典问题。

### 4.5 生成 `board_pins.h`

```bash
boardpact gen-header --contract .boardpact/contract.json -o firmware/src/board_pins.h
```

从契约生成带 `PORT`/`PIN` 宏的头文件；新固件可以直接使用，不再手抄。

### 4.6 Agent Skill

`skills/boardpact/SKILL.md` 可直接放进 Claude Code / Codex / ZCode 等客户端的 skills 目录。加载后，AI 编程助手会：

1. 在写固件前先读取板级契约；
2. 只使用契约里真实存在的引脚和总线；
3. 在提交前运行 `boardpact check`，根据报告修复到 0 error。

这相当于给 AI 编程助手装了一份**可执行的硬件记忆**。

### 4.7 模型接入与多模型验证（可选）

BoardPact 的审计核心是确定性的，不依赖模型；`boardpact explain` 可把 JSON 审计报告交给任意 OpenAI 兼容模型，生成「修复优先级 + 修改位置 + 复测命令」：

```bash
set BOARDPACT_LLM_BASE_URL=https://api.deepseek.com/v1
set BOARDPACT_LLM_API_KEY=<your-key>
set BOARDPACT_LLM_MODEL=deepseek-chat
python -m boardpact explain --report demo/report.json -o demo/repair-plan.md
```

模型只负责解释，**不参与通过/失败判定**。详细测试样例、厂商验证记录模板见 [docs/model-validation.md](docs/model-validation.md)。

### 4.8 MCP 服务

```bash
boardpact mcp
```

以 stdio 方式启动 MCP 服务，暴露 `boardpact_contract` / `boardpact_check` / `boardpact_inspect` 三个工具，任意支持 MCP 的 AI 客户端都可以直接调用：

```json
{
  "mcpServers": {
    "boardpact": { "command": "boardpact", "args": ["mcp"] }
  }
}
```

## 5. 演示：294 器件真实工程 + 5 类预埋错误

`demo/board/prompt-badge-4layer` 是嘉立创EDA官方 AI 设计案例中的 32×8 LED 徽章工程（CH32V203C8T6，294 个器件，单页原理图）。`demo/badge-firmware` 在此基础上故意模拟了几处真实的“固件漂移”：

- `STATUS_LED` 定义在 `PA2`，但原理图上 `PA2` 悬空；
- `DEBUG_LED` 使用 `PA13`（SWDIO）；
- `BOOT_LED` 使用 `PB2`（BOOT1 Strapping）；
- 辅助 I2C 使用 `PB8/PB9`（悬空），而不是 `PB6/PB7`；
- HT16K33 地址写成 `0x71`，原理图器件默认 `0x70`。

运行：

```bash
python -m boardpact probe demo/board/prompt-badge-4layer \
  --firmware demo/badge-firmware \
  --format html -o demo/report.html
```

预期结果：**7 错误 + 1 警告**，每条都带 `file:line` 和修复建议。

> `probe` 默认 `--fail-on error`，发现错误时进程返回 1（CI 语义）。演示中这是预期行为；只想生成报告可加 `--fail-on none`。

对照 `demo/badge-firmware-fixed`（已修正版本）：

```bash
python -m boardpact check --contract demo/badge.contract.json \
  --firmware demo/badge-firmware-fixed
```

预期：**0 错误 / 0 警告，审计通过**。

## 6. 快速开始

### 环境要求

| 组件 | 要求 |
|---|---|
| Python | 3.10+（仅标准库，无第三方依赖） |
| 嘉立创EDA专业版 | 桌面客户端 **V4.1.118+**（CLI 与 Source API；最低 4.1.70） |
| 操作系统 | Windows / macOS / Linux（Windows 已实测） |

> BoardPact 的 `.eprj3` 提取需要桌面客户端；纯 `check` 只需要契约 JSON，可在无 EDA 的 CI 机器上运行。

### 安装

```bash
git clone <your-repo-url> boardpact
cd boardpact
python -m pip install -e .
boardpact doctor
```

也可以不安装，直接在仓库根目录运行：

```bash
python -m boardpact doctor
```

### 一条命令跑通演示

```bash
python -m boardpact probe demo/board/prompt-badge-4layer \
  --firmware demo/badge-firmware \
  --format html -o demo/report.html
```

打开 `demo/report.html` 即可看到可视化报告。

![BoardPact 审计报告预览](docs/report-preview.png)

演示视频脚本与分镜见 [docs/demo-video.md](docs/demo-video.md)；已生成带中文旁白的真实运行录屏 [demo/boardpact-demo.mp4](demo/boardpact-demo.mp4)。

### 在 CI 中接入

```yaml
# .github/workflows/boardpact.yml
name: BoardPact
on: [push, pull_request]
jobs:
  boardpact:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: python -m pip install -e .
      - run: |
          boardpact check \
            --contract .boardpact/contract.json \
            --firmware firmware \
            --format sarif -o boardpact.sarif \
            --fail-on error
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with: { sarif_file: boardpact.sarif }
```

> 契约 JSON 建议提交到仓库（它是板级的“事实源”）；或在 CI 中用带桌面客户端的 runner 先运行 `boardpact contract` 生成。

## 7. 架构

```
┌──────────────────────┐      官方 CLI (headless)      ┌─────────────────────────┐
│ 嘉立创EDA .eprj3 工程 │ ────────────────────────────▶ │  JLCEDA netlist (JSON)   │
└──────────────────────┘                               └────────────┬────────────┘
                                                                    │ build_contract()
                                                                    ▼
┌──────────────────────┐       scan_firmware()         ┌─────────────────────────┐
│ 固件源码仓库          │ ────────────────────────────▶ │   board.contract.json   │
│ C / C++ / .ino       │                               │  MCU / 引脚 / 网络 / 总线 │
└──────────┬───────────┘                               └────────────┬────────────┘
           │                                                        │
           └──────────────────────┬─────────────────────────────────┘
                                  ▼
                         ┌────────────────────┐
                         │  rules.py 规则引擎  │  PIN/BUS/ADDR/STRAP...
                         └─────────┬──────────┘
                                   ▼
              ┌──────────────┬──────────────┬──────────────┐
              │ text / md    │  HTML 报告    │ SARIF / JSON │  ← CI 门禁
              └──────────────┴──────────────┴──────────────┘
```

## 8. 目录结构

```
boardpact/
├── boardpact/
│   ├── cli.py          # 子命令：contract / check / probe / gen-header / diff
│   ├── easyeda.py      # lceda-pro CLI 适配器（open / invoke / netlist）
│   ├── contract.py     # 网表 → 板级契约（MCU/网络/总线/外设推断）
│   ├── firmware.py     # 固件扫描器（宏、GPIO API、I2C 地址、总线）
│   ├── rules.py        # 确定性规则引擎
│   ├── report.py       # text / Markdown / HTML / JSON / SARIF
│   ├── diff.py         # 改版影响分析
│   ├── gen.py          # board_pins.h 生成
│   └── data/mcus.json  # MCU 规则库（可扩展）
├── skills/boardpact/SKILL.md   # Agent Skill
├── demo/               # 真实工程 + 预埋错误固件 + 修复对照
├── tests/              # unittest（12 项，离线可跑）
└── pyproject.toml
```

## 9. 目标验收表

> 对应赛事要求：真实接入嘉立创EDA工程、实际可用、可复现、至少 3 个可运行测试案例。完整说明见 [docs/acceptance.md](docs/acceptance.md)。

| 编号 | 验收目标 | 命令 | 预期结果 | 状态 |
|---|---|---|---|---|
| TC-01 | 真实 `.eprj3` 接入：官方 CLI 无头打开工程并导出网表 | `python -m boardpact contract demo/board/prompt-badge-4layer -o .boardpact/contract.json` | MCU `CH32V203C8T6`、294 器件、74 网络、3 总线 | ✅ 实测通过 |
| TC-02 | 带错固件审计 | `python -m boardpact check --contract demo/badge.contract.json --firmware demo/badge-firmware` | 7 errors / 1 warning，退出码 1 | ✅ 实测通过 |
| TC-03 | 修复版回归 | `python -m boardpact check --contract demo/badge.contract.json --firmware demo/badge-firmware-fixed` | 0 errors / 0 warnings，退出码 0 | ✅ 实测通过 |
| TC-04 | 改版影响分析 | `python tests/cases/tc04_revision_diff.py` | 找到 `PA0: KEY -> KEY2` 及受影响固件行 | ✅ 实测通过 |
| TC-05 | MCP 协议 | `python tests/cases/tc05_mcp_protocol.py` | 发现 3 个 MCP 工具 | ✅ 实测通过 |

一键运行全部验收：

```bash
python tests/cases/run_all.py
# 预期：5/5 acceptance cases passed
```

## 10. 测试

```bash
python -m unittest discover -s tests -v
```

测试覆盖：契约提取、MCU 识别、总线/地址推断、固件扫描（CH32/ESP32/STM32 寄存器/`.ioc`）、规则命中、修复后清零、改版 diff、MCP 协议。

## 11. 扩展 MCU 规则

编辑 `boardpact/data/mcus.json`，增加：

```json
{
  "YOUR_MCU": {
    "family": "your_family",
    "match": ["YOUR_MCU_PART"],
    "display": "YOUR_MCU",
    "reserved": {"PA13": "SWDIO 调试脚"},
    "strapping": {"BOOT0": "启动选择脚"},
    "input_only": [],
    "flash": []
  }
}
```

然后在固件工程中运行 `boardpact check`，规则即可生效。没有规则库的 MCU 仍可做引脚存在性、网络角色、总线/地址检查（降级为 generic family）。

## 12. 已知限制

- 静态源码分析，不替代编译器、链接器、DRC 或数据手册复核；
- I2C 地址来自器件型号知识库/默认值，ADDR 引脚改接时需人工确认；
- `.epro2`/`.epru` 打包工程可用 `boardpact import-epro2` 转换为 `.eprj3`（实验性，复杂多板工程建议先在嘉立创EDA中另存为 `.eprj3`）；
- 固件扫描是规则+正则驱动，复杂宏展开/模板元编程可能漏报；报告中的 `info` 级提示请结合代码确认；
- 目前重点覆盖 CH32V203 / STM32F103 / ESP32 / ESP32-S3 / RP2040，其他 MCU 走 generic 规则。

## 13. 致谢

- 嘉立创EDA / EasyEDA 官方 CLI 与 `.eprj3` 文档：`easyeda/easyeda-client-cli`、`easyeda/easyeda-eprj3-format`
- 演示板工程来自官方 AI 设计案例：`easyeda/using-easyeda-cli-to-design-pcb-with-ai`（仅用于演示，版权归原作者）
- 规则设计参考了大量真实嵌入式 bring-up 踩坑场景，欢迎提交 issue / PR 扩充 MCU 规则库。

---

**#嘉立创EDA AI生态热身赛** · AI Agent 赛道 · `boardpact` v0.1.0
