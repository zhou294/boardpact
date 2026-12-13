# BoardPact 演示视频脚本（约 3 分钟）

> 目标：让评审看到**真实操作**，而不是概念图。建议 1080p，录屏即可，不露脸。

## 录制前准备

```bash
cd C:/Users/34172/.zcode/workspace/draft-91f962b6-96f1-4e04-905b-31d664e9cff0/boardpact
python -m boardpact doctor
```

确认输出包含 `"connected": true` 或可无头启动；保证 `lceda-pro` 可用。

## 分镜

### 0:00–0:15 开场：问题

画面：打开 `README.md` 首页，鼠标指向标题和痛点列表。

旁白：

> “AI 写固件很快，但编译器不知道你的板子长什么样。LED 从 PA5 挪到 PB0、I2C 地址从 0x70 改到 0x71、把 SWDIO 当 GPIO——这些错误都要等打样回来才炸。”

### 0:15–0:40 真实工程

画面：打开嘉立创EDA，展示 `demo/board/prompt-badge-4layer` 原理图；鼠标划过 CH32V203C8T6、两个 HT16K33、LSM6DS3、294 个器件。

旁白：

> “这是官方 AI 设计案例中的 32×8 LED 徽章，294 个器件，真实 `.eprj3` 工程。我们不是拿一份预设 JSON 演示。”

### 0:40–1:30 真实提取 + 审计

画面：终端执行：

```bash
python -m boardpact probe demo/board/prompt-badge-4layer \
  --firmware demo/badge-firmware \
  --format html -o demo/report.html --fail-on none
```

展示输出：`CH32V203C8T6 / 294 器件 / 74 网络 / 3 总线`。

打开 `demo/report.html`，滚动展示 7 个错误、1 个警告：

- `PA2` 悬空仍被当 LED；
- `PA13` 是 SWDIO；
- `PB2` 是 BOOT1；
- `PB8/PB9` 不是 I2C1；
- HT16K33 地址 `0x71` ≠ `0x70`。

旁白：

> “所有结果来自官方 CLI 导出的真实网表，不是硬编码。每条都带 file:line 和修复建议。”

### 1:30–2:00 修复对照

画面：终端执行：

```bash
python -m boardpact check --contract demo/badge.contract.json \
  --firmware demo/badge-firmware-fixed
```

展示：

```text
0 错误, 0 警告
结论: ✅ 通过。
```

旁白：

> “同一份契约，修复版清零。可以放进 CI，阻止固件再次漂移。”

### 2:00–2:30 CI + 改版分析

画面：终端执行：

```bash
python -m boardpact check --contract demo/badge.contract.json \
  --firmware demo/badge-firmware --format sarif -o demo.sarif --fail-on error
echo $?     # 1
```

再执行：

```bash
python tests/cases/tc04_revision_diff.py
```

展示 `PA0: KEY -> KEY2` 和受影响的 `board_config.h:1`。

旁白：

> “退出码 1 直接卡住 PR；改版分析能定位到仍引用旧引脚的那一行固件。”

### 2:30–2:50 Agent Skill / MCP

画面：打开 `skills/boardpact/SKILL.md`，展示“先读契约、再写代码、提交前审计”；再执行：

```bash
python tests/cases/tc05_mcp_protocol.py
```

旁白：

> “它不是让大模型猜引脚，而是把确定性契约通过 CLI、MCP 和 Agent Skill 交给 AI 编程助手。”

### 2:50–3:00 收尾

画面：README 的 `#嘉立创EDA AI生态热身赛` 和仓库地址。

旁白：

> “BoardPact，让 AI 真正读懂工程。谢谢。”

## 录制建议

1. 终端字号调大（16–18px），使用深色主题。
2. 分段录制，最后剪辑；每段只展示一条命令的结果。
3. 先跑一遍 `python tests/cases/run_all.py` 确认 5/5。
4. `demo/report.html` 提前在浏览器打开，方便展示。
5. 视频标题建议：`BoardPact 板约 — 让固件永远对得上原理图 | 嘉立创EDA AI生态热身赛`。
