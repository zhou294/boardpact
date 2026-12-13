"""Board revision diff and firmware impact analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .firmware import scan_firmware


@dataclass
class PinChange:
    pin: str
    old_net: str
    new_net: str


@dataclass
class ComponentChange:
    designator: str
    old_part: str
    new_part: str
    change: str


@dataclass
class ContractDiff:
    old_project: str = ""
    new_project: str = ""
    mcu_old: str = ""
    mcu_new: str = ""
    pin_changes: list[PinChange] = field(default_factory=list)
    component_changes: list[ComponentChange] = field(default_factory=list)
    nets_added: list[str] = field(default_factory=list)
    nets_removed: list[str] = field(default_factory=list)
    affected_firmware: list[dict[str, Any]] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.pin_changes or self.component_changes or self.nets_added or self.nets_removed or self.mcu_old != self.mcu_new)


def _pins_by_name(contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for pin in (contract.get("mcu") or {}).get("pins") or []:
        key = (pin.get("pin") or "").upper()
        if key:
            out[key] = pin
    return out


def _components_by_designator(contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out = {}
    for comp in contract.get("components") or []:
        des = (comp.get("designator") or "").upper()
        if des:
            out[des] = comp
    return out


def diff_contracts(
    old: dict[str, Any],
    new: dict[str, Any],
    *,
    firmware_dir: str | None = None,
) -> ContractDiff:
    result = ContractDiff(
        old_project=(old.get("project") or {}).get("name", ""),
        new_project=(new.get("project") or {}).get("name", ""),
        mcu_old=(old.get("mcu") or {}).get("part", ""),
        mcu_new=(new.get("mcu") or {}).get("part", ""),
    )
    old_pins = _pins_by_name(old)
    new_pins = _pins_by_name(new)
    for pin in sorted(set(old_pins) | set(new_pins)):
        o = old_pins.get(pin)
        n = new_pins.get(pin)
        old_net = (o or {}).get("net", "")
        new_net = (n or {}).get("net", "")
        if old_net != new_net:
            result.pin_changes.append(PinChange(pin=pin, old_net=old_net, new_net=new_net))

    old_comps = _components_by_designator(old)
    new_comps = _components_by_designator(new)
    for des in sorted(set(old_comps) | set(new_comps)):
        o = old_comps.get(des)
        n = new_comps.get(des)
        if not o:
            result.component_changes.append(ComponentChange(des, "", (n or {}).get("part", ""), "added"))
            continue
        if not n:
            result.component_changes.append(ComponentChange(des, o.get("part", ""), "", "removed"))
            continue
        old_part = f"{o.get('part', '')}|{o.get('value', '')}|{o.get('lcsc', '')}"
        new_part = f"{n.get('part', '')}|{n.get('value', '')}|{n.get('lcsc', '')}"
        if old_part != new_part:
            result.component_changes.append(
                ComponentChange(des, o.get("part", ""), n.get("part", ""), "changed")
            )

    old_nets = set((old.get("nets") or {}).keys())
    new_nets = set((new.get("nets") or {}).keys())
    result.nets_added = sorted(new_nets - old_nets)
    result.nets_removed = sorted(old_nets - new_nets)

    if firmware_dir:
        scan = scan_firmware(firmware_dir, family=(new.get("mcu") or {}).get("family") or "generic")
        changed_pins = {c.pin.upper(): c for c in result.pin_changes}
        for use in scan.pins:
            change = changed_pins.get(use.pin.upper())
            if change:
                result.affected_firmware.append(
                    {
                        "pin": use.pin,
                        "role": use.role,
                        "file": use.file,
                        "line": use.line,
                        "evidence": use.evidence,
                        "old_net": change.old_net,
                        "new_net": change.new_net,
                    }
                )
    return result


def render_diff(diff: ContractDiff) -> str:
    lines = [
        "# BoardPact 工程改版影响报告",
        "",
        f"- 旧版本：`{diff.old_project}` → 新版本：`{diff.new_project}`",
    ]
    if diff.mcu_old != diff.mcu_new:
        lines.append(f"- ⚠️ MCU 变更：`{diff.mcu_old}` → `{diff.mcu_new}`")
    lines.append("")
    if not diff.has_changes:
        lines += ["✅ 两个工程之间没有检测到引脚/器件/网络变化。", ""]
        return "\n".join(lines)
    if diff.pin_changes:
        lines += ["## 引脚网络变化", "", "| 引脚 | 旧网络 | 新网络 |", "|---|---|---|"]
        for change in diff.pin_changes:
            lines.append(f"| `{change.pin}` | `{change.old_net or '-'}` | `{change.new_net or '-'}` |")
        lines.append("")
    if diff.component_changes:
        lines += ["## 器件变化", "", "| 位号 | 旧器件 | 新器件 | 类型 |", "|---|---|---|---|"]
        for change in diff.component_changes:
            lines.append(
                f"| `{change.designator}` | {change.old_part or '-'} | {change.new_part or '-'} | {change.change} |"
            )
        lines.append("")
    if diff.nets_added or diff.nets_removed:
        lines += ["## 网络增删", ""]
        if diff.nets_added:
            lines.append("- 新增：" + ", ".join(f"`{n}`" for n in diff.nets_added))
        if diff.nets_removed:
            lines.append("- 删除：" + ", ".join(f"`{n}`" for n in diff.nets_removed))
        lines.append("")
    if diff.affected_firmware:
        lines += [
            "## 受影响的固件引用",
            "",
            "| 引脚 | 旧网络 | 新网络 | 位置 | 证据 |",
            "|---|---|---|---|---|",
        ]
        for item in diff.affected_firmware:
            lines.append(
                f"| `{item['pin']}` | `{item['old_net'] or '-'}` | `{item['new_net'] or '-'}` | "
                f"`{item['file']}:{item['line']}` | `{item['evidence'][:80]}` |"
            )
        lines.append("")
    return "\n".join(lines)
