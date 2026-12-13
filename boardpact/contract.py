"""Build a board contract from a JLCEDA netlist.

The contract is the bridge between schematic truth and firmware source.  It is
deliberately framework-neutral: pins, nets, buses, power rails and peripheral
roles are described once and consumed by the firmware auditor, the header
generator and revision diff.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import __version__
from .mcu_db import detect_mcu, family_of, normalize_pin_name, pin_aliases

SCHEMA = "boardpact.contract/v1"

# ---------------------------------------------------------------------------
# net helpers
# ---------------------------------------------------------------------------

_POWER_RE = re.compile(
    r"^(GND|AGND|PGND|DGND|[+-]?(?:\d+(?:\.\d+)?V|\d+V\d*)|VCC|VDD|VBAT|VBUS|VIN|3V3|5V)$",
    re.IGNORECASE,
)
_GROUND_RE = re.compile(r"^(GND|AGND|PGND|DGND|VSS.*)$", re.IGNORECASE)
_POWER_SUPPLY_RE = re.compile(
    r"^(\+?(3\.3V|3V3|5V|5V0|VCC|VDD|VBAT|VBUS|VIN)|\+?\d+V)$", re.IGNORECASE
)

_ROLE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(GND|AGND|PGND|DGND|VSS\w*)$", re.I), "ground"),
    (re.compile(r"^(3V3|3\.3V|\+3\.3V|5V|5V0|\+5V|VCC|VDD|VBAT|VBUS|VIN|\d+V\d*)$", re.I), "power"),
    (re.compile(r"^(NRST|RESET|RST)$", re.I), "reset"),
    (re.compile(r"^BOOT\d*$", re.I), "boot"),
    (re.compile(r"^SWD(IO|CLK)$|^SWDIO$|^SWCLK$", re.I), "swd"),
    (re.compile(r"^USB[_-]?DP$|^D\+$", re.I), "usb_dp"),
    (re.compile(r"^USB[_-]?DM$|^D-$", re.I), "usb_dm"),
    (re.compile(r"^(OSC_?IN|OSC1|XTAL_IN|XI)$", re.I), "clock"),
    (re.compile(r"^(OSC_?OUT|OSC2|XTAL_OUT|XO)$", re.I), "clock"),
    (re.compile(r"^SCL\d*$", re.I), "i2c_scl"),
    (re.compile(r"^SDA\d*$", re.I), "i2c_sda"),
    (re.compile(r"^MOSI$|^SDI$|^MOSI\d*$", re.I), "spi_mosi"),
    (re.compile(r"^MISO$|^SDO$|^MISO\d*$", re.I), "spi_miso"),
    (re.compile(r"^(SCK|SCLK)$|^(SCK|SCLK)\d*$", re.I), "spi_sck"),
    (re.compile(r"^(CS|NSS)$|^(CS|NSS)\d*$", re.I), "spi_cs"),
    (re.compile(r"^(TX|TXD)$|^(TX|TXD)\d*$", re.I), "uart_tx"),
    (re.compile(r"^(RX|RXD)$|^(RX|RXD)\d*$", re.I), "uart_rx"),
    (re.compile(r"LED", re.I), "led"),
    (re.compile(r"^(KEY|BTN|BUTTON)\d*$", re.I), "button"),
    (re.compile(r"^(BUZZ|BEEP|BUZZER)\w*$", re.I), "buzzer"),
    (re.compile(r"^ADC\d*$", re.I), "adc"),
    (re.compile(r"^INT\d*$|_INT\d*$", re.I), "sensor_int"),
]

_ROLE_PRIORITY = {
    "unknown": 0,
    "power": 5,
    "ground": 5,
    "sensor_int": 10,
    "clock": 20,
    "led": 30,
    "button": 30,
    "buzzer": 30,
    "adc": 30,
    "uart_tx": 40,
    "uart_rx": 40,
    "spi_cs": 50,
    "spi_sck": 50,
    "spi_mosi": 50,
    "spi_miso": 50,
    "i2c_scl": 60,
    "i2c_sda": 60,
    "usb_dp": 70,
    "usb_dm": 70,
    "swd": 80,
    "reset": 80,
    "boot": 80,
}


def _clean_net(net: Any) -> str:
    if net is None:
        return ""
    return str(net).strip()


def _net_role_from_name(net: str) -> str:
    if not net:
        return "unknown"
    for pattern, role in _ROLE_PATTERNS:
        if pattern.search(net):
            return role
    return "unknown"


def _is_powerish(net: str) -> bool:
    return bool(net) and (bool(_GROUND_RE.match(net)) or bool(_POWER_SUPPLY_RE.match(net)))


def _norm_part(value: str | None) -> str:
    return (value or "").upper().replace(" ", "")


# ---------------------------------------------------------------------------
# contract construction
# ---------------------------------------------------------------------------


def _component_records(netlist: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for key, raw in (netlist.get("components") or {}).items():
        props = raw.get("props") or {}
        unique = str(props.get("Unique ID") or key)
        page = str(props.get("__pageUuid") or "")
        identity = f"{page}:{unique}" if page else unique
        if identity in seen:
            continue
        seen.add(identity)
        pins: list[dict[str, Any]] = []
        for pin_key, pin in (raw.get("pinInfoMap") or {}).items():
            name = str(pin.get("name") or "")
            number = str(pin.get("number") or pin_key)
            pins.append(
                {
                    "number": number,
                    "name": name,
                    "pin": normalize_pin_name(name),
                    "aliases": pin_aliases(name),
                    "net": _clean_net(pin.get("net")),
                }
            )
        designator = str(props.get("Designator") or "").strip()
        value = str(props.get("Value") or "").strip()
        device = str(props.get("DeviceName") or "").strip()
        part = str(props.get("Manufacturer Part") or "").strip()
        lcsc = str(props.get("Supplier Part") or "").strip()
        records.append(
            {
                "id": unique,
                "designator": designator,
                "value": value,
                "device": device,
                "part": part or device or value,
                "lcsc": lcsc,
                "footprint": str(props.get("FootprintName") or "").strip(),
                "description": str(props.get("Description") or props.get("LCSC Part Name") or "").strip(),
                "pins": pins,
            }
        )
    return records


def _mcu_score(comp: dict[str, Any]) -> tuple[int, str | None]:
    text = " ".join(
        [comp.get("designator", ""), comp.get("value", ""), comp.get("device", ""), comp.get("part", "")]
    )
    db_key, _ = detect_mcu(text)
    score = 0
    if db_key:
        score += 200
    if comp.get("designator", "").upper().startswith("U"):
        score += 20
    pin_count = len(comp.get("pins") or [])
    score += min(pin_count, 80)
    # MCU pins usually look like PA0/PB6/GPIO4 or have names ending in common
    named = sum(1 for p in comp.get("pins") or [] if re.match(r"^(P[A-Z]\d+|GPIO\d+)$", p.get("pin", "")))
    score += min(named, 40)
    return score, db_key


def _pick_mcu(components: list[dict[str, Any]]) -> dict[str, Any] | None:
    candidates = []
    for comp in components:
        score, db_key = _mcu_score(comp)
        if score >= 30:
            candidates.append((score, db_key, comp))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], len(item[2].get("pins") or [])), reverse=True)
    return candidates[0][2]


def _add_role(roles: dict[str, dict[str, Any]], net: str, role: str, source: str, *, priority: int = 0) -> None:
    if not net or role == "unknown":
        return
    prev = roles.get(net)
    rank = priority or _ROLE_PRIORITY.get(role, 1)
    if prev is None or rank > prev["priority"]:
        roles[net] = {"role": role, "source": source, "priority": rank}


def _infer_roles_and_devices(
    components: list[dict[str, Any]], mcu: dict[str, Any] | None
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    roles: dict[str, dict[str, Any]] = {}
    devices: list[dict[str, Any]] = []

    # Pass 1: explicit net names
    all_nets = {p["net"] for c in components for p in c["pins"] if p["net"]}
    for net in all_nets:
        role = _net_role_from_name(net)
        if role != "unknown":
            _add_role(roles, net, role, "net-name")

    # Pass 2: component semantics
    for comp in components:
        if mcu is not None and comp["id"] == mcu["id"]:
            continue
        designator = comp["designator"].upper()
        text = " ".join(
            [designator, comp.get("value", ""), comp.get("device", ""), comp.get("part", ""), comp.get("description", "")]
        ).upper()
        non_power_nets = [p["net"] for p in comp["pins"] if p["net"] and not _is_powerish(p["net"])]

        is_led = "LED" in designator or "发光二极管" in text or re.search(r"\bLED\b", text)
        is_switch = any(t in text for t in ("TS-1088", "轻触开关", "按键", "TSWDIP", "KEY2")) or designator.startswith("SW")
        is_buzzer = any(t in text for t in ("蜂鸣器", "BUZZ", "BEEP", "TMB12A05"))
        is_ht16k33 = "HT16K33" in text
        is_lsm6 = "LSM6DS3" in text
        is_display = any(x in text for x in ("SSD1306", "OLED", "0.96", "液晶", "显示"))
        is_usb = "TYPE-C" in text or "TYPE C" in text or "USB" in text and "连接器" in text
        is_crystal = "晶振" in text or "CRYSTAL" in text or designator.startswith("Y")

        if is_led:
            for net in non_power_nets:
                _add_role(roles, net, "led", f"component:{comp['designator']}", priority=35)

        if is_switch:
            for net in non_power_nets:
                current = roles.get(net, {}).get("role")
                if current in ("reset", "boot"):
                    continue
                _add_role(roles, net, "button", f"component:{comp['designator']}", priority=35)

        if is_buzzer:
            for net in non_power_nets:
                _add_role(roles, net, "buzzer", f"component:{comp['designator']}", priority=35)

        if is_ht16k33:
            pins_by_name = {p["pin"]: p for p in comp["pins"]}
            scl = pins_by_name.get("SCL")
            sda = pins_by_name.get("SDA")
            if scl and scl["net"]:
                _add_role(roles, scl["net"], "i2c_scl", f"component:{comp['designator']}", priority=65)
            if sda and sda["net"]:
                _add_role(roles, sda["net"], "i2c_sda", f"component:{comp['designator']}", priority=65)
            devices.append(
                {
                    "designator": comp["designator"],
                    "part": comp["part"],
                    "type": "led_driver",
                    "interface": "i2c",
                    "bus_hint": _bus_index_from_net(scl["net"] if scl else ""),
                    "address": 0x70,
                    "address_note": "HT16K33 默认 7 位地址 0x70（ADDR 引脚未改）",
                    "pins": {p["pin"]: p["net"] for p in comp["pins"] if p["net"]},
                }
            )

        if is_lsm6:
            pins_by_name = {p["pin"]: p for p in comp["pins"]}
            for pin_name, role in (
                ("SCL", "spi_sck"),
                ("SDx", "spi_miso"),
                ("SDA", "spi_mosi"),
                ("SDO", "spi_miso"),
                ("CS", "spi_cs"),
            ):
                p = pins_by_name.get(pin_name)
                if p and p["net"]:
                    _add_role(roles, p["net"], role, f"component:{comp['designator']}", priority=55)
            # SPI mode when CS is not tied to a power rail
            cs_net = (pins_by_name.get("CS") or {}).get("net", "")
            interface = "spi" if cs_net and not _is_powerish(cs_net) else "i2c"
            devices.append(
                {
                    "designator": comp["designator"],
                    "part": comp["part"],
                    "type": "sensor.imu",
                    "interface": interface,
                    "bus_hint": _bus_prefix_from_net(cs_net) if interface == "spi" else None,
                    "address": (0x6A if interface == "i2c" else None),
                    "address_note": "LSM6DS3TR-C SA0 低电平默认 0x6A；当前为 SPI 模式" if interface == "spi" else "LSM6DS3TR-C 默认 0x6A",
                    "pins": {p["pin"]: p["net"] for p in comp["pins"] if p["net"]},
                }
            )

        if is_display:
            pins_by_name = {p["pin"]: p for p in comp["pins"]}
            for pin_name, role in (
                ("SCL", "i2c_scl"),
                ("SDA", "i2c_sda"),
                ("SCK", "spi_sck"),
                ("MOSI", "spi_mosi"),
                ("CS", "spi_cs"),
                ("RES", "display_reset"),
                ("DC", "display_dc"),
            ):
                p = pins_by_name.get(pin_name)
                if p and p["net"]:
                    _add_role(roles, p["net"], role, f"component:{comp['designator']}", priority=60)
            devices.append(
                {
                    "designator": comp["designator"],
                    "part": comp["part"],
                    "type": "display.oled",
                    "interface": "i2c" if "I2C" in text else "spi",
                    "address": 0x3C if "I2C" in text else None,
                    "address_note": "SSD1306 常见 7 位地址 0x3C",
                    "pins": {p["pin"]: p["net"] for p in comp["pins"] if p["net"]},
                }
            )

        if is_usb:
            for p in comp["pins"]:
                if p["net"]:
                    _add_role(roles, p["net"], _net_role_from_name(p["net"]), f"component:{comp['designator']}", priority=75)

        if is_crystal:
            for net in non_power_nets:
                _add_role(roles, net, "clock", f"component:{comp['designator']}", priority=25)

    # Pass 3: devices with known addresses (generic sensor scan)
    for comp in components:
        if mcu is not None and comp["id"] == mcu["id"]:
            continue
        text = " ".join([comp.get("device", ""), comp.get("part", ""), comp.get("description", "")]).upper()
        known = [
            ("BME280", 0x76, "sensor.env"),
            ("MPU6050", 0x68, "sensor.imu"),
            ("SHT3", 0x44, "sensor.env"),
            ("AHT20", 0x38, "sensor.env"),
            ("SSD1306", 0x3C, "display.oled"),
        ]
        for token, addr, kind in known:
            if token in text and not any(d["designator"] == comp["designator"] for d in devices):
                i2c_nets = [p["net"] for p in comp["pins"] if p["net"] and _net_role_from_name(p["net"]) in ("i2c_scl", "i2c_sda")]
                if i2c_nets:
                    devices.append(
                        {
                            "designator": comp["designator"],
                            "part": comp["part"],
                            "type": kind,
                            "interface": "i2c",
                            "address": addr,
                            "address_note": f"{token} 常见默认地址 0x{addr:02X}",
                            "pins": {p["pin"]: p["net"] for p in comp["pins"] if p["net"]},
                        }
                    )
                break

    return roles, devices


def _bus_index_from_net(net: str) -> str | None:
    m = re.search(r"(\d+)$", net or "")
    return m.group(1) if m else "1"


def _bus_prefix_from_net(net: str) -> str | None:
    if not net:
        return None
    m = re.match(r"^(.*?)_?(SCK|SCL|MOSI|MISO|CS|NSS)\d*$", net, re.I)
    return (m.group(1).strip("_") or "SPI1") if m else "SPI1"


def _infer_buses(
    components: list[dict[str, Any]], roles: dict[str, dict[str, Any]], devices: list[dict[str, Any]], mcu: dict[str, Any] | None
) -> list[dict[str, Any]]:
    buses: dict[str, dict[str, Any]] = {}
    mcu_pin_by_net: dict[str, str] = {}
    if mcu:
        mcu_pin_by_net = {p["net"]: p["pin"] for p in mcu["pins"] if p["net"] and p.get("pin")}

    def set_pin(bus: dict[str, Any], key: str, net: str) -> None:
        if net in mcu_pin_by_net:
            bus[key + "_pin"] = mcu_pin_by_net[net]

    handled_nets: set[str] = set()
    # Prefer device-driven bus grouping: an OLED/sensor knows its own SCL/SDA
    # pair even when the nets are named PB8/PB9 instead of SCL1/SDA1.
    for dev in devices:
        if dev.get("interface") != "i2c":
            continue
        dev_pins = dev.get("pins") or {}
        scl = next((net for net in dev_pins.values() if roles.get(net, {}).get("role") == "i2c_scl"), None)
        sda = next((net for net in dev_pins.values() if roles.get(net, {}).get("role") == "i2c_sda"), None)
        if not (scl and sda):
            continue
        if re.match(r"^(SCL|SDA)\d*$", scl, re.I):
            idx = _bus_index_from_net(scl) or "1"
        else:
            idx = str(1 + len([b for b in buses.values() if b.get("protocol") == "i2c"]))
        bus = buses.setdefault(
            f"i2c:{idx}",
            {"protocol": "i2c", "index": idx, "label": dev.get("designator"), "scl": None, "sda": None, "scl_pin": None, "sda_pin": None, "devices": []},
        )
        bus["scl"], bus["sda"] = scl, sda
        set_pin(bus, "scl", scl)
        set_pin(bus, "sda", sda)
        bus["devices"].append({"designator": dev["designator"], "part": dev["part"], "address": dev.get("address")})
        handled_nets.update([scl, sda])

    for net, info in roles.items():
        role = info["role"]
        if role in ("i2c_scl", "i2c_sda") and net not in handled_nets:
            idx = _bus_index_from_net(net)
            bus = buses.setdefault(
                f"i2c:{idx}",
                {"protocol": "i2c", "index": idx, "scl": None, "sda": None, "scl_pin": None, "sda_pin": None, "devices": []},
            )
            if role == "i2c_scl" and net in mcu_pin_by_net:
                bus["scl"] = net
                set_pin(bus, "scl", net)
            if role == "i2c_sda" and net in mcu_pin_by_net:
                bus["sda"] = net
                set_pin(bus, "sda", net)
        elif role in ("spi_sck", "spi_mosi", "spi_miso", "spi_cs"):
            key = _bus_prefix_from_net(net) or "SPI1"
            bus = buses.setdefault(
                f"spi:{key}",
                {
                    "protocol": "spi",
                    "index": key,
                    "sck": None,
                    "mosi": None,
                    "miso": None,
                    "cs": None,
                    "sck_pin": None,
                    "mosi_pin": None,
                    "miso_pin": None,
                    "cs_pin": None,
                    "devices": [],
                },
            )
            if net in mcu_pin_by_net:
                field = role.replace("spi_", "")
                bus[field] = net
                set_pin(bus, field, net)
        elif role in ("uart_tx", "uart_rx"):
            key = _bus_prefix_from_net(net) or "UART1"
            bus = buses.setdefault(
                f"uart:{key}",
                {"protocol": "uart", "index": key, "tx": None, "rx": None, "tx_pin": None, "rx_pin": None, "devices": []},
            )
            if net in mcu_pin_by_net:
                field = role.replace("uart_", "")
                bus[field] = net
                set_pin(bus, field, net)

    for bus in buses.values():
        for dev in devices:
            dev_nets = set(dev.get("pins", {}).values())
            if bus["protocol"] == "i2c" and (bus.get("scl") in dev_nets or bus.get("sda") in dev_nets):
                if not any(x.get("designator") == dev["designator"] for x in bus["devices"]):
                    bus["devices"].append(
                        {"designator": dev["designator"], "part": dev["part"], "address": dev.get("address")}
                    )
            elif bus["protocol"] == "spi":
                if any(k in dev_nets for k in (bus.get("sck"), bus.get("mosi"), bus.get("miso"), bus.get("cs")) if k):
                    bus["devices"].append({"designator": dev["designator"], "part": dev["part"]})
    return [b for b in buses.values() if b.get("scl") or b.get("sda") or b.get("sck") or b.get("tx") or b.get("tx")]


def _power_rails(components: list[dict[str, Any]], mcu: dict[str, Any] | None) -> list[str]:
    nets: set[str] = set()
    for comp in components:
        for p in comp["pins"]:
            net = p["net"]
            if net and _GROUND_RE.match(net):
                nets.add("GND")
            elif net and _POWER_SUPPLY_RE.match(net):
                nets.add(net.strip())
    if mcu:
        for p in mcu["pins"]:
            net = p["net"]
            if net and _GROUND_RE.match(net):
                nets.add("GND")
            elif net and _POWER_SUPPLY_RE.match(net):
                nets.add(net.strip())
    order = {"GND": 0, "5V": 1, "3V3": 2}
    return sorted(nets, key=lambda n: (order.get(n, 9), n))


def build_contract(
    netlist: dict[str, Any],
    *,
    project_name: str = "",
    project_path: str = "",
    source: str = "lceda-pro netlist",
) -> dict[str, Any]:
    components = _component_records(netlist)
    mcu = _pick_mcu(components)
    roles, devices = _infer_roles_and_devices(components, mcu)
    buses = _infer_buses(components, roles, devices, mcu)

    mcu_info = None
    if mcu is not None:
        db_key, entry = detect_mcu(" ".join([mcu.get("device", ""), mcu.get("part", ""), mcu.get("value", "")]))
        mcu_info = {
            "designator": mcu["designator"],
            "part": mcu.get("part") or mcu.get("device"),
            "device": mcu.get("device"),
            "family": entry.get("family") if entry else family_of(mcu.get("part")),
            "db_key": db_key,
            "package": mcu.get("footprint"),
            "pins": [
                {
                    "number": p["number"],
                    "name": p["name"],
                    "pin": p["pin"],
                    "aliases": p["aliases"],
                    "net": p["net"],
                    "role": roles.get(p["net"], {}).get("role", "unknown") if p["net"] else "unconnected",
                }
                for p in mcu["pins"]
            ],
        }

    net_index: dict[str, list[dict[str, Any]]] = {}
    for comp in components:
        for p in comp["pins"]:
            if not p["net"]:
                continue
            net_index.setdefault(p["net"], []).append(
                {
                    "designator": comp["designator"],
                    "part": comp.get("part", ""),
                    "pin": p["pin"],
                    "pin_number": p["number"],
                    "pin_name": p["name"],
                }
            )

    contract: dict[str, Any] = {
        "schema": SCHEMA,
        "tool": {"name": "boardpact", "version": __version__},
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": {
            "name": project_name or Path(project_path).stem,
            "path": str(project_path),
            "source": source,
        },
        "mcu": mcu_info,
        "components": components,
        "nets": net_index,
        "roles": {net: info["role"] for net, info in sorted(roles.items())},
        "role_sources": {net: info["source"] for net, info in sorted(roles.items())},
        "buses": buses,
        "devices": devices,
        "power_rails": _power_rails(components, mcu),
        "stats": {
            "components": len([c for c in components if c["designator"]]),
            "components_total": len(components),
            "nets": len(net_index),
            "mcu_pins": len(mcu_info["pins"]) if mcu_info else 0,
        },
    }
    contract["hash"] = contract_hash(contract)
    return contract


def contract_hash(contract: dict[str, Any]) -> str:
    clone = json.loads(json.dumps(contract, ensure_ascii=False, sort_keys=True))
    clone.pop("hash", None)
    clone.pop("generated_at", None)
    payload = json.dumps(clone, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()[:16]


def load_contract(path: str | Path) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as fh:
        contract = json.load(fh)
    if contract.get("schema") != SCHEMA:
        raise ValueError(f"不支持的契约格式：{contract.get('schema')!r}（期望 {SCHEMA}）")
    return contract


def save_contract(contract: dict[str, Any], path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def mcu_pin_lookup(contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    mcu = contract.get("mcu") or {}
    lookup: dict[str, dict[str, Any]] = {}
    for pin in mcu.get("pins") or []:
        for key in [pin.get("pin", ""), *(pin.get("aliases") or [])]:
            if key:
                lookup[key.upper()] = pin
    return lookup


def describe_contract(contract: dict[str, Any]) -> str:
    mcu = contract.get("mcu") or {}
    stats = contract.get("stats") or {}
    lines = [
        f"工程: {contract.get('project', {}).get('name', '?')}",
        f"MCU: {mcu.get('part', '未识别')} ({mcu.get('designator', '?')})" if mcu else "MCU: 未识别",
        f"器件: {stats.get('components', 0)}  网络: {stats.get('nets', 0)}  MCU 引脚: {stats.get('mcu_pins', 0)}",
        f"总线: {len(contract.get('buses') or [])}  外设: {len(contract.get('devices') or [])}",
        f"电源: {', '.join(contract.get('power_rails') or []) or '-'}",
    ]
    return "\n".join(lines)
