# 嘉立创EDA 热身赛报名立项 — 填写内容

官方活动页：https://oshwhub.com/activities/ai-hardware-tool-ecosystem

报名入口：页面上的“报名立项”按钮（需登录嘉立创账号）。

## 参赛赛道

**AI Agent 赛道（Agent / Skill / Workflow）**

> 截图中的“工具生态赛道（插件/CLI/SDK/脚本）”也可以兼容，但 BoardPact 的主要形态是 Agent Skill + Workflow + MCP，建议选 AI Agent 赛道。

## 项目名称

```text
BoardPact 板约 — 固件-硬件契约审计 Agent
```

## 项目目标简述（约 1100 字，可直接粘贴）

```text
1. 场景与痛点：
嵌入式开发中，AI 编程助手能快速写固件，却不知道原理图的真实连接。原理图改版后 LED 从 PA5 挪到 PB0、I2C 的 SDA/SCL 交换、器件地址从 0x70 改成 0x71、SWDIO/BOOT/Flash 专用脚被当普通 GPIO——这些错误编译器不会报，往往等打样、烧录后才暴露，返工成本很高。现有引脚映射工具只解决“新项目生成代码”，无法审计已有固件仓库，也不能作为持续 CI 门禁。

2. 核心功能：
BoardPact（板约）是面向嘉立创EDA专业版的硬件-固件契约审计 Agent Skill + CLI Workflow。它通过官方 CLI 从 .eprj3 工程提取 MCU 引脚、网络、电源轨、I2C/SPI/UART 总线和外设地址，生成可版本管理的 board.contract.json；再扫描已有固件源码（ESP-IDF、Arduino、STM32 HAL、CH32、STM32CubeMX .ioc），逐条审计 GPIO 存在性/悬空/用途冲突、SWD/BOOT/Strapping/Flash/仅输入脚、I2C 地址/总线/上拉、ADC2/WiFi 等规则，输出带 file:line 证据的 HTML/Markdown/JSON/SARIF 报告；支持 --fail-on error 作为 CI 门禁，支持 boardpact diff 做改版影响分析，并可生成 board_pins.h。与“生成 BSP”的工具不同，BoardPact 0 侵入接入已有固件仓库，持续防止固件与硬件漂移。

3. EDA 接入方案：
真实接入嘉立创EDA专业版桌面客户端 V4.1.128 官方 CLI：无头打开 .eprj3 工程，调用 SCH_Netlist.getNetlist('JLCEDA') 导出真实网表，不依赖预设结果；支持 .eprj3 文件夹工程，并提供实验性 .epro2/.epru 导入工具。契约 JSON、原始网表和提取过程均可复现。

4. 预期交付与验证：
交付 CLI + Agent Skill + MCP stdio 服务 + 中文 README + 目标验收表 + 5 个可运行验收案例。已验证：294 器件真实徽章工程提取出 CH32V203C8T6 / 74 网络 / 3 总线；带错固件审计 7 错误 1 警告；修复版 0 错误 0 警告；改版 diff 定位受影响固件行；MCP 3 工具可被 AI 客户端发现。运行 python tests/cases/run_all.py 可复现 5/5。
```

字符数：约 1099（表单上限 2000）。

## 计划接入的全球模型厂商

建议逐个添加：

```text
DeepSeek（深度求索）
通义千问（阿里云）
智谱 GLM（智谱 AI）
OpenAI
```

说明：BoardPact 的规则引擎是确定性的，不依赖模型；上述厂商用于 Agent Skill / MCP 客户端的多模型兼容与交叉验证。

## 提交后待补

- GitHub 仓库：`https://github.com/zhou294/boardpact`
- 演示视频：录制后填入 B 站/腾讯视频链接
- 项目 ZIP：`boardpact-submission.zip`
