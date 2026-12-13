"""Run all BoardPact acceptance cases TC-01 .. TC-05."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = [
    "tc01_real_project_contract.py",
    "tc02_buggy_firmware_audit.py",
    "tc03_fixed_firmware_pass.py",
    "tc04_revision_diff.py",
    "tc05_mcp_protocol.py",
]


def main() -> int:
    failed = 0
    for case in CASES:
        print(f"\n{'=' * 72}\n{case}\n{'=' * 72}")
        proc = subprocess.run([sys.executable, str(ROOT / "tests" / "cases" / case)], cwd=ROOT)
        if proc.returncode != 0:
            failed += 1
            print(f"FAIL: {case} (exit {proc.returncode})")
        else:
            print(f"PASS: {case}")
    print(f"\n{len(CASES) - failed}/{len(CASES)} acceptance cases passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
