"""TC-01: real EDA integration — extract a contract from a real .eprj3 project."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from boardpact.contract import build_contract
from boardpact.easyeda import EasyEDA, EasyEDAError


def main() -> int:
    project = ROOT / "demo" / "board" / "prompt-badge-4layer"
    try:
        netlist = EasyEDA().extract_netlist(project)
    except EasyEDAError as exc:
        print(f"SKIP/FAIL: EasyEDA CLI unavailable or project failed: {exc}")
        return 2
    contract = build_contract(netlist, project_name=project.name, project_path=str(project))
    mcu = contract.get("mcu") or {}
    stats = contract.get("stats") or {}
    checks = {
        "mcu includes CH32V203C8T6": "CH32V203C8T6" in (mcu.get("part") or ""),
        "294 components": stats.get("components") == 294,
        "74 nets": stats.get("nets") == 74,
        "3 buses": len(contract.get("buses") or []) == 3,
        "I2C1 SCL=PB6": any(b.get("protocol") == "i2c" and b.get("scl_pin") == "PB6" for b in contract.get("buses") or []),
    }
    print("TC-01 real .eprj3 extraction")
    print(f"  project: {project}")
    print(f"  MCU: {mcu.get('part')}  components={stats.get('components')} nets={stats.get('nets')}")
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
