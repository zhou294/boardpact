"""TC-04: revision diff must find a moved pin and the affected firmware line."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from boardpact.contract import load_contract
from boardpact.diff import diff_contracts


def main() -> int:
    old = load_contract(ROOT / "demo" / "badge.contract.json")
    new = copy.deepcopy(old)
    new["project"]["name"] = "prompt-badge-v2"
    for pin in new["mcu"]["pins"]:
        if pin["pin"] == "PA0":
            pin["net"] = "KEY2"
    with tempfile.TemporaryDirectory() as tmp:
        firmware = Path(tmp)
        (firmware / "board_config.h").write_text(
            "#define KEY_PIN GPIO_Pin_0\n#define KEY_PORT GPIOA\n",
            encoding="utf-8",
        )
        diff = diff_contracts(old, new, firmware_dir=str(firmware))
    checks = {
        "PA0 changed KEY->KEY2": any(
            c.pin == "PA0" and c.old_net == "KEY" and c.new_net == "KEY2" for c in diff.pin_changes
        ),
        "firmware impact found": any(x["file"] == "board_config.h" and x["pin"] == "PA0" for x in diff.affected_firmware),
    }
    print("TC-04 revision impact")
    for change in diff.pin_changes:
        print(f"  {change.pin}: {change.old_net} -> {change.new_net}")
    for item in diff.affected_firmware:
        print(f"  affected: {item['file']}:{item['line']} {item['pin']}")
    for name, ok in checks.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
