"""Tests for contract extraction and inference."""

from __future__ import annotations

import unittest

from boardpact.contract import build_contract, mcu_pin_lookup


def _pin(name: str, number: str, net: str) -> dict:
    return {"name": name, "number": number, "net": net}


def synthetic_netlist() -> dict:
    return {
        "version": "2.0.0",
        "components": {
            "gge1": {
                "props": {
                    "Designator": "U1",
                    "DeviceName": "CH32V203C8T6",
                    "Manufacturer Part": "CH32V203C8T6",
                    "Supplier Part": "C3001172",
                    "Unique ID": "gge1",
                },
                "pinInfoMap": {
                    "1": _pin("VBAT", "1", "3V3"),
                    "7": _pin("NRST", "7", "NRST"),
                    "10": _pin("PA0/WKUP/ADC0", "10", "KEY"),
                    "18": _pin("PB0/ADC8", "18", "IMU_INT1"),
                    "20": _pin("PB2/BOOT1", "20", "BOOT1"),
                    "21": _pin("PB10", "21", "SCL2"),
                    "22": _pin("PB11", "22", "SDA2"),
                    "34": _pin("PA13/SWDIO", "34", "SWDIO"),
                    "37": _pin("PA14/SWCLK", "37", "SWCLK"),
                    "42": _pin("PB6", "42", "SCL1"),
                    "43": _pin("PB7", "43", "SDA1"),
                    "44": _pin("BOOT0", "44", "BOOT0"),
                },
            },
            "gge2": {
                "props": {
                    "Designator": "U2",
                    "DeviceName": "HT16K33A-28SOP",
                    "Manufacturer Part": "HT16K33A-28SOP",
                    "Unique ID": "gge2",
                },
                "pinInfoMap": {
                    "26": _pin("SCL", "26", "SCL1"),
                    "27": _pin("SDA", "27", "SDA1"),
                    "28": _pin("VDD", "28", "5V"),
                },
            },
            "gge3": {
                "props": {"Designator": "SW1", "DeviceName": "TS-1088-AR02016", "Unique ID": "gge3"},
                "pinInfoMap": {
                    "1": _pin("1", "1", "GND"),
                    "2": _pin("2", "2", "KEY"),
                },
            },
            "gge4": {
                "props": {"Designator": "D1", "DeviceName": "NCD0402R1", "Unique ID": "gge4"},
                "pinInfoMap": {
                    "1": _pin("A", "1", "LED1"),
                    "2": _pin("K", "2", "GND"),
                },
            },
        },
    }


class ContractTests(unittest.TestCase):
    def test_mcu_detection_and_aliases(self):
        contract = build_contract(synthetic_netlist(), project_name="synthetic")
        self.assertIsNotNone(contract["mcu"])
        self.assertEqual(contract["mcu"]["part"], "CH32V203C8T6")
        lookup = mcu_pin_lookup(contract)
        self.assertIn("PA13", lookup)
        self.assertIn("SWDIO", lookup)
        self.assertEqual(lookup["PA13"]["net"], "SWDIO")

    def test_roles_and_buses(self):
        contract = build_contract(synthetic_netlist(), project_name="synthetic")
        self.assertEqual(contract["roles"]["SCL1"], "i2c_scl")
        self.assertEqual(contract["roles"]["SDA1"], "i2c_sda")
        self.assertEqual(contract["roles"]["KEY"], "button")
        self.assertEqual(contract["roles"]["LED1"], "led")
        buses = {b["index"]: b for b in contract["buses"] if b["protocol"] == "i2c"}
        self.assertIn("1", buses)
        self.assertEqual(buses["1"]["scl_pin"], "PB6")
        self.assertEqual(buses["1"]["sda_pin"], "PB7")
        self.assertEqual(contract["devices"][0]["address"], 0x70)

    def test_contract_hash_stable(self):
        a = build_contract(synthetic_netlist(), project_name="synthetic")
        b = build_contract(synthetic_netlist(), project_name="synthetic")
        self.assertEqual(a["hash"], b["hash"])


if __name__ == "__main__":
    unittest.main()
