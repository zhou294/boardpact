"""Deterministic rule engine for the board contract vs. firmware scan."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any

from .contract import mcu_pin_lookup
from .firmware import FirmwareScan, PinUse, scan_firmware
from .mcu_db import rules_for

_SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}

_ROLE_LABEL = {
    "led": "LED 控制",
    "button": "按键输入",
    "buzzer": "蜂鸣器",
    "i2c_sda": "I2C SDA",
    "i2c_scl": "I2C SCL",
    "spi_mosi": "SPI MOSI",
    "spi_miso": "SPI MISO",
    "spi_sck": "SPI SCK",
    "spi_cs": "SPI CS",
    "uart_tx": "UART TX",
    "uart_rx": "UART RX",
    "usb_dp": "USB D+",
    "usb_dm": "USB D-",
    "swd": "SWD 调试",
    "reset": "复位",
    "boot": "启动配置",
    "sensor_int": "传感器中断",
    "clock": "时钟",
    "adc": "ADC 采样",
    "power": "电源",
    "ground": "地",
    "display_reset": "显示复位",
    "display_dc": "显示 DC",
    "generic": "通用 GPIO",
    "unknown": "未分类",
}

# Roles that are semantically compatible with each other.
_COMPATIBLE = {
    "led": {"led"},
    "button": {"button"},
    "buzzer": {"buzzer"},
    "i2c_sda": {"i2c_sda"},
    "i2c_scl": {"i2c_scl"},
    "spi_mosi": {"spi_mosi"},
    "spi_miso": {"spi_miso"},
    "spi_sck": {"spi_sck"},
    "spi_cs": {"spi_cs"},
    "uart_tx": {"uart_tx"},
    "uart_rx": {"uart_rx"},
    "usb_dp": {"usb_dp"},
    "usb_dm": {"usb_dm"},
    "swd": {"swd"},
    "reset": {"reset"},
    "boot": {"boot"},
    "sensor_int": {"sensor_int"},
    "clock": {"clock"},
    "adc": {"adc"},
}


def role_label(role: str) -> str:
    return _ROLE_LABEL.get(role, role)


def _role_candidates(contract: dict[str, Any], role: str, limit: int = 4) -> list[str]:
    if role in ("unknown", "generic", ""):
        return []
    roles = contract.get("roles") or {}
    out: list[str] = []
    for pin in (contract.get("mcu") or {}).get("pins") or []:
        net = pin.get("net") or ""
        if net and roles.get(net) == role:
            out.append(f"{pin.get('pin')}({net})")
        if len(out) >= limit:
            break
    return out


@dataclass
class Finding:
    rule: str
    severity: str
    title: str
    message: str
    suggestion: str = ""
    pin: str = ""
    net: str = ""
    file: str = ""
    line: int = 0
    evidence: str = ""
    id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "rule": self.rule,
            "severity": self.severity,
            "title": self.title,
            "message": self.message,
            "suggestion": self.suggestion,
            "pin": self.pin,
            "net": self.net,
            "file": self.file,
            "line": self.line,
            "evidence": self.evidence,
        }


@dataclass
class AuditResult:
    findings: list[Finding] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    def add(self, finding: Finding) -> None:
        self.findings.append(finding)

    def finish(self) -> "AuditResult":
        self.findings.sort(key=lambda f: (_SEVERITY_ORDER.get(f.severity, 9), f.file, f.line, f.rule))
        deduped: list[Finding] = []
        seen: set[tuple[str, str, str]] = set()
        for finding in self.findings:
            key = (finding.rule, finding.pin.upper(), finding.file)
            if finding.pin and key in seen:
                continue
            seen.add(key)
            deduped.append(finding)
        self.findings = deduped
        for idx, finding in enumerate(self.findings, 1):
            finding.id = f"BP-{idx:04d}"
        counts = {"error": 0, "warning": 0, "info": 0}
        for finding in self.findings:
            counts[finding.severity] = counts.get(finding.severity, 0) + 1
        self.stats.update(counts)
        self.stats["total"] = len(self.findings)
        return self

    @property
    def has_errors(self) -> bool:
        return any(f.severity == "error" for f in self.findings)


# ---------------------------------------------------------------------------
# contract-level checks
# ---------------------------------------------------------------------------


def _parse_resistance(value: str) -> float | None:
    text = (value or "").strip().replace("Ω", "").replace("ohm", "").replace("R", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kKmM]?)", text)
    if not m:
        return None
    number = float(m.group(1))
    multiplier = {"": 1, "k": 1e3, "K": 1e3, "m": 1e-3, "M": 1e6}.get(m.group(2), 1)
    return number * multiplier


def _check_contract(contract: dict[str, Any], result: AuditResult) -> None:
    mcu = contract.get("mcu")
    if not mcu:
        result.add(
            Finding(
                rule="MCU_NOT_IDENTIFIED",
                severity="warning",
                title="未能从原理图识别 MCU",
                message="契约中没有识别到 MCU，与引脚相关的规则将降级为仅做网络检查。",
                suggestion="在原理图中确认 MCU 的 Value / Manufacturer Part 字段，或使用 --mcu 手工指定。",
            )
        )
        return

    pins = mcu.get("pins") or []
    lookup = mcu_pin_lookup(contract)
    missing_power = [p for p in pins if p.get("role") in ("power", "ground") and not p.get("net")]
    if missing_power:
        result.add(
            Finding(
                rule="MCU_POWER_UNCONNECTED",
                severity="warning",
                title="MCU 存在未连接的电源/地引脚",
                message="以下引脚未连接到电源或地网络：" + ", ".join(p["name"] for p in missing_power[:8]) + ("..." if len(missing_power) > 8 else ""),
                suggestion="检查电源网络和去耦电容，确认这些引脚是否真的悬空。",
                pin=missing_power[0].get("pin", ""),
                evidence="MCU pin table",
            )
        )

    # I2C address conflicts on the same bus
    for bus in contract.get("buses") or []:
        if bus.get("protocol") != "i2c":
            continue
        seen: dict[int, str] = {}
        for dev in bus.get("devices") or []:
            addr = dev.get("address")
            if addr is None:
                continue
            if addr in seen:
                result.add(
                    Finding(
                        rule="I2C_ADDRESS_CONFLICT",
                        severity="error",
                        title="同一 I2C 总线上存在地址冲突",
                        message=f"总线 {bus.get('index')} 上 {seen[addr]} 与 {dev.get('designator')} 都使用地址 0x{addr:02X}。",
                        suggestion="检查器件的 ADDR 引脚接法，或改到另一条 I2C 总线。",
                        net=bus.get("scl") or "",
                        evidence="contract bus table",
                    )
                )
            else:
                seen[addr] = str(dev.get("designator") or "?")

    # I2C pull-ups
    resistors = []
    for comp in contract.get("components") or []:
        if str(comp.get("designator", "")).upper().startswith("R"):
            value = _parse_resistance(comp.get("value", ""))
            if value is not None:
                resistors.append((comp, value))
    power_nets = set(contract.get("power_rails") or [])
    for bus in contract.get("buses") or []:
        if bus.get("protocol") != "i2c":
            continue
        for signal in ("scl", "sda"):
            net = bus.get(signal)
            if not net:
                continue
            has_pullup = False
            for comp, value in resistors:
                if value > 100_000:
                    continue
                pin_nets = [p.get("net") for p in comp.get("pins") or []]
                if net in pin_nets and any(p in power_nets or p.startswith("3V3") or p.startswith("5V") for p in pin_nets if p):
                    has_pullup = True
                    break
            if not has_pullup:
                result.add(
                    Finding(
                        rule="I2C_PULLUP_MISSING",
                        severity="warning",
                        title="I2C 总线可能缺少上拉电阻",
                        message=f"网络 {net} 上未找到连接到电源的上拉电阻。",
                        suggestion="I2C 需要在 SDA/SCL 上各接一只上拉电阻（常见 2.2k~10k）。",
                        net=net,
                        evidence="contract resistor scan",
                    )
                )

    # MCU pin role sanity: duplicate pin names / nets
    seen_pins: dict[str, str] = {}
    for pin in pins:
        key = pin.get("pin") or ""
        if key and key in seen_pins and pin.get("name") != seen_pins[key]:
            result.add(
                Finding(
                    rule="MCU_PIN_DUPLICATE",
                    severity="warning",
                    title="MCU 引脚名重复",
                    message=f"引脚名 {key} 出现了多次（{seen_pins[key]} / {pin.get('name')}）。",
                    suggestion="检查 symbol 引脚命名是否重复。",
                    pin=key,
                    evidence="MCU pin table",
                )
            )
        seen_pins[key] = pin.get("name", "")


# ---------------------------------------------------------------------------
# firmware checks
# ---------------------------------------------------------------------------


def _check_pin_use(
    use: PinUse,
    contract: dict[str, Any],
    lookup: dict[str, dict[str, Any]],
    roles: dict[str, str],
    family_rules: dict[str, Any],
    scan: FirmwareScan,
    result: AuditResult,
) -> None:
    pin = use.pin.upper()
    if pin.startswith(("NUM", "PIN")):
        return
    rec = lookup.get(pin)
    if rec is None:
        # ESP32 numeric pins in a port-based project etc.
        close = difflib.get_close_matches(pin, list(lookup.keys()), n=3, cutoff=0.6)
        hint = f" 是否想写 {', '.join(close)}？" if close else ""
        result.add(
            Finding(
                rule="PIN_NOT_ON_MCU",
                severity="error",
                title="固件使用了 MCU 上不存在的引脚",
                message=f"引脚 {pin} 不在 {contract.get('mcu', {}).get('part', 'MCU')} 的引脚表中。{hint}",
                suggestion="对照 board contract 的 MCU 引脚表修改宏定义；不要凭记忆写引脚号。",
                pin=use.pin,
                file=use.file,
                line=use.line,
                evidence=use.evidence,
            )
        )
        return

    net = rec.get("net", "")
    net_role = roles.get(net, "unknown") if net else "unconnected"

    if not net:
        result.add(
            Finding(
                rule="PIN_UNCONNECTED",
                severity="error" if use.used else "warning",
                title="固件操作了原理图上悬空的引脚",
                message=f"{pin} 在原理图中没有连接任何网络。",
                suggestion=(
                    "确认该引脚是否真的未使用；若只是预留测试点，请改为 NC 并在固件中删除对应操作。"
                    + (" 契约中同用途引脚：" + "、".join(_role_candidates(contract, use.role)) + "。" if _role_candidates(contract, use.role) else "")
                ),
                pin=use.pin,
                net="",
                file=use.file,
                line=use.line,
                evidence=use.evidence,
            )
        )

    role = use.role
    reserved = {k.upper(): v for k, v in (family_rules.get("reserved") or {}).items()}
    strapping = {k.upper(): v for k, v in (family_rules.get("strapping") or {}).items()}
    input_only = {x.upper() for x in family_rules.get("input_only") or []}
    flash_pins = {x.upper() for x in family_rules.get("flash") or []}
    adc2 = {x.upper() for x in family_rules.get("adc2") or []}
    suppress_role_mismatch = pin in reserved and role not in ("swd", "boot", "reset")

    if role not in ("unknown", "generic", "") and net_role not in ("unknown", "unconnected", ""):
        allowed = _COMPATIBLE.get(role)
        if allowed and net_role not in allowed:
            # Power/ground are special: driving them is always an error.
            if net_role in ("power", "ground"):
                result.add(
                    Finding(
                        rule="POWER_PIN_DRIVEN",
                        severity="error",
                        title="固件把电源/地引脚当成普通 GPIO",
                        message=f"{pin} 连接的是 {net}（{role_label(net_role)}），但固件将其当作 {role_label(role)} 使用。",
                        suggestion="电源/地网络不能由 GPIO 驱动，检查宏定义与原理图。",
                        pin=use.pin,
                        net=net,
                        file=use.file,
                        line=use.line,
                        evidence=use.evidence,
                    )
                )
            elif not suppress_role_mismatch:
                result.add(
                    Finding(
                        rule="PIN_ROLE_MISMATCH",
                        severity="error",
                        title="固件引脚用途与原理图网络不一致",
                        message=f"{pin} 在原理图中连接 {net}（推断为 {role_label(net_role)}），但固件把它当作 {role_label(role)} 使用。",
                        suggestion=f"检查 {use.file} 中的宏定义/调用；以原理图网络 {net} 为准，或确认原理图是否改版。",
                        pin=use.pin,
                        net=net,
                        file=use.file,
                        line=use.line,
                        evidence=use.evidence,
                    )
                )

    # MCU family electrical rules
    if pin in reserved and pin not in flash_pins and role not in ("swd", "boot", "reset"):
        result.add(
            Finding(
                rule="PIN_RESERVED",
                severity="error",
                title="固件使用了 MCU 专用/调试引脚",
                message=f"{pin}：{reserved[pin]}；固件将其用作 {role_label(role) if role != 'unknown' else '普通 GPIO'}。",
                suggestion="专用引脚不应由应用固件驱动；如确需复用，必须先确认启动/调试影响。",
                pin=use.pin,
                file=use.file,
                line=use.line,
                evidence=use.evidence,
            )
        )

    if pin in strapping and (use.direction == "output" or role in ("led", "buzzer")):
        result.add(
            Finding(
                rule="PIN_STRAPPING",
                severity="warning",
                title="固件驱动了启动配置（Strapping）引脚",
                message=f"{pin}：{strapping[pin]}；固件将其作为输出使用，可能影响上电启动。",
                suggestion="上电时保持该引脚为高阻/正确电平；确认外部上下拉和启动模式。",
                pin=use.pin,
                file=use.file,
                line=use.line,
                evidence=use.evidence,
            )
        )

    if pin in flash_pins and role not in ("swd",):
        result.add(
            Finding(
                rule="PIN_FLASH",
                severity="error",
                title="固件使用了 Flash/PSRAM 专用引脚",
                message=f"{pin} 属于 SPI Flash/PSRAM 引脚，不能作普通 GPIO。",
                suggestion="更换到普通 GPIO；若模组使用了 Octal PSRAM，需按具体模组核对可用引脚。",
                pin=use.pin,
                file=use.file,
                line=use.line,
                evidence=use.evidence,
            )
        )

    if pin in input_only and (use.direction == "output" or role in ("led", "buzzer")):
        result.add(
            Finding(
                rule="PIN_INPUT_ONLY",
                severity="error",
                title="固件把仅输入引脚当作输出",
                message=f"{pin} 是仅输入引脚，不能输出驱动。",
                suggestion="改用可输出的 GPIO；仅输入脚适合按键/ADC 等输入用途。",
                pin=use.pin,
                file=use.file,
                line=use.line,
                evidence=use.evidence,
            )
        )

    if pin in adc2 and scan.wifi_enabled and (role == "adc" or "ADC" in use.evidence.upper()):
        result.add(
            Finding(
                rule="ADC2_WIFI_CONFLICT",
                severity="warning",
                title="Wi-Fi 开启时 ADC2 引脚不可用",
                message=f"{pin} 属于 ADC2，ESP32 在 Wi-Fi 工作时 ADC2 不可用。",
                suggestion="改用 ADC1 引脚，或在 Wi-Fi 关闭后再采样。",
                pin=use.pin,
                file=use.file,
                line=use.line,
                evidence=use.evidence,
            )
        )


def _check_buses(scan: FirmwareScan, contract: dict[str, Any], result: AuditResult) -> None:
    contract_i2c = [b for b in contract.get("buses") or [] if b.get("protocol") == "i2c"]
    for bus in scan.buses:
        if bus.protocol != "i2c" or not (bus.sda and bus.scl):
            continue
        sda, scl = bus.sda.upper(), bus.scl.upper()
        exact = [
            b
            for b in contract_i2c
            if (b.get("sda_pin") or "").upper() == sda and (b.get("scl_pin") or "").upper() == scl
        ]
        if exact:
            continue
        expected = []
        for b in contract_i2c:
            expected.append(
                f"{b.get('index')}: SDA={b.get('sda_pin') or b.get('sda')} SCL={b.get('scl_pin') or b.get('scl')}"
            )
        result.add(
            Finding(
                rule="BUS_PIN_MISMATCH",
                severity="error",
                title="固件 I2C 引脚与原理图不一致",
                message=(
                    f"固件使用 SDA={sda}, SCL={scl}；原理图中的 I2C 总线为："
                    + ("；".join(expected) if expected else "（未识别到 I2C 总线）")
                ),
                suggestion="按原理图修正 I2C 初始化引脚；注意别把不同总线号混用。",
                pin=f"{sda}/{scl}",
                file=bus.file,
                line=bus.line,
                evidence=bus.evidence,
            )
        )


def _check_addresses(scan: FirmwareScan, contract: dict[str, Any], result: AuditResult) -> None:
    i2c_devices = []
    for bus in contract.get("buses") or []:
        if bus.get("protocol") != "i2c":
            continue
        for dev in bus.get("devices") or []:
            if dev.get("address") is not None:
                i2c_devices.append((bus.get("index"), dev))
    if not scan.addresses:
        return
    if not i2c_devices:
        result.add(
            Finding(
                rule="I2C_DEVICE_NOT_FOUND",
                severity="info",
                title="固件使用了 I2C 地址，但原理图中未识别到 I2C 器件",
                message="可能是器件型号不在内置知识库中；请手工核对从机地址。",
                suggestion="确认原理图中的 I2C 器件与地址。",
                file=scan.addresses[0].file,
                line=scan.addresses[0].line,
                evidence=scan.addresses[0].evidence,
            )
        )
        return
    known = {int(dev["address"]) for _, dev in i2c_devices if dev.get("address") is not None}
    seen_addresses: set[int] = set()
    for use in scan.addresses:
        if use.address in seen_addresses:
            continue
        seen_addresses.add(use.address)
        if use.address in known:
            continue
        expected = "、".join(
            f"{dev.get('designator')}({dev.get('part') or ''}) 0x{int(dev.get('address')):02X}"
            for _, dev in i2c_devices
        )
        result.add(
            Finding(
                rule="I2C_ADDR_MISMATCH",
                severity="error",
                title="固件 I2C 从机地址与原理图器件不符",
                message=f"固件使用 0x{use.address:02X}，但原理图中的 I2C 器件地址为：{expected}。",
                suggestion="核对器件 ADDR/SA0 引脚接法与驱动中的地址；注意 7 位/8 位地址写法。",
                pin="",
                net="",
                file=use.file,
                line=use.line,
                evidence=use.evidence,
            )
        )


def _check_pin_conflicts(scan: FirmwareScan, result: AuditResult) -> None:
    by_pin: dict[str, list[PinUse]] = {}
    for use in scan.pins:
        if use.role in ("unknown", "generic", ""):
            continue
        by_pin.setdefault(use.pin.upper(), []).append(use)
    for pin, uses in by_pin.items():
        roles = {u.role for u in uses}
        if len(roles) > 1:
            detail = "；".join(f"{role_label(u.role)} @ {u.file}:{u.line}" for u in uses)
            result.add(
                Finding(
                    rule="PIN_ROLE_CONFLICT",
                    severity="error",
                    title="同一引脚在固件中被赋予多个用途",
                    message=f"{pin} 同时被用作：" + detail,
                    suggestion="合并重复宏定义，确保一个物理引脚只有一种用途。",
                    pin=pin,
                    file=uses[0].file,
                    line=uses[0].line,
                    evidence="; ".join(u.evidence for u in uses[:3]),
                )
            )


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------


def audit(
    contract: dict[str, Any],
    firmware_dir: str | None = None,
    *,
    scan: FirmwareScan | None = None,
) -> tuple[AuditResult, FirmwareScan | None]:
    result = AuditResult()
    _check_contract(contract, result)

    mcu = contract.get("mcu") or {}
    family_rules = rules_for(mcu.get("family") or "generic")
    lookup = mcu_pin_lookup(contract)
    roles = contract.get("roles") or {}

    if firmware_dir:
        if scan is None:
            scan = scan_firmware(firmware_dir, family=mcu.get("family") or "generic")
        for use in scan.pins:
            _check_pin_use(use, contract, lookup, roles, family_rules, scan, result)
        _check_buses(scan, contract, result)
        _check_addresses(scan, contract, result)
        _check_pin_conflicts(scan, result)

    result.finish()
    if scan is not None:
        result.stats["firmware_files"] = scan.files_scanned
        result.stats["firmware_pins"] = len(scan.pins)
        result.stats["firmware_addresses"] = len(scan.addresses)
        result.stats["firmware_buses"] = len(scan.buses)
    return result, scan
