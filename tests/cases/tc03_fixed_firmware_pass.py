"""TC-03: the fixed firmware must pass with zero findings."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from boardpact.contract import load_contract
from boardpact.firmware import scan_firmware
from boardpact.rules import audit


def main() -> int:
    contract = load_contract(ROOT / "demo" / "badge.contract.json")
    firmware = ROOT / "demo" / "badge-firmware-fixed"
    scan = scan_firmware(firmware, family=contract["mcu"]["family"])
    result, _ = audit(contract, str(firmware), scan=scan)
    checks = {
        "0 errors": result.stats.get("error") == 0,
        "0 warnings": result.stats.get("warning") == 0,
        "no findings": len(result.findings) == 0,
    }
    print("TC-03 fixed firmware pass")
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
