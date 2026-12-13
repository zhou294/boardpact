"""Rule-engine regression tests against the real badge contract + demo firmware."""

from __future__ import annotations

import unittest
from pathlib import Path

from boardpact.contract import load_contract
from boardpact.firmware import scan_firmware
from boardpact.rules import audit

ROOT = Path(__file__).resolve().parents[1]


class RuleTests(unittest.TestCase):
    def test_badge_demo_finds_planted_bugs(self):
        contract = load_contract(ROOT / "demo" / "badge.contract.json")
        firmware = ROOT / "demo" / "badge-firmware"
        scan = scan_firmware(firmware, family=contract["mcu"]["family"])
        result, _ = audit(contract, str(firmware), scan=scan)
        rules = {f.rule for f in result.findings}
        self.assertIn("PIN_UNCONNECTED", rules)
        self.assertIn("PIN_RESERVED", rules)
        self.assertIn("PIN_ROLE_MISMATCH", rules)
        self.assertIn("BUS_PIN_MISMATCH", rules)
        self.assertIn("I2C_ADDR_MISMATCH", rules)
        self.assertIn("PIN_STRAPPING", rules)
        self.assertGreaterEqual(result.stats["error"], 5)

    def test_fixed_demo_is_clean(self):
        contract = load_contract(ROOT / "demo" / "badge.contract.json")
        firmware = ROOT / "demo" / "badge-firmware-fixed"
        scan = scan_firmware(firmware, family=contract["mcu"]["family"])
        result, _ = audit(contract, str(firmware), scan=scan)
        self.assertEqual(result.stats["error"], 0)
        self.assertEqual(result.stats["warning"], 0)
        self.assertEqual(result.findings, [])


if __name__ == "__main__":
    unittest.main()
