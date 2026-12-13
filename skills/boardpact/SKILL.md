---
name: boardpact
description: >-
  BoardPact（板约）硬件-固件契约审计。用于在编写或修改嵌入式固件之前，从嘉立创EDA专业版
  .eprj3 工程提取真实的 MCU 引脚/网络/总线/器件地址，生成 board_pins.h，并审计 C/C++/Arduino/
  ESP-IDF/STM32 HAL/CH32 固件中的 GPIO、I2C/SPI/UART、I2C 地址、BOOT/Strapping/SWD/Flash
  引脚使用是否与原理图一致。触发词：板级契约、固件引脚、GPIO 映射、原理图对不上、I2C 地址、
  board bring-up、.eprj3、lceda、easyeda、firmware audit、pin map。
---

# BoardPact（板约）— 固件必须对得上原理图

## 何时使用

在以下任一情况使用本 Skill：

- 用户要让 AI 编写、修改、审查某个嘉立创EDA `.eprj3` 工程对应的嵌入式固件；
- 用户报告“板子不亮 / I2C 不通 / 烧录后失联 / 改版后固件不对”；
- 用户需要 MCU 引脚映射、`board_pins.h`、外设初始化配置；
- 用户要求检查固件中的 GPIO / I2C 地址 / 总线引脚是否与原理图一致；
- 仓库中存在 `.eprj3` 文件夹或 `boardpact.contract.json`。

## 核心原则

1. **原理图是唯一事实源。** 不要凭记忆写 GPIO 号、I2C 地址或总线引脚。
2. **先提取契约，再写代码。** 没有契约时，先运行 `boardpact contract`。
3. **提交前必须审计。** 运行 `boardpact check --fail-on error`，修复到 0 error。
4. **不要修改 `.eprj3` 工程**，除非用户明确要求。BoardPact 只读提取。
5. **不确定就停下。** 如果契约中没有所需外设/引脚，向用户确认，不要猜测。

## 工作流

### 1. 定位工程与工具

```bash
# 找到 .eprj3 工程目录（用户会给出路径；不要扫描整个磁盘）
ls <project>.eprj3
boardpact doctor          # 检查 lceda-pro CLI 是否可用
```

如果 `boardpact` 未安装：

```bash
cd <boardpact-repo>
python -m pip install -e .
```

### 2. 提取板级契约

```bash
boardpact contract <project>.eprj3 -o .boardpact/contract.json
```

或者一步完成提取 + 审计：

```bash
boardpact probe <project>.eprj3 --firmware <firmware-dir> \
  --contract-out .boardpact/contract.json --format md -o .boardpact/report.md
```

### 3. 阅读契约（写代码前必做）

```bash
boardpact inspect --contract .boardpact/contract.json
```

重点关注：

- `mcu.pins[]`：**唯一可信的引脚表**（`pin`、`name`、`net`、`role`）；
- `buses[]`：I2C/SPI/UART 的 `scl_pin` / `sda_pin` / `sck_pin` / `mosi_pin` / `miso_pin` / `cs_pin`；
- `devices[]`：外设型号与 I2C 地址（如 HT16K33 `0x70`、SSD1306 `0x3C`）；
- `power_rails[]`：可用电源轨。

也可以直接读 JSON：`boardpact.contract.json`。

### 4. 生成 `board_pins.h`（可选）

```bash
boardpact gen-header --contract .boardpact/contract.json -o firmware/src/board_pins.h
```

生成的宏形如：

```c
#define BOARD_I2C1_SCL_PORT GPIOB
#define BOARD_I2C1_SCL_PIN  GPIO_Pin_6
#define BOARD_I2C1_SDA_PORT GPIOB
#define BOARD_I2C1_SDA_PIN  GPIO_Pin_7
```

固件中应使用这些宏，而不是手写数字。

### 5. 写/改固件时的规则

- 使用 `board_pins.h` 或契约中的 `pin`/`net`；
- I2C 初始化必须使用契约 `buses` 中对应总线的 SDA/SCL 引脚；
- I2C 从机地址必须匹配契约 `devices[].address`（注意 7 位/8 位写法）；
- 不要使用 `mcu_db` 标记为 reserved/strapping/flash 的引脚做普通 GPIO；
- 不要驱动仅输入引脚（ESP32 GPIO34-39 等）；
- 如果用户要求使用某个外设但契约中没有，先询问，不要虚构。

### 6. 提交前审计

```bash
boardpact check --contract .boardpact/contract.json --firmware <firmware-dir> --strict
```

- `error`：必须修复；
- `warning`：向用户解释原因，能修则修；
- `--format md -o .boardpact/report.md` 生成可评审报告；
- `--format sarif` 用于 CI。

### 7. 改版时

```bash
boardpact diff --old old.contract.json --new new.contract.json --firmware <firmware-dir>
```

逐条核对受影响的固件引用，必要时更新 `board_pins.h`。

## 常用命令速查

| 目的 | 命令 |
|---|---|
| 检查 EDA CLI | `boardpact doctor` |
| 提取契约 | `boardpact contract <project>.eprj3 -o .boardpact/contract.json` |
| 查看契约 | `boardpact inspect --contract .boardpact/contract.json` |
| 一步提取+审计 | `boardpact probe <project>.eprj3 --firmware <dir>` |
| 审计固件 | `boardpact check --contract <json> --firmware <dir> --fail-on error` |
| 生成头文件 | `boardpact gen-header --contract <json> -o board_pins.h` |
| 改版影响 | `boardpact diff --old a.json --new b.json --firmware <dir>` |

## 报告解读

每条 finding 包含：

- `rule`：规则编号（如 `PIN_ROLE_MISMATCH`）；
- `severity`：`error` / `warning` / `info`；
- `file` + `line`：固件源码位置；
- `pin` / `net`：涉及的 MCU 引脚与原理图网络；
- `evidence`：原始宏定义或 API 调用；
- `suggestion`：修复方向。

修复顺序：先修 `PIN_NOT_ON_MCU` / `PIN_RESERVED` / `PIN_FLASH` / `PIN_INPUT_ONLY` / `BUS_PIN_MISMATCH` / `I2C_ADDR_MISMATCH`，再处理 `PIN_ROLE_MISMATCH` 与 `PIN_STRAPPING`。

## 限制

- 只做静态分析，不替代编译、DRC、数据手册；
- 优先使用 `.eprj3` 文件夹工程；旧的 `.epro2` 可尝试 `boardpact import-epro2 <file> -o <dir>.eprj3`（实验性）；
- I2C 地址来自器件型号默认值，ADDR 引脚改接时需人工确认；
- 复杂宏/模板代码可能漏报，报告中的 `info` 提示需结合源码判断。
