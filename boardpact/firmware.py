"""Firmware source scanner.

BoardPact does not compile or generate the firmware.  It extracts *hardware
resource facts* from C/C++/Arduino/ESP-IDF/STM32-style sources:

* GPIO pin references (macros and direct API calls)
* I²C device addresses
* I²C/SPI/UART bus pairings
* configuration switches that change pin semantics (Wi-Fi, PSRAM, ...)

The result is intentionally explainable: every fact carries a file, a line and
the original evidence string.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

SOURCE_EXTS = {".c", ".h", ".cpp", ".hpp", ".cc", ".hh", ".ino"}
CONFIG_FILES = {"platformio.ini", "sdkconfig", "sdkconfig.defaults", "prj.conf", "Kconfig"}
DEVICE_CONFIG_EXTS = {".ioc"}
IGNORE_DIRS = {
    ".git",
    ".svn",
    ".hg",
    ".pio",
    ".vscode",
    ".idea",
    "build",
    "dist",
    "out",
    "node_modules",
    "managed_components",
    "third_party",
    "third-party",
    "vendor",
    "external",
    "libraries",
    "cmsis",
    "stm32f10x_fwlib",
    "firmware_lib",
    "hal_driver",
    "drivers",
    "middlewares",
    "startup",
}


@dataclass
class PinUse:
    pin: str
    role: str = "unknown"
    direction: str | None = None
    file: str = ""
    line: int = 0
    evidence: str = ""
    used: bool = True
    source: str = "macro"

    def key(self) -> tuple[str, str, str, int]:
        return (self.pin.upper(), self.role, self.file, self.line)


@dataclass
class AddressUse:
    address: int
    bus: str | None = None
    role: str = "unknown"
    file: str = ""
    line: int = 0
    evidence: str = ""

    def key(self) -> tuple[int, str, str, int]:
        return (self.address, self.bus or "", self.file, self.line)


@dataclass
class BusUse:
    protocol: str
    sda: str | None = None
    scl: str | None = None
    mosi: str | None = None
    miso: str | None = None
    sck: str | None = None
    cs: str | None = None
    tx: str | None = None
    rx: str | None = None
    file: str = ""
    line: int = 0
    evidence: str = ""


@dataclass
class FirmwareScan:
    root: str
    files_scanned: int = 0
    pins: list[PinUse] = field(default_factory=list)
    addresses: list[AddressUse] = field(default_factory=list)
    buses: list[BusUse] = field(default_factory=list)
    config: dict[str, str] = field(default_factory=dict)
    platformio: dict[str, str] = field(default_factory=dict)

    @property
    def wifi_enabled(self) -> bool:
        return any(
            self.config.get(k, "").lower() in ("y", "1", "true")
            for k in ("CONFIG_ESP_WIFI_ENABLED", "CONFIG_WIFI_ENABLED", "CONFIG_WIFI")
        )

    @property
    def psram_enabled(self) -> bool:
        return any(
            self.config.get(k, "").lower() in ("y", "1", "true")
            for k in ("CONFIG_SPIRAM", "CONFIG_ESP32S3_SPIRAM_SUPPORT")
        )


# ---------------------------------------------------------------------------
# small parsing helpers
# ---------------------------------------------------------------------------

_MACRO_RE = re.compile(r"^\s*#\s*define\s+([A-Za-z_]\w*)\s*(.*)$")
_COMMENT_RE = re.compile(r"//.*$")
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)

_ROLE_TOKEN_MAP = [
    ("SWDIO", "swd"),
    ("SWCLK", "swd"),
    ("SDA", "i2c_sda"),
    ("SCL", "i2c_scl"),
    ("MOSI", "spi_mosi"),
    ("MISO", "spi_miso"),
    ("SCLK", "spi_sck"),
    ("SCK", "spi_sck"),
    ("NSS", "spi_cs"),
    ("CS", "spi_cs"),
    ("TXD", "uart_tx"),
    ("RXD", "uart_rx"),
    ("TX", "uart_tx"),
    ("RX", "uart_rx"),
    ("USB_DP", "usb_dp"),
    ("USBDP", "usb_dp"),
    ("USB_DM", "usb_dm"),
    ("USBDM", "usb_dm"),
    ("LED", "led"),
    ("KEY", "button"),
    ("BTN", "button"),
    ("BUTTON", "button"),
    ("BUZZ", "buzzer"),
    ("BEEP", "buzzer"),
    ("BOOT", "boot"),
    ("NRST", "reset"),
    ("RESET", "reset"),
    ("ADC", "adc"),
    ("INT", "sensor_int"),
]


def role_from_name(name: str) -> str:
    upper = re.sub(r"[^A-Z0-9_]", "_", name.upper())
    # Exact / whole-token matches first, longest token first
    tokens = [t for t in re.split(r"_+", upper) if t]
    for token, role in _ROLE_TOKEN_MAP:
        if token in tokens:
            return role
    # Substring fallback for common concatenated styles (LED1, I2C0_SDA, ...)
    for token, role in _ROLE_TOKEN_MAP:
        if len(token) >= 3 and token in upper:
            return role
    return "unknown"


def direction_from_name(name: str) -> str | None:
    upper = name.upper()
    if re.search(r"(^|_)(OUT|OUTPUT)(_|$)", upper):
        return "output"
    if re.search(r"(^|_)(IN|INPUT)(_|$)", upper):
        return "input"
    return None


def _strip_comments(text: str) -> str:
    text = _BLOCK_COMMENT_RE.sub("", text)
    return _COMMENT_RE.sub("", text)


def _parse_int(text: str) -> int | None:
    text = text.strip().strip("()")
    text = re.sub(r"\(\s*(?:u?int\d+_t|unsigned\s+\w+|int|long|uint32_t|uint16_t|uint8_t)\s*\)", "", text, flags=re.I)
    text = text.strip().strip("()")
    text = re.sub(r"(?i)(ULL|UL|U|L)$", "", text.strip())
    try:
        if text.lower().startswith("0x"):
            return int(text, 16)
        if re.fullmatch(r"\d+", text):
            return int(text, 10)
    except ValueError:
        return None
    return None


def _parse_gpio_value(text: str) -> tuple[str, int] | None:
    """Return ('gpio', n) or ('portpin', n) from a macro value."""
    text = text.strip().strip("()")
    m = re.search(r"\bGPIO_NUM_(\d+)\b", text)
    if m:
        return ("gpio", int(m.group(1)))
    m = re.search(r"\bGPIO_(?:PIN|Pin)_(\d+)\b", text)
    if m:
        return ("portpin", int(m.group(1)))
    m = re.search(r"\bGPIO(\d+)\b", text)
    if m:
        return ("gpio", int(m.group(1)))
    m = re.search(r"1\s*(?:ULL|UL|U|L)?\s*<<\s*(\d+)", text)
    if m:
        return ("gpio", int(m.group(1)))
    return None


_PORT_RE = re.compile(r"\bGPIO([A-K])\b")


def _parse_port(text: str) -> str | None:
    m = _PORT_RE.search(text)
    if m:
        return "P" + m.group(1).upper()
    return None


def _join_port_pin(port: str, number: int) -> str:
    return f"{port}{number}"


# ---------------------------------------------------------------------------
# scanner
# ---------------------------------------------------------------------------


class FirmwareScanner:
    def __init__(self, root: str | Path, *, family: str = "generic"):
        self.root = Path(root)
        self.family = family
        self.macros: dict[str, dict[str, Any]] = {}
        self.texts: list[tuple[str, str]] = []  # (relative path, text)
        self.scan = FirmwareScan(root=str(self.root))

    # -- file walking ------------------------------------------------------
    def _iter_files(self) -> Iterable[Path]:
        for path in self.root.rglob("*"):
            if not path.is_file():
                continue
            rel_parts = set(p.lower() for p in path.relative_to(self.root).parts[:-1])
            if rel_parts & IGNORE_DIRS:
                continue
            if path.name in CONFIG_FILES or path.suffix.lower() in SOURCE_EXTS or path.suffix.lower() in DEVICE_CONFIG_EXTS:
                try:
                    if path.stat().st_size > 4 * 1024 * 1024:
                        continue
                except OSError:
                    continue
                yield path

    # -- config ------------------------------------------------------------
    def _read_config(self, path: Path, rel: str) -> None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        if path.name.startswith("sdkconfig") or path.name == "prj.conf":
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                self.scan.config[key.strip()] = value.strip()
        elif path.name == "platformio.ini":
            section = ""
            for line in text.splitlines():
                line = line.strip()
                if not line or line.startswith("#") or line.startswith(";"):
                    continue
                if line.startswith("["):
                    section = line.strip("[]")
                    continue
                if "=" in line:
                    key, value = line.split("=", 1)
                    self.scan.platformio[f"{section}.{key.strip()}" if section else key.strip()] = value.strip()

    # -- STM32CubeMX .ioc --------------------------------------------------
    def _read_ioc(self, path: Path, rel: str) -> None:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        for lineno, line in enumerate(text.splitlines(), 1):
            m = re.match(r"^(P[A-K]\d+)\.Signal=(.+)$", line.strip())
            if not m:
                continue
            pin, signal = m.group(1), m.group(2).strip()
            role = role_from_name(signal)
            direction = None
            if "GPIO_Output" in signal:
                direction = "output"
            elif "GPIO_Input" in signal:
                direction = "input"
            if role == "unknown" and "GPIO" not in signal:
                continue
            self.scan.pins.append(
                PinUse(pin=pin, role=role, direction=direction, file=rel, line=lineno,
                       evidence=line.strip(), source="stm32cubemx")
            )

    # -- macros ------------------------------------------------------------
    def _collect_macros(self, rel: str, text: str) -> None:
        for lineno, raw in enumerate(text.splitlines(), 1):
            line = _BLOCK_COMMENT_RE.sub("", raw)
            line = _COMMENT_RE.sub("", line)
            m = _MACRO_RE.match(line)
            if not m:
                continue
            name, value = m.group(1), m.group(2).strip()
            # Function-like macro: #define FOO(x) ...
            if value.startswith("(") and ")" in value and not value.startswith("(("):
                continue
            self.macros[name] = {"name": name, "value": value, "file": rel, "line": lineno, "raw": raw.strip()}

    def _resolve_macro_value(self, name: str, seen: set[str] | None = None) -> str | None:
        seen = seen or set()
        if name in seen or name not in self.macros:
            return None
        seen.add(name)
        value = self.macros[name]["value"]
        # Direct numeric / GPIO expression
        if _parse_gpio_value(value) or _parse_int(value) is not None:
            return value
        # Macro reference
        token = re.fullmatch(r"[A-Za-z_]\w*", value.strip().strip("()"))
        if token and token.group(0) in self.macros:
            return self._resolve_macro_value(token.group(0), seen)
        return value

    def _find_port_for(self, macro_name: str) -> str | None:
        candidates: list[str] = []
        base = re.sub(r"(_PIN|_Pin|_GPIO|_GPIO_PIN|_GPIO_Pin)$", "", macro_name)
        if base != macro_name:
            candidates.extend(
                [
                    f"{base}_PORT",
                    f"{base}_Port",
                    f"{base}_GPIO_Port",
                    f"{base}_GPIO_PORT",
                    f"{base}_GPIO",
                ]
            )
        # Exact known CubeMX style: LED_Pin -> LED_GPIO_Port
        if macro_name.endswith("_Pin"):
            candidates.append(macro_name[:-4] + "_GPIO_Port")
        for candidate in candidates:
            if candidate in self.macros:
                port = _parse_port(self.macros[candidate]["value"])
                if port:
                    return port
        return None

    def _macro_pin_uses(self) -> None:
        for name, macro in self.macros.items():
            role = role_from_name(name)
            value = self._resolve_macro_value(name)
            if value is None:
                continue
            parsed = _parse_gpio_value(value)
            pin: str | None = None
            if parsed:
                kind, number = parsed
                if kind == "gpio":
                    pin = f"GPIO{number}"
                elif kind == "portpin":
                    port = self._find_port_for(name)
                    if port:
                        pin = _join_port_pin(port, number)
            else:
                number = _parse_int(value)
                if number is not None and number <= 127:
                    if self.family.startswith("esp32"):
                        pin = f"GPIO{number}"
                    elif role not in ("unknown",) and re.search(r"(PIN|GPIO)", name.upper()):
                        # numeric macro in a port-based project: ambiguous, keep as NUM
                        pin = f"NUM{number}"
            if not pin:
                continue
            # Mark as used if the macro appears somewhere other than its definition.
            occurrences = sum(text.count(name) for _, text in self.texts)
            used = occurrences > 1
            self.scan.pins.append(
                PinUse(
                    pin=pin,
                    role=role,
                    direction=direction_from_name(name),
                    file=macro["file"],
                    line=macro["line"],
                    evidence=macro["raw"],
                    used=used,
                    source="macro",
                )
            )

    # -- direct API calls --------------------------------------------------
    def _resolve_arg(self, arg: str, *, port: str | None = None, esp_numeric: bool | None = None) -> str | None:
        arg = arg.strip().strip("()")
        # Remove casts
        arg = re.sub(r"\(\s*(?:u?int\d+_t|unsigned\s+\w+|int|long|uint32_t|uint16_t|uint8_t)\s*\)", "", arg, flags=re.I).strip()
        parsed = _parse_gpio_value(arg)
        if parsed:
            kind, number = parsed
            if kind == "gpio":
                return f"GPIO{number}"
            if kind == "portpin":
                if port:
                    return _join_port_pin(port, number)
                return f"PIN{number}"
        number = _parse_int(arg)
        if number is not None:
            if esp_numeric is None:
                esp_numeric = self.family.startswith("esp32")
            if esp_numeric and 0 <= number <= 127:
                return f"GPIO{number}"
            return f"NUM{number}"
        token = re.fullmatch(r"[A-Za-z_]\w*", arg)
        if token:
            macro_name = token.group(0)
            value = self._resolve_macro_value(macro_name)
            if value is None:
                return None
            parsed = _parse_gpio_value(value)
            if parsed:
                kind, num = parsed
                if kind == "gpio":
                    return f"GPIO{num}"
                if kind == "portpin":
                    p = port or self._find_port_for(macro_name)
                    if p:
                        return _join_port_pin(p, num)
                    return f"PIN{num}"
            number = _parse_int(value)
            if number is not None:
                if self.family.startswith("esp32"):
                    return f"GPIO{number}"
                # Arduino-style numeric macro: treat as GPIO number (custom variant)
                return f"GPIO{number}"
        return None

    def _role_of_arg(self, arg: str) -> str:
        token = re.fullmatch(r"[A-Za-z_]\w*", arg.strip().strip("()"))
        if token:
            return role_from_name(token.group(0))
        return "unknown"

    def _add_pin(
        self,
        pin: str | None,
        *,
        role: str = "unknown",
        direction: str | None = None,
        rel: str = "",
        line: int = 0,
        evidence: str = "",
        source: str = "api",
    ) -> None:
        if not pin:
            return
        self.scan.pins.append(
            PinUse(pin=pin, role=role, direction=direction, file=rel, line=line, evidence=evidence.strip(), source=source)
        )

    def _api_pin_uses(self, rel: str, text: str) -> None:
        def line_of(pos: int) -> int:
            return text.count("\n", 0, pos) + 1

        def call_line(start: int, end: int | None = None) -> str:
            end = end or text.find("\n", start)
            if end < 0:
                end = len(text)
            return text[start:end].strip()

        patterns: list[tuple[re.Pattern[str], str, str | None, str]] = [
            (re.compile(r"\bHAL_GPIO_WritePin\s*\(\s*(GPIO[A-K])\s*,\s*([^,]+)\s*,"), "generic", "output", "hal-write"),
            (re.compile(r"\bHAL_GPIO_ReadPin\s*\(\s*(GPIO[A-K])\s*,\s*([^,]+)\s*\)"), "generic", "input", "hal-read"),
            (re.compile(r"\bGPIO_SetBits\s*\(\s*(GPIO[A-K])\s*,\s*([^)]+)\)"), "generic", "output", "ch32-set"),
            (re.compile(r"\bGPIO_ResetBits\s*\(\s*(GPIO[A-K])\s*,\s*([^)]+)\)"), "generic", "output", "ch32-reset"),
            (re.compile(r"\bGPIO_WriteBit\s*\(\s*(GPIO[A-K])\s*,\s*([^,]+)\s*,"), "generic", "output", "ch32-write"),
            (re.compile(r"\bGPIO_ReadInputDataBit\s*\(\s*(GPIO[A-K])\s*,\s*([^)]+)\)"), "generic", "input", "ch32-read"),
        ]
        for pattern, role, direction, source in patterns:
            for m in pattern.finditer(text):
                port = _parse_port(m.group(1))
                pin = self._resolve_arg(m.group(2), port=port)
                self._add_pin(pin, role=role, direction=direction, rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source=source)

        # Arduino style
        for m in re.finditer(r"\bpinMode\s*\(\s*([^,]+)\s*,\s*(OUTPUT|INPUT|INPUT_PULLUP|OUTPUT_OPEN_DRAIN)\s*\)", text):
            direction = "output" if "OUTPUT" in m.group(2) else "input"
            pin = self._resolve_arg(m.group(1))
            self._add_pin(pin, role="generic", direction=direction, rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="arduino-pinmode")
        for m in re.finditer(r"\bdigitalWrite\s*\(\s*([^,]+)\s*,", text):
            pin = self._resolve_arg(m.group(1))
            self._add_pin(pin, role="generic", direction="output", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="arduino-write")
        for m in re.finditer(r"\bdigitalRead\s*\(\s*([^)]+)\)", text):
            pin = self._resolve_arg(m.group(1))
            self._add_pin(pin, role="generic", direction="input", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="arduino-read")

        # ESP-IDF style
        for m in re.finditer(r"\bgpio_set_level\s*\(\s*([^,]+)\s*,", text):
            pin = self._resolve_arg(m.group(1))
            self._add_pin(pin, role="generic", direction="output", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="idf-set-level")
        for m in re.finditer(r"\bgpio_get_level\s*\(\s*([^)]+)\)", text):
            pin = self._resolve_arg(m.group(1))
            self._add_pin(pin, role="generic", direction="input", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="idf-get-level")
        for m in re.finditer(r"\bgpio_set_direction\s*\(\s*([^,]+)\s*,", text):
            pin = self._resolve_arg(m.group(1))
            direction = "output" if "OUTPUT" in m.group(0).upper() else None
            self._add_pin(pin, role="generic", direction=direction, rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="idf-direction")
        for m in re.finditer(r"\.pin_bit_mask\s*=\s*\(?\s*1\s*(?:ULL|UL|U|L)?\s*<<\s*(\d+)", text):
            self._add_pin(f"GPIO{m.group(1)}", role="generic", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="idf-mask")

        # Bare-metal STM32 bit-band / register idioms
        # PCout(13), PAin(0), PBin(7), ...
        for m in re.finditer(r"P([A-K])(in|out)\s*\(\s*(\d+)\s*\)", text, re.I):
            pin = f"P{m.group(1).upper()}{m.group(3)}"
            direction = "output" if m.group(2).lower() == "out" else "input"
            self._add_pin(pin, role="generic", direction=direction, rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="bitband-macro")
        # GPIOC_BRR = (1u << 13), GPIOC->BSRR = (1u << 13), ...
        for m in re.finditer(r"GPIO([A-K])_(BSRR|BRR|ODR|IDR)\s*=\s*\(?\s*1\s*(?:u|U|ul|UL)?\s*<<\s*(\d+)", text):
            pin = f"P{m.group(1).upper()}{m.group(3)}"
            direction = "input" if m.group(2).upper() == "IDR" else "output"
            self._add_pin(pin, role="generic", direction=direction, rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="gpio-register")
        for m in re.finditer(r"GPIO([A-K])\s*->\s*(BSRR|BRR|ODR|IDR)\s*=\s*\(?\s*1\s*(?:u|U|ul|UL)?\s*<<\s*(\d+)", text):
            pin = f"P{m.group(1).upper()}{m.group(3)}"
            direction = "input" if m.group(2).upper() == "IDR" else "output"
            self._add_pin(pin, role="generic", direction=direction, rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="gpio-register-arrow")

        # Structured bus pins
        bus_fields = {
            "sda_io_num": "i2c_sda",
            "scl_io_num": "i2c_scl",
            "mosi_io_num": "spi_mosi",
            "miso_io_num": "spi_miso",
            "sclk_io_num": "spi_sck",
            "quadwp_io_num": "spi_mosi",
            "quadhd_io_num": "spi_miso",
            "spics_io_num": "spi_cs",
            "tx_io_num": "uart_tx",
            "rx_io_num": "uart_rx",
        }
        found_bus_fields: dict[str, tuple[str, int]] = {}
        for field_name, role in bus_fields.items():
            m = re.search(rf"\.{field_name}\s*=\s*([^,\n]+)", text)
            if m:
                pin = self._resolve_arg(m.group(1))
                self._add_pin(pin, role=role, rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source=f"idf-{field_name}")
                if pin:
                    found_bus_fields[field_name] = (pin, line_of(m.start()))
        if "sda_io_num" in found_bus_fields and "scl_io_num" in found_bus_fields:
            self.scan.buses.append(
                BusUse(
                    protocol="i2c",
                    sda=found_bus_fields["sda_io_num"][0],
                    scl=found_bus_fields["scl_io_num"][0],
                    file=rel,
                    line=min(found_bus_fields["sda_io_num"][1], found_bus_fields["scl_io_num"][1]),
                    evidence="i2c_master_bus_config_t sda/scl",
                )
            )

        # uart_set_pin(uart, tx, rx, ...)
        for m in re.finditer(r"\buart_set_pin\s*\(\s*[^,]+,\s*([^,]+)\s*,\s*([^,]+)", text):
            tx = self._resolve_arg(m.group(1))
            rx = self._resolve_arg(m.group(2))
            self._add_pin(tx, role="uart_tx", direction="output", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="uart_set_pin")
            self._add_pin(rx, role="uart_rx", direction="input", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="uart_set_pin")
            self.scan.buses.append(BusUse(protocol="uart", tx=tx, rx=rx, file=rel, line=line_of(m.start()), evidence=call_line(m.start())))

        # Arduino Wire.begin(sda, scl)
        for m in re.finditer(r"\bWire\s*\.\s*begin\s*\(\s*([^,)]+)\s*,\s*([^,)]+)", text):
            sda = self._resolve_arg(m.group(1))
            scl = self._resolve_arg(m.group(2))
            self._add_pin(sda, role="i2c_sda", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="wire-begin")
            self._add_pin(scl, role="i2c_scl", rel=rel, line=line_of(m.start()), evidence=call_line(m.start()), source="wire-begin")
            self.scan.buses.append(BusUse(protocol="i2c", sda=sda, scl=scl, file=rel, line=line_of(m.start()), evidence=call_line(m.start())))

        # I2C address sites
        addr_patterns = [
            (re.compile(r"\bWire\s*\.\s*beginTransmission\s*\(\s*([^)]+)\)"), "arduino-wire"),
            (re.compile(r"\bi2c_master_write_to_device\s*\(\s*[^,]+,\s*([^,]+)\s*,"), "idf-write"),
            (re.compile(r"\bi2c_master_read_from_device\s*\(\s*[^,]+,\s*([^,]+)\s*,"), "idf-read"),
            (re.compile(r"\bHAL_I2C_Master_(?:Transmit|Receive)\s*\(\s*[^,]+,\s*([^,]+)\s*,"), "hal-i2c"),
            (re.compile(r"\bHAL_I2C_Mem_(?:Read|Write)\s*\(\s*[^,]+,\s*([^,]+)\s*,"), "hal-i2c"),
            (re.compile(r"\.device_address\s*=\s*([^,\n]+)"), "idf-device"),
        ]
        for pattern, source in addr_patterns:
            for m in pattern.finditer(text):
                addr = self._resolve_i2c_addr(m.group(1))
                if addr is not None:
                    self.scan.addresses.append(
                        AddressUse(address=addr, file=rel, line=line_of(m.start()), evidence=call_line(m.start()), role="i2c")
                    )

    def _resolve_i2c_addr(self, arg: str) -> int | None:
        arg = arg.strip().strip("()")
        # Handle shifts such as 0x3C << 1 (8-bit form)
        shifted = False
        m = re.search(r"<<\s*1\b", arg)
        if m:
            shifted = True
            arg = arg[: m.start()].strip()
        value = _parse_int(arg)
        if value is None:
            token = re.fullmatch(r"[A-Za-z_]\w*", arg)
            if token and token.group(0) in self.macros:
                value = _parse_int(self._resolve_macro_value(token.group(0)) or "")
        if value is None:
            return None
        if shifted:
            # `ADDR << 1` is the common 8-bit wire form of a 7-bit address;
            # the macro itself already carries the 7-bit value.
            pass
        elif value % 2 == 0 and value >= 0x78:
            # Common 8-bit I2C address notation (0x78 = 0x3C << 1).
            value = value >> 1
        if 0 <= value <= 0x7F:
            return value
        return None

    def _address_macros(self) -> None:
        device_tokens = ("I2C", "OLED", "SSD", "HT16K33", "BME", "MPU", "SHT", "AHT", "LSM", "TMP", "INA", "ADS")
        for name, macro in self.macros.items():
            upper = name.upper()
            if "ADDR" not in upper and "ADDRESS" not in upper:
                continue
            if not any(token in upper for token in device_tokens):
                continue
            value = self._resolve_macro_value(name)
            if value is None:
                continue
            addr = self._resolve_i2c_addr(value)
            if addr is None:
                continue
            role = "i2c"
            self.scan.addresses.append(
                AddressUse(address=addr, file=macro["file"], line=macro["line"], evidence=macro["raw"], role=role)
            )

    def _macro_buses(self) -> None:
        # Pair macros such as I2C_SDA / I2C_SCL or I2C1_SDA_PIN / I2C1_SCL_PIN.
        sda_macros = [n for n in self.macros if "SDA" in n.upper() and role_from_name(n) == "i2c_sda"]
        scl_macros = [n for n in self.macros if "SCL" in n.upper() and role_from_name(n) == "i2c_scl"]
        for sda_name in sda_macros:
            base = re.sub(r"(SDA|_SDA)", "", sda_name.upper())
            for scl_name in scl_macros:
                scl_base = re.sub(r"(SCL|_SCL)", "", scl_name.upper())
                if base == scl_base or base.replace("_", "") == scl_base.replace("_", ""):
                    sda_pin = self._macro_pin(sda_name)
                    scl_pin = self._macro_pin(scl_name)
                    if sda_pin and scl_pin:
                        self.scan.buses.append(
                            BusUse(
                                protocol="i2c",
                                sda=sda_pin,
                                scl=scl_pin,
                                file=self.macros[sda_name]["file"],
                                line=self.macros[sda_name]["line"],
                                evidence=f"{sda_name} / {scl_name}",
                            )
                        )

    def _macro_pin(self, name: str) -> str | None:
        for use in self.scan.pins:
            if use.source == "macro" and use.evidence.startswith("#define " + name):
                return use.pin
        return None

    # -- main --------------------------------------------------------------
    def run(self) -> FirmwareScan:
        files = list(self._iter_files())
        # First pass: read all texts and configs
        for path in files:
            rel = path.relative_to(self.root).as_posix()
            if path.name in CONFIG_FILES:
                self._read_config(path, rel)
                continue
            if path.suffix.lower() in DEVICE_CONFIG_EXTS:
                self._read_ioc(path, rel)
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            self.texts.append((rel, text))
            self.scan.files_scanned += 1
        # Second pass: macros and calls
        for rel, text in self.texts:
            self._collect_macros(rel, text)
        self._macro_pin_uses()
        for rel, text in self.texts:
            self._api_pin_uses(rel, text)
        self._address_macros()
        self._macro_buses()

        # Deduplicate pins by (pin, role, file, line), preferring concrete roles
        dedup: dict[tuple[str, str, str, int], PinUse] = {}
        for use in self.scan.pins:
            key = use.key()
            prev = dedup.get(key)
            if prev is None or (prev.role == "generic" and use.role != "generic"):
                dedup[key] = use
        self.scan.pins = sorted(dedup.values(), key=lambda u: (u.file, u.line, u.pin))
        # Deduplicate addresses and buses
        seen_addr = set()
        addrs = []
        for a in self.scan.addresses:
            if a.key() in seen_addr:
                continue
            seen_addr.add(a.key())
            addrs.append(a)
        self.scan.addresses = sorted(addrs, key=lambda a: (a.file, a.line, a.address))
        seen_bus = set()
        buses = []
        for b in self.scan.buses:
            key = (b.protocol, b.sda, b.scl, b.mosi, b.miso, b.sck, b.cs, b.tx, b.rx, b.file, b.line)
            if key in seen_bus:
                continue
            seen_bus.add(key)
            buses.append(b)
        self.scan.buses = buses
        return self.scan


def scan_firmware(root: str | Path, *, family: str = "generic") -> FirmwareScan:
    return FirmwareScanner(root, family=family).run()


def scan_to_dict(scan: FirmwareScan) -> dict[str, Any]:
    return {
        "root": scan.root,
        "files_scanned": scan.files_scanned,
        "pins": [
            {
                "pin": p.pin,
                "role": p.role,
                "direction": p.direction,
                "file": p.file,
                "line": p.line,
                "evidence": p.evidence,
                "used": p.used,
                "source": p.source,
            }
            for p in scan.pins
        ],
        "addresses": [
            {"address": a.address, "address_hex": f"0x{a.address:02X}", "file": a.file, "line": a.line, "evidence": a.evidence}
            for a in scan.addresses
        ],
        "buses": [
            {
                "protocol": b.protocol,
                "sda": b.sda,
                "scl": b.scl,
                "mosi": b.mosi,
                "miso": b.miso,
                "sck": b.sck,
                "cs": b.cs,
                "tx": b.tx,
                "rx": b.rx,
                "file": b.file,
                "line": b.line,
            }
            for b in scan.buses
        ],
        "config": scan.config,
        "platformio": scan.platformio,
    }
