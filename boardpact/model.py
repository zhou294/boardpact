"""Optional OpenAI-compatible model integration.

BoardPact's audit core is deliberately deterministic.  This module adds an
*optional* explanation layer for AI Agent hosts: the deterministic report is
the evidence, the model only turns it into a prioritized repair plan.  No
model output is ever used as a pass/fail gate.

Environment variables:
    BOARDPACT_LLM_BASE_URL   e.g. https://api.deepseek.com/v1
    BOARDPACT_LLM_API_KEY    provider key (never pass on the command line)
    BOARDPACT_LLM_MODEL      e.g. deepseek-chat
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class ModelError(RuntimeError):
    pass


def _endpoint(base_url: str) -> str:
    base = (base_url or "").rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def chat(
    *,
    prompt: str,
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    timeout: float = 90.0,
) -> str:
    base = base_url or os.environ.get("BOARDPACT_LLM_BASE_URL", "")
    key = api_key or os.environ.get("BOARDPACT_LLM_API_KEY", "")
    name = model or os.environ.get("BOARDPACT_LLM_MODEL", "")
    if not base or not key or not name:
        raise ModelError(
            "模型未配置。请设置 BOARDPACT_LLM_BASE_URL、BOARDPACT_LLM_API_KEY、BOARDPACT_LLM_MODEL；"
            "例如 DeepSeek: BOARDPACT_LLM_BASE_URL=https://api.deepseek.com/v1, "
            "BOARDPACT_LLM_MODEL=deepseek-chat。"
        )
    payload = {
        "model": name,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "你是嵌入式硬件工程师，只根据给定的审计证据提出可验证的修复步骤。"},
            {"role": "user", "content": prompt},
        ],
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        _endpoint(base),
        data=data,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise ModelError(f"模型 HTTP {exc.code}: {detail}") from exc
    except Exception as exc:  # noqa: BLE001
        raise ModelError(f"模型请求失败：{exc}") from exc
    try:
        return str(body["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise ModelError(f"模型响应格式不符合 OpenAI 兼容格式：{str(body)[:500]}") from exc


def build_prompt(report: dict[str, Any]) -> str:
    findings = report.get("findings") or []
    lines = [
        "以下是 BoardPact 的确定性审计结果（JSON 摘要）。请给出：",
        "1) 按风险排序的修复优先级；2) 每个 finding 的具体修改位置和建议；3) 修复后应重新运行的命令。",
        "不要编造 report 中没有的引脚、网络或地址。",
        "",
        json.dumps(
            {
                "contract": report.get("contract"),
                "summary": report.get("summary"),
                "findings": findings,
            },
            ensure_ascii=False,
            indent=2,
        ),
    ]
    return "\n".join(lines)
