"""Minimal MCP (Model Context Protocol) stdio server for BoardPact.

It exposes BoardPact as three tools so any MCP-capable AI client can:
  * extract a board contract from a .eprj3 project
  * audit a firmware tree
  * inspect a contract

The implementation is dependency-free (JSON-RPC 2.0, newline-delimited
messages), which keeps installation trivial on engineering workstations.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .contract import build_contract, describe_contract, load_contract, save_contract
from .easyeda import EasyEDA, EasyEDAError
from .firmware import scan_firmware
from .report import render_markdown
from .rules import audit

TOOLS = [
    {
        "name": "boardpact_contract",
        "description": "从嘉立创EDA .eprj3 工程提取板级契约（MCU 引脚/网络/总线/外设地址）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程目录或 .eprj3 文件路径"},
                "output_path": {"type": "string", "description": "契约输出 JSON 路径（默认 .boardpact/contract.json）"},
            },
            "required": ["project_path"],
        },
    },
    {
        "name": "boardpact_check",
        "description": "审计固件源码与板级契约的一致性，返回 Markdown 报告。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "contract_path": {"type": "string", "description": "boardpact.contract.json 路径"},
                "firmware_dir": {"type": "string", "description": "固件源码目录"},
            },
            "required": ["contract_path", "firmware_dir"],
        },
    },
    {
        "name": "boardpact_inspect",
        "description": "查看板级契约中的 MCU 引脚、总线与外设。",
        "inputSchema": {
            "type": "object",
            "properties": {"contract_path": {"type": "string"}},
            "required": ["contract_path"],
        },
    },
]


def _tool_contract(args: dict[str, Any]) -> str:
    project = args.get("project_path")
    if not project:
        raise ValueError("缺少 project_path")
    output = args.get("output_path") or ".boardpact/contract.json"
    netlist = EasyEDA().extract_netlist(project)
    contract = build_contract(netlist, project_name=Path(project).stem, project_path=str(project))
    save_contract(contract, output)
    return describe_contract(contract) + f"\n契约已写入：{output}"


def _tool_check(args: dict[str, Any]) -> str:
    contract = load_contract(args["contract_path"])
    firmware = args["firmware_dir"]
    scan = scan_firmware(firmware, family=(contract.get("mcu") or {}).get("family") or "generic")
    result, _ = audit(contract, firmware, scan=scan)
    return render_markdown(result, contract)


def _tool_inspect(args: dict[str, Any]) -> str:
    contract = load_contract(args["contract_path"])
    lines = [describe_contract(contract), ""]
    mcu = contract.get("mcu") or {}
    for pin in mcu.get("pins") or []:
        lines.append(f"{pin.get('number'):>3} {pin.get('name'):<18} {pin.get('net') or '-'}")
    return "\n".join(lines)


_HANDLERS: dict[str, Callable[[dict[str, Any]], str]] = {
    "boardpact_contract": _tool_contract,
    "boardpact_check": _tool_check,
    "boardpact_inspect": _tool_inspect,
}


def _respond(message_id: Any, result: Any = None, error: dict[str, Any] | None = None) -> None:
    payload: dict[str, Any] = {"jsonrpc": "2.0", "id": message_id}
    if error is not None:
        payload["error"] = error
    else:
        payload["result"] = result
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def serve() -> int:
    """Run the MCP server over stdin/stdout until EOF."""
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            continue
        method = message.get("method")
        message_id = message.get("id")
        if method == "initialize":
            requested = (message.get("params") or {}).get("protocolVersion") or "2024-11-05"
            _respond(
                message_id,
                {
                    "protocolVersion": requested,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "boardpact", "version": __version__},
                },
            )
        elif method in ("notifications/initialized", "initialized"):
            continue
        elif method == "tools/list":
            _respond(message_id, {"tools": TOOLS})
        elif method == "tools/call":
            params = message.get("params") or {}
            name = params.get("name")
            arguments = params.get("arguments") or {}
            handler = _HANDLERS.get(name)
            if handler is None:
                _respond(message_id, error={"code": -32601, "message": f"unknown tool: {name}"})
                continue
            try:
                text = handler(arguments)
                _respond(message_id, {"content": [{"type": "text", "text": text}], "isError": False})
            except Exception as exc:  # noqa: BLE001 - tool errors are reported to the client
                _respond(message_id, {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True})
        elif message_id is not None:
            _respond(message_id, error={"code": -32601, "message": f"unknown method: {method}"})
    return 0
