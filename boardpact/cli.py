"""BoardPact command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .contract import (
    build_contract,
    describe_contract,
    load_contract,
    mcu_pin_lookup,
    save_contract,
)
from .diff import diff_contracts, render_diff
from .easyeda import EasyEDA, EasyEDAError
from .firmware import scan_firmware, scan_to_dict
from .gen import generate_header
from .report import render_html, render_json, render_markdown, render_sarif, render_text, write_report
from .rules import audit, role_label


def _print(text: str) -> None:
    print(text)


def _contract_out(contract: dict[str, Any], path: str | None, default_name: str = "boardpact.contract.json") -> Path:
    out = Path(path or default_name)
    return save_contract(contract, out)


def cmd_contract(args: argparse.Namespace) -> int:
    if args.netlist:
        netlist_path = Path(args.netlist)
        if not netlist_path.exists():
            print(f"错误：网表文件不存在：{netlist_path}", file=sys.stderr)
            return 2
        netlist = json.loads(netlist_path.read_text(encoding="utf-8"))
        project_name = args.project or netlist_path.stem
        project_path = str(netlist_path)
        source = "JLCEDA netlist file"
    else:
        if not args.project:
            print("错误：请提供 .eprj3 工程路径或 --netlist 文件", file=sys.stderr)
            return 2
        project = Path(args.project)
        if not project.exists():
            print(f"错误：工程不存在：{project}", file=sys.stderr)
            return 2
        if project.suffix.lower() in (".epro2", ".epru"):
            print(
                "错误：.epro2/.epru 是打包工程，官方 CLI 无法直接打开。"
                "请先在嘉立创EDA专业版中「另存为」.eprj3 文件夹工程，再用 BoardPact 提取契约。",
                file=sys.stderr,
            )
            return 2
        try:
            eda = EasyEDA(args.eda_cli, verbose=args.verbose)
        except EasyEDAError as exc:
            print(f"错误：{exc}", file=sys.stderr)
            return 2
        try:
            netlist = eda.extract_netlist(project, headless=not args.visible)
        except EasyEDAError as exc:
            print(f"错误：{exc}", file=sys.stderr)
            return 2
        project_name = project.stem
        project_path = str(project)
        source = "lceda-pro JLCEDA netlist"
    contract = build_contract(
        netlist,
        project_name=project_name,
        project_path=project_path,
        source=source,
    )
    out = _contract_out(contract, args.out, "boardpact.contract.json")
    if args.raw:
        raw_path = Path(args.raw)
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_text(json.dumps(netlist, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"原始网表已写入：{raw_path}")
    _print(describe_contract(contract))
    print(f"契约已写入：{out}")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    contract = load_contract(args.contract)
    firmware = Path(args.firmware)
    if not firmware.is_dir():
        print(f"错误：固件目录不存在：{firmware}", file=sys.stderr)
        return 2
    scan = scan_firmware(firmware, family=(contract.get("mcu") or {}).get("family") or "generic")
    result, scan = audit(contract, str(firmware), scan=scan)
    scan_dict = scan_to_dict(scan) if args.format == "json" and args.facts else None
    if args.format == "json":
        output = render_json(result, contract, scan_dict)
    elif args.format == "sarif":
        output = render_sarif(result, contract)
    elif args.format == "html":
        output = render_html(result, contract)
    elif args.format == "md":
        output = render_markdown(result, contract)
    else:
        output = render_text(result, contract)
    write_report(output, args.output)
    if not args.output:
        _print(output)
    else:
        print(f"报告已写入：{args.output}")
    return _exit_for(result, args)


def cmd_probe(args: argparse.Namespace) -> int:
    project = Path(args.project)
    if not project.exists():
        print(f"错误：工程不存在：{project}", file=sys.stderr)
        return 2
    try:
        eda = EasyEDA(args.eda_cli, verbose=args.verbose)
    except EasyEDAError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    try:
        netlist = eda.extract_netlist(project, headless=not args.visible)
    except EasyEDAError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    contract = build_contract(netlist, project_name=project.stem, project_path=str(project))
    contract_path = Path(args.contract_out or ".boardpact/contract.json")
    save_contract(contract, contract_path)
    print(f"板级契约：{contract_path}")
    _print(describe_contract(contract))
    print()

    firmware = Path(args.firmware)
    if not firmware.is_dir():
        print(f"错误：固件目录不存在：{firmware}", file=sys.stderr)
        return 2
    scan = scan_firmware(firmware, family=(contract.get("mcu") or {}).get("family") or "generic")
    result, scan = audit(contract, str(firmware), scan=scan)
    if args.format == "json":
        output = render_json(result, contract, scan_to_dict(scan))
    elif args.format == "sarif":
        output = render_sarif(result, contract)
    elif args.format == "html":
        output = render_html(result, contract)
    elif args.format == "md":
        output = render_markdown(result, contract)
    else:
        output = render_text(result, contract)
    if args.output:
        write_report(output, args.output)
        print(f"报告已写入：{args.output}")
    else:
        _print(output)
    return _exit_for(result, args)


def _exit_for(result: Any, args: argparse.Namespace) -> int:
    fail_on = getattr(args, "fail_on", "error")
    if getattr(args, "strict", False):
        fail_on = "warning"
    if fail_on == "none":
        return 0
    if fail_on == "warning":
        return 1 if (result.stats.get("error", 0) or result.stats.get("warning", 0)) else 0
    return 1 if result.stats.get("error", 0) else 0


def cmd_gen_header(args: argparse.Namespace) -> int:
    contract = load_contract(args.contract)
    header = generate_header(contract, prefix=args.prefix)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(header, encoding="utf-8")
        print(f"头文件已写入：{out}")
    else:
        _print(header)
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    old = load_contract(args.old)
    new = load_contract(args.new)
    diff = diff_contracts(old, new, firmware_dir=args.firmware)
    if args.format == "json":
        payload = {
            "old": diff.old_project,
            "new": diff.new_project,
            "mcu_old": diff.mcu_old,
            "mcu_new": diff.mcu_new,
            "pin_changes": [c.__dict__ for c in diff.pin_changes],
            "component_changes": [c.__dict__ for c in diff.component_changes],
            "nets_added": diff.nets_added,
            "nets_removed": diff.nets_removed,
            "affected_firmware": diff.affected_firmware,
        }
        output = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        output = render_diff(diff)
    write_report(output, args.output)
    if args.output:
        print(f"报告已写入：{args.output}")
    else:
        _print(output)
    return 0


def cmd_import_epro2(args: argparse.Namespace) -> int:
    from .epro2 import convert_epro2
    src = Path(args.source)
    if not src.exists():
        print(f"错误：文件不存在：{src}", file=sys.stderr)
        return 2
    out = Path(args.out) if args.out else src.with_suffix("").with_suffix(".eprj3")
    try:
        project = convert_epro2(src, out)
    except Exception as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    print(f"已转换：{project}")
    print("下一步：boardpact contract", project)
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    from .model import ModelError, build_prompt, chat
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    try:
        answer = chat(prompt=build_prompt(report), base_url=args.base_url, model=args.model)
    except ModelError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    if args.output:
        Path(args.output).write_text(answer + "\n", encoding="utf-8")
        print(f"模型修复计划已写入：{args.output}")
    else:
        _print(answer)
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import serve
    return serve()


def cmd_doctor(args: argparse.Namespace) -> int:
    try:
        eda = EasyEDA(args.eda_cli)
    except EasyEDAError as exc:
        print(f"❌ {exc}", file=sys.stderr)
        return 2
    print(f"CLI: {eda.cli}")
    env = eda._run(["doctor"], timeout=30)
    print(json.dumps(env, ensure_ascii=False, indent=2))
    return 0



def cmd_inspect(args: argparse.Namespace) -> int:
    contract = load_contract(args.contract)
    mcu = contract.get("mcu") or {}
    print(describe_contract(contract))
    print()
    if mcu:
        print(f"MCU 引脚（{len(mcu.get('pins') or [])}）：")
        for pin in mcu.get("pins") or []:
            role = pin.get("role", "unknown")
            mark = "" if role in ("unknown", "unconnected") else f"  ← {role_label(role)}"
            print(f"  {pin.get('number'):>3}  {pin.get('name'):<18} {pin.get('net') or '-':<12}{mark}")
    print("\n总线：")
    for bus in contract.get("buses") or []:
        print(f"  {bus}")
    print("\n外设：")
    for dev in contract.get("devices") or []:
        addr = f" @ 0x{int(dev['address']):02X}" if dev.get("address") is not None else ""
        print(f"  {dev.get('designator')}: {dev.get('part')} [{dev.get('type')}]{addr}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="boardpact",
        description="BoardPact 板约 — 嘉立创EDA .eprj3 工程与嵌入式固件的硬件契约审计工具",
    )
    parser.add_argument("--version", action="version", version=f"boardpact {__version__}")
    parser.add_argument("--verbose", action="store_true", help="打印底层 CLI 调用")
    sub = parser.add_subparsers(dest="command", required=True)

    # contract
    p = sub.add_parser("contract", help="从 .eprj3 工程提取板级契约")
    p.add_argument("project", nargs="?", help=".eprj3 工程目录或工程文件")
    p.add_argument("--netlist", help="从已保存的 JLCEDA 网表 JSON 构建（无需 EDA 客户端）")
    p.add_argument("-o", "--out", help="契约输出路径（默认 boardpact.contract.json）")
    p.add_argument("--raw", help="同时保存原始 JLCEDA 网表 JSON")
    p.add_argument("--eda-cli", help="lceda-pro / easyeda-pro 可执行文件路径")
    p.add_argument("--visible", action="store_true", help="显示编辑器窗口（默认无头）")
    p.set_defaults(func=cmd_contract)

    # check
    p = sub.add_parser("check", help="审计现有固件与板级契约的一致性")
    p.add_argument("--contract", required=True, help="boardpact.contract.json 路径")
    p.add_argument("--firmware", required=True, help="固件源码目录")
    p.add_argument("--format", choices=["text", "md", "html", "json", "sarif"], default="text")
    p.add_argument("-o", "--output", help="报告输出文件")
    p.add_argument("--facts", action="store_true", help="JSON 输出中包含固件扫描事实")
    p.add_argument("--fail-on", choices=["error", "warning", "none"], default="error", help="CI 失败阈值")
    p.add_argument("--strict", action="store_true", help="等价于 --fail-on warning")
    p.set_defaults(func=cmd_check)

    # probe
    p = sub.add_parser("probe", help="一步完成：提取契约 + 审计固件")
    p.add_argument("project", help=".eprj3 工程目录")
    p.add_argument("--firmware", required=True, help="固件源码目录")
    p.add_argument("--contract-out", help="契约输出路径（默认 .boardpact/contract.json）")
    p.add_argument("--format", choices=["text", "md", "html", "json", "sarif"], default="text")
    p.add_argument("-o", "--output", help="报告输出文件")
    p.add_argument("--eda-cli", help="lceda-pro / easyeda-pro 可执行文件路径")
    p.add_argument("--visible", action="store_true", help="显示编辑器窗口（默认无头）")
    p.add_argument("--fail-on", choices=["error", "warning", "none"], default="error")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_probe)

    # gen-header
    p = sub.add_parser("gen-header", help="从契约生成 board_pins.h")
    p.add_argument("--contract", required=True)
    p.add_argument("-o", "--output", help="输出头文件路径（默认 stdout）")
    p.add_argument("--prefix", default="BOARD", help="宏前缀（默认 BOARD）")
    p.set_defaults(func=cmd_gen_header)

    # diff
    p = sub.add_parser("diff", help="比较两版板级契约并分析固件影响")
    p.add_argument("--old", required=True, help="旧版契约 JSON")
    p.add_argument("--new", required=True, help="新版契约 JSON")
    p.add_argument("--firmware", help="固件源码目录，用于列出受影响的固件引用")
    p.add_argument("--format", choices=["md", "json"], default="md")
    p.add_argument("-o", "--output", help="报告输出文件")
    p.set_defaults(func=cmd_diff)

    # inspect
    p = sub.add_parser("inspect", help="查看板级契约内容（引脚/总线/外设）")
    p.add_argument("--contract", required=True)
    p.set_defaults(func=cmd_inspect)

    # import-epro2
    p = sub.add_parser("import-epro2", help="将 .epro2/.epru 打包工程转换为 .eprj3 文件夹工程（实验性）")
    p.add_argument("source", help=".epro2 或 .epru 文件")
    p.add_argument("-o", "--out", help="输出目录（默认与源文件同名 .eprj3）")
    p.set_defaults(func=cmd_import_epro2)

    # explain
    p = sub.add_parser("explain", help="用 OpenAI 兼容模型把审计报告转成修复计划（可选）")
    p.add_argument("--report", required=True, help="boardpact JSON 报告")
    p.add_argument("--base-url", help="OpenAI 兼容 base URL（默认读 BOARDPACT_LLM_BASE_URL）")
    p.add_argument("--model", help="模型名（默认读 BOARDPACT_LLM_MODEL）")
    p.add_argument("-o", "--output", help="输出 Markdown 文件")
    p.set_defaults(func=cmd_explain)

    # mcp
    p = sub.add_parser("mcp", help="启动 MCP stdio 服务（供 AI 客户端调用）")
    p.set_defaults(func=cmd_mcp)

    # doctor
    p = sub.add_parser("doctor", help="检查 EasyEDA CLI 环境")
    p.add_argument("--eda-cli", help="lceda-pro / easyeda-pro 可执行文件路径")
    p.set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
