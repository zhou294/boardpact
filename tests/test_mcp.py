"""Smoke test for the dependency-free MCP stdio server."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class McpTests(unittest.TestCase):
    def test_initialize_and_tools_list(self):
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
        self.assertEqual(proc.returncode, 0, proc.stderr)
        replies = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        by_id = {r["id"]: r for r in replies}
        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "boardpact")
        names = {tool["name"] for tool in by_id[2]["result"]["tools"]}
        self.assertEqual(names, {"boardpact_contract", "boardpact_check", "boardpact_inspect"})


if __name__ == "__main__":
    unittest.main()
