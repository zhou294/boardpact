"""Report renderers: console, Markdown, JSON, SARIF."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .rules import AuditResult, Finding, role_label


_SEV_ICON = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}
_SEV_CN = {"error": "错误", "warning": "警告", "info": "提示"}


def _location(f: Finding) -> str:
    if f.file:
        return f"{f.file}:{f.line}" if f.line else f.file
    return "-"


def render_text(result: AuditResult, contract: dict[str, Any] | None = None) -> str:
    lines: list[str] = []
    if contract:
        mcu = contract.get("mcu") or {}
        lines.append(f"工程: {contract.get('project', {}).get('name', '?')}")
        if mcu:
            lines.append(f"MCU : {mcu.get('part')} ({mcu.get('designator')})")
        lines.append(
            f"契约: {contract.get('stats', {}).get('components', 0)} 器件 / "
            f"{contract.get('stats', {}).get('nets', 0)} 网络 / "
            f"{len(contract.get('buses') or [])} 总线"
        )
        lines.append("")
    counts = result.stats
    if result.findings:
        for f in result.findings:
            icon = _SEV_ICON.get(f.severity, "•")
            lines.append(f"{icon} [{f.id}] {f.title} ({f.rule})")
            lines.append(f"   {f.message}")
            if f.suggestion:
                lines.append(f"   → {f.suggestion}")
            lines.append(f"   @ {_location(f)}")
            if f.evidence:
                lines.append(f"   证据: {f.evidence[:220]}")
            lines.append("")
    else:
        lines.append("✅ 未发现固件与硬件契约不一致的问题。")
        lines.append("")
    lines.append(
        f"汇总: {counts.get('error', 0)} 错误, {counts.get('warning', 0)} 警告, "
        f"{counts.get('info', 0)} 提示; 扫描 {counts.get('firmware_files', 0)} 个固件文件, "
        f"识别 {counts.get('firmware_pins', 0)} 个引脚引用。"
    )
    if counts.get("error", 0):
        lines.append("结论: ❌ 未通过（存在错误级问题，会阻止 CI）。")
    elif counts.get("warning", 0):
        lines.append("结论: ⚠️ 通过（有警告，建议修复）。")
    else:
        lines.append("结论: ✅ 通过。")
    return "\n".join(lines)


def render_markdown(result: AuditResult, contract: dict[str, Any] | None = None) -> str:
    lines: list[str] = ["# BoardPact 固件-硬件契约审计报告", ""]
    if contract:
        mcu = contract.get("mcu") or {}
        lines += [
            "## 工程",
            "",
            "| 项目 | 值 |",
            "|---|---|",
            f"| 工程 | `{contract.get('project', {}).get('name', '?')}` |",
            f"| MCU | `{mcu.get('part', '未识别')}` / `{mcu.get('designator', '-')}` |",
            f"| 器件数 | {contract.get('stats', {}).get('components', 0)} |",
            f"| 网络数 | {contract.get('stats', {}).get('nets', 0)} |",
            f"| 总线 | {', '.join(b.get('protocol', '') + ':' + str(b.get('index', '')) for b in contract.get('buses') or []) or '-'} |",
            f"| 契约哈希 | `{contract.get('hash', '-')}` |",
            "",
        ]
    counts = result.stats
    verdict = "❌ 未通过" if counts.get("error", 0) else ("⚠️ 通过（有警告）" if counts.get("warning", 0) else "✅ 通过")
    lines += [
        "## 结论",
        "",
        f"**{verdict}** — {counts.get('error', 0)} 错误 / {counts.get('warning', 0)} 警告 / {counts.get('info', 0)} 提示。",
        "",
        f"扫描固件文件 {counts.get('firmware_files', 0)} 个，识别引脚引用 {counts.get('firmware_pins', 0)} 条、"
        f"I2C 地址 {counts.get('firmware_addresses', 0)} 条。",
        "",
    ]
    if result.findings:
        lines += [
            "## 问题列表",
            "",
            "| ID | 级别 | 规则 | 位置 | 摘要 |",
            "|---|---|---|---|---|",
        ]
        for f in result.findings:
            lines.append(
                f"| {f.id} | {_SEV_ICON.get(f.severity, '')} {_SEV_CN.get(f.severity, f.severity)} | `{f.rule}` | "
                f"`{_location(f)}` | {f.title} |"
            )
        lines += ["", "## 详情", ""]
        for f in result.findings:
            lines += [
                f"### {f.id} · {f.title}",
                "",
                f"- **级别**：{_SEV_ICON.get(f.severity, '')} {_SEV_CN.get(f.severity, f.severity)}",
                f"- **规则**：`{f.rule}`",
                f"- **位置**：`{_location(f)}`",
            ]
            if f.pin:
                lines.append(f"- **引脚**：`{f.pin}`")
            if f.net:
                lines.append(f"- **网络**：`{f.net}`")
            lines += ["", f.message, ""]
            if f.evidence:
                lines += ["> 证据：`" + f.evidence.replace("`", "'") + "`", ""]
            if f.suggestion:
                lines += [f"**建议**：{f.suggestion}", ""]
    else:
        lines += ["## 检查结果", "", "✅ 未发现固件与硬件契约不一致的问题。", ""]
    lines += [
        "---",
        "",
        "*由 BoardPact 自动生成。规则结果基于 `.eprj3` 网表与固件源码静态分析，"
        "上电前请结合数据手册与实物复核。*",
    ]
    return "\n".join(lines)


def render_json(
    result: AuditResult,
    contract: dict[str, Any] | None = None,
    scan_dict: dict[str, Any] | None = None,
) -> str:
    payload = {
        "tool": "boardpact",
        "schema": "boardpact.report/v1",
        "contract": {
            "project": (contract or {}).get("project", {}).get("name"),
            "hash": (contract or {}).get("hash"),
            "mcu": ((contract or {}).get("mcu") or {}).get("part"),
        },
        "summary": result.stats,
        "findings": [f.to_dict() for f in result.findings],
    }
    if scan_dict is not None:
        payload["firmware"] = scan_dict
    return json.dumps(payload, ensure_ascii=False, indent=2)


def render_sarif(result: AuditResult, contract: dict[str, Any] | None = None) -> str:
    rule_ids = sorted({f.rule for f in result.findings})
    rules = [
        {
            "id": rule_id,
            "name": rule_id,
            "shortDescription": {"text": rule_id.replace("_", " ").title()},
        }
        for rule_id in rule_ids
    ]
    results = []
    for f in result.findings:
        item: dict[str, Any] = {
            "ruleId": f.rule,
            "level": {"error": "error", "warning": "warning", "info": "note"}.get(f.severity, "note"),
            "message": {"text": f"{f.title}: {f.message}"},
        }
        if f.file:
            item["locations"] = [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": f.file.replace("\\", "/")},
                        "region": {"startLine": max(1, f.line)},
                    }
                }
            ]
        results.append(item)
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "BoardPact", "rules": rules}},
                "results": results,
                "properties": {"project": (contract or {}).get("project", {}).get("name")},
            }
        ],
    }
    return json.dumps(sarif, ensure_ascii=False, indent=2)


def render_html(result: AuditResult, contract: dict[str, Any] | None = None) -> str:
    counts = result.stats
    verdict = "未通过" if counts.get("error", 0) else ("通过（有警告）" if counts.get("warning", 0) else "通过")
    verdict_class = "bad" if counts.get("error", 0) else ("warn" if counts.get("warning", 0) else "good")
    mcu = (contract or {}).get("mcu") or {}
    project = (contract or {}).get("project", {})
    rows = []
    for f in result.findings:
        sev_class = {"error": "bad", "warning": "warn", "info": "note"}.get(f.severity, "note")
        loc = f"{f.file}:{f.line}" if f.file else "-"
        rows.append(
            f'<tr class="{sev_class}"><td><code>{f.id}</code></td>'
            f'<td><span class="pill {sev_class}">{_SEV_CN.get(f.severity, f.severity)}</span></td>'
            f"<td><code>{f.rule}</code></td><td><code>{loc}</code></td><td>{_esc(f.title)}</td></tr>"
        )
    details = []
    for f in result.findings:
        sev_class = {"error": "bad", "warning": "warn", "info": "note"}.get(f.severity, "note")
        details.append(
            f'<article class="finding {sev_class}"><h3>{f.id} · {_esc(f.title)} '
            f'<span class="pill {sev_class}">{_SEV_CN.get(f.severity, f.severity)}</span></h3>'
            f'<p class="meta"><code>{f.rule}</code> · <code>{_esc(f.file)}:{f.line}</code>'
            f'{(" · 引脚 <b>" + _esc(f.pin) + "</b>") if f.pin else ""}</p>'
            f"<p>{_esc(f.message)}</p>"
            f'{("<pre>" + _esc(f.evidence) + "</pre>") if f.evidence else ""}'
            f'{("<p class=\"suggestion\">建议：" + _esc(f.suggestion) + "</p>") if f.suggestion else ""}</article>'
        )
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BoardPact 审计报告 · {_esc(project.get('name', ''))}</title>
<style>
:root{{--bg:#0b1020;--panel:#111a33;--line:#24325a;--text:#e8eefc;--muted:#8fa1c7;--good:#2dd4bf;--warn:#fbbf24;--bad:#fb7185;}}
*{{box-sizing:border-box}} body{{margin:0;background:radial-gradient(1200px 600px at 20% -10%,#1b2a56 0%,var(--bg) 55%);color:var(--text);font:15px/1.65 "Segoe UI",system-ui,-apple-system,"Microsoft YaHei",sans-serif}}
.wrap{{max-width:1080px;margin:0 auto;padding:42px 24px 80px}}
header{{display:flex;align-items:flex-start;justify-content:space-between;gap:20px;border-bottom:1px solid var(--line);padding-bottom:22px;margin-bottom:28px}}
h1{{font-size:28px;margin:0 0 6px}} .sub{{color:var(--muted)}} .logo{{font-size:13px;letter-spacing:.18em;color:var(--good);text-transform:uppercase}}
.cards{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:24px 0}}
.card{{background:linear-gradient(180deg,#141f3e,#0f1730);border:1px solid var(--line);border-radius:14px;padding:18px}}
.card .n{{font-size:34px;font-weight:700;line-height:1.1}} .card .l{{color:var(--muted);font-size:13px;margin-top:4px}}
.bad .n,.bad{{color:var(--bad)}} .warn .n,.warn{{color:var(--warn)}} .good .n,.good{{color:var(--good)}} .note .n,.note{{color:#93c5fd}}
.verdict{{display:inline-block;padding:8px 16px;border-radius:999px;border:1px solid currentColor;font-weight:700}}
table{{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:14px;overflow:hidden}}
th,td{{padding:11px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}} th{{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.08em}}
tr:last-child td{{border-bottom:none}} code{{font:12px/1.5 Consolas,"Cascadia Code",monospace;color:#b9d2ff}}
.pill{{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:700;border:1px solid currentColor}}
.finding{{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--muted);border-radius:12px;padding:16px 18px;margin:14px 0}}
.finding.bad{{border-left-color:var(--bad)}} .finding.warn{{border-left-color:var(--warn)}} .finding.note{{border-left-color:#93c5fd}}
.finding h3{{margin:0 0 6px;font-size:17px}} .meta{{color:var(--muted);font-size:13px;margin:0 0 10px}}
pre{{white-space:pre-wrap;word-break:break-word;background:#0a1226;padding:10px 12px;border-radius:8px;color:#c7d7f7;font:12px/1.55 Consolas,monospace}}
.suggestion{{color:var(--good)}}
footer{{color:var(--muted);font-size:12px;margin-top:36px;border-top:1px solid var(--line);padding-top:14px}}
@media(max-width:760px){{.cards{{grid-template-columns:repeat(2,1fr)}} header{{flex-direction:column}}}}
</style></head><body><div class="wrap">
<header><div><div class="logo">BoardPact · 板约</div><h1>固件–硬件契约审计报告</h1>
<div class="sub">工程 <b>{_esc(project.get('name', '-'))}</b> · MCU <b>{_esc(mcu.get('part', '未识别'))}</b> · 契约 <code>{_esc((contract or {}).get('hash', '-'))}</code></div></div>
<div class="verdict {verdict_class}">{verdict}</div></header>
<section class="cards">
<div class="card bad"><div class="n">{counts.get('error', 0)}</div><div class="l">错误 Error</div></div>
<div class="card warn"><div class="n">{counts.get('warning', 0)}</div><div class="l">警告 Warning</div></div>
<div class="card note"><div class="n">{counts.get('info', 0)}</div><div class="l">提示 Info</div></div>
<div class="card good"><div class="n">{counts.get('firmware_pins', 0)}</div><div class="l">固件引脚引用</div></div>
</section>
<h2>问题列表</h2>
<table><thead><tr><th>ID</th><th>级别</th><th>规则</th><th>位置</th><th>摘要</th></tr></thead><tbody>
{''.join(rows) or '<tr><td colspan="5">✅ 无问题</td></tr>'}
</tbody></table>
<h2 style="margin-top:32px">详情</h2>
{''.join(details) or '<p class="good">✅ 未发现固件与硬件契约不一致的问题。</p>'}
<footer>由 BoardPact 自动生成 · 规则结果基于 .eprj3 网表与固件源码静态分析，上电前请结合数据手册与实物复核。</footer>
</div></body></html>"""
    return html


def _esc(text: str | None) -> str:
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def write_report(text: str, path: str | Path | None) -> None:
    if not path:
        return
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
