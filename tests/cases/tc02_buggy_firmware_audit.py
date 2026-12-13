"""TC-02: buggy firmware must produce the expected error set."""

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
    firmware = ROOT / "demo" / "badge-firmware"
    scan = scan_firmware(firmware, family=contract["mcu"]["family"])
    result, _ = audit(contract, str(firmware), scan=scan)
    rules = {f.rule for f in result.findings}
    expected_rules = {
        "PIN_UNCONNECTED",
        "PIN_RESERVED",
        "PIN_ROLE_MISMATCH",
        "BUS_PIN_MISMATCH",
        "I2C_ADDR_MISMATCH",
        "PIN_STRAPPING",
    }
    checks = {
        "7 errors": result.stats.get("error") == 7,
        "1 warning": result.stats.get("warning") == 1,
        "expected rules present": expected_rules.issubset(rules),
    }
    print("TC-02 buggy firmware audit")
    for finding in result.findings:
        print(f"  {finding.id} {finding.severity:7} {finding.rule:20} {finding.file}:{finding.line}")
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
