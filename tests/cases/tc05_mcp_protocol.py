"""TC-05: MCP stdio protocol advertises the three BoardPact tools."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    messages = "\n".join(
        [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        ]
    ) + "\n"
    proc = subprocess.run(
        [sys.executable, "-m", "boardpact", "mcp"],
        input=messages,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=30,
    )
    replies = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    by_id = {r["id"]: r for r in replies}
    tools = {t["name"] for t in by_id.get(2, {}).get("result", {}).get("tools", [])}
    checks = {
        "server initialized": by_id.get(1, {}).get("result", {}).get("serverInfo", {}).get("name") == "boardpact",
        "three tools advertised": tools == {"boardpact_contract", "boardpact_check", "boardpact_inspect"},
    }
    print("TC-05 MCP protocol")
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
