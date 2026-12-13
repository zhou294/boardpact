# 模型接入与多模型验证

赛事要求：AI Agent 赛道须接入模型；使用模型的作品须提供可复现的运行记录，至少验证一家厂商，并注明模型名称/版本、测试样例、预期结果和运行命令。

BoardPact 的设计是 **确定性审计核心 + 可选模型解释层**：

- 规则引擎负责事实（引脚、网络、地址、退出码），不依赖任何模型；
- `boardpact explain` 将审计报告交给 OpenAI 兼容模型，生成“修复优先级 + 修改位置 + 复测命令”的修复计划；
- 模型输出不作为通过/失败依据，避免模型幻觉改变门禁结果。

## 模型接入

支持任意 OpenAI 兼容接口（云端 API、Agent 宿主或本地模型）：

```bash
set BOARDPACT_LLM_BASE_URL=https://api.deepseek.com/v1
set BOARDPACT_LLM_API_KEY=<your-key>
set BOARDPACT_LLM_MODEL=deepseek-chat

python -m boardpact check --contract demo/badge.contract.json \
  --firmware demo/badge-firmware --format json -o demo/report.json

python -m boardpact explain --report demo/report.json -o demo/repair-plan.md
```

> 密钥只从环境变量读取，不写入命令行、代码或仓库。

## 可复现测试样例

统一测试样例：`demo/badge.contract.json` + `demo/badge-firmware`（5 类预埋错误）。

预期确定性结果：

```text
7 errors / 1 warning
PIN_UNCONNECTED, PIN_RESERVED, PIN_ROLE_MISMATCH, BUS_PIN_MISMATCH,
I2C_ADDR_MISMATCH, PIN_STRAPPING
```

运行命令：

```bash
python -m boardpact check --contract demo/badge.contract.json \
  --firmware demo/badge-firmware --format json -o demo/report.json
```

## 厂商验证记录表

| 厂商 | 模型名称/版本 | 测试样例 | 运行命令 | 预期结果 | 实测 |
|---|---|---|---|---|---|
| 本地 Mock（CI） | `test-model`（本地 HTTP mock） | `tests/test_model.py` | `python -m unittest tests.test_model -v` | OpenAI 兼容调用返回修复建议 | ✅ 通过 |
| DeepSeek | 待填入实际模型名/版本 | `demo/badge-firmware` | `python -m boardpact explain --report demo/report.json` | 返回按优先级排序的修复计划，且不篡改确定性结论 | 待有 API Key 后实测 |
| 通义千问 | 待填入实际模型名/版本 | 同上 | 同上 | 同上 | 待有 API Key 后实测 |
| 智谱 GLM | 待填入实际模型名/版本 | 同上 | 同上 | 同上 | 待有 API Key 后实测 |

> 正式提交前，至少选择一家厂商填入真实模型名称/版本并保留运行日志；同一作品版本、同一组测试样例验证多家厂商时，分别记录。

## Agent 宿主验证

BoardPact 也可以作为 Agent Skill 被宿主直接使用。宿主验证记录建议包含：

- 宿主：ZCode / Claude Code / Codex / WorkBuddy 等
- 模型：实际模型名称与版本（例如 `DeepSeek-V4.1-Flash-1017`）
- 测试样例：`tests/cases/tc02_buggy_firmware_audit.py`
- 运行命令：`python tests/cases/tc02_buggy_firmware_audit.py`
- 预期结果：`7 errors / 1 warning`，6 类规则命中
- 实际输出：粘贴终端输出或 CI 日志
