"""Tests for the revision diff."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from boardpact.diff import diff_contracts


def contract(project: str, pins: dict[str, str]) -> dict:
    return {
        "project": {"name": project},
        "mcu": {
            "part": "CH32V203C8T6",
            "family": "ch32v",
            "pins": [
                {"pin": name, "name": name, "net": net, "aliases": [name]}
                for name, net in pins.items()
            ],
        },
        "components": [],
        "nets": {net: [] for net in pins.values() if net},
    }


class DiffTests(unittest.TestCase):
    def test_pin_change_and_firmware_impact(self):
        old = contract("v1", {"PA5": "LED1", "PB6": "SCL1"})
        new = contract("v2", {"PA5": "KEY1", "PB6": "SCL1"})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "board.h").write_text(
                "#define STATUS_LED_PIN GPIO_Pin_5\n#define STATUS_LED_PORT GPIOA\n",
                encoding="utf-8",
            )
            diff = diff_contracts(old, new, firmware_dir=str(root))
        self.assertEqual(len(diff.pin_changes), 1)
        self.assertEqual(diff.pin_changes[0].pin, "PA5")
        self.assertEqual(diff.pin_changes[0].old_net, "LED1")
        self.assertEqual(diff.pin_changes[0].new_net, "KEY1")
        self.assertEqual(len(diff.affected_firmware), 1)
        self.assertEqual(diff.affected_firmware[0]["file"], "board.h")


if __name__ == "__main__":
    unittest.main()
