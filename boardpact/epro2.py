"""Experimental importer for the legacy `.epro2` / `.epru` package format.

EasyEDA Pro's desktop CLI can open folder-based `.eprj3` projects directly but
not the single-file `.epru` package stored inside a `.epro2` export.  This
module turns the package into the folder layout the CLI understands so
BoardPact can audit legacy projects too.

It is intentionally conservative and currently targets the common case of one
board / one schematic / one page per `.epro2` package.  Unknown documents are
copied through; the resulting project should be opened once in EasyEDA before
being used for production.
"""

from __future__ import annotations

import datetime as _dt
import json
import zipfile
from pathlib import Path
from typing import Iterable


def _read_docs(path: Path) -> tuple[list[dict], dict]:
    """Return (documents, project metadata) from an .epro2/.epru file."""
    package_meta: dict = {}
    if path.suffix.lower() == ".epro2":
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            epru = next((n for n in names if n.endswith(".epru")), None)
            if epru is None:
                raise ValueError("压缩包中没有 .epru 工程文件")
            text = zf.read(epru).decode("utf-8", "replace")
            if "project2.json" in names:
                try:
                    package_meta = json.loads(zf.read("project2.json").decode("utf-8", "replace"))
                except Exception:
                    package_meta = {}
    else:
        text = path.read_text(encoding="utf-8", errors="replace")

    docs: list[dict] = []
    current: dict | None = None
    for line in text.splitlines():
        parts = [part.strip().rstrip("|") for part in line.split("||")]
        header = payload = None
        for idx, part in enumerate(parts):
            if not part:
                continue
            try:
                obj = json.loads(part)
            except json.JSONDecodeError:
                continue
            if idx == 0:
                header = obj
            elif payload is None:
                payload = obj
        if not header:
            continue
        if header.get("type") == "DOCHEAD":
            current = {
                "type": (payload or {}).get("docType"),
                "header": payload or {},
                "records": [(header, payload or {})],
            }
            docs.append(current)
        elif current is not None:
            current["records"].append((header, payload or {}))
    return docs, package_meta


def _meta(doc: dict, key: str):
    for header, payload in doc["records"]:
        if header.get("type") == "META":
            return payload.get(key)
    return None


def _write_records(stream, docs: Iterable[dict]) -> None:
    for doc in docs:
        for header, payload in doc["records"]:
            stream.write(json.dumps(header, ensure_ascii=False) + "||" + json.dumps(payload, ensure_ascii=False) + "|\n")


def convert_epro2(src: str | Path, outdir: str | Path) -> Path:
    """Convert *src* (.epro2 or .epru) to a folder-based `.eprj3` project."""
    src = Path(src)
    outdir = Path(outdir)
    docs, package_meta = _read_docs(src)
    by_type: dict[str, list[dict]] = {}
    for doc in docs:
        by_type.setdefault(doc["type"], []).append(doc)

    boards = by_type.get("BOARD") or []
    schematics = by_type.get("SCH") or []
    pages = by_type.get("SCH_PAGE") or []
    pcbs = by_type.get("PCB") or []
    if not boards or not schematics or not pages:
        raise ValueError("工程缺少 BOARD / SCH / SCH_PAGE 文档，暂不支持该包格式")

    board = boards[0]
    board_uuid = board["header"].get("uuid") or "board"
    board_name = _meta(board, "title") or "Board1"
    sch = schematics[0]
    sch_uuid = sch["header"].get("uuid") or "schematic"
    sch_name = _meta(sch, "title") or "Schematic1"
    page = pages[0]
    page_uuid = page["header"].get("uuid") or "page"
    page_name = _meta(page, "title") or "P1"
    owner = ((board["header"].get("user") or {}).get("uuid")) or ""

    outdir.mkdir(parents=True, exist_ok=True)
    project_file = outdir / f"{outdir.name}.eprj3"
    sch_dir = outdir / "sch" / sch_name
    sch_dir.mkdir(parents=True, exist_ok=True)

    library = (by_type.get("SYMBOL") or []) + (by_type.get("DEVICE") or []) + (by_type.get("FOOTPRINT") or [])
    with (sch_dir / f"{page_name}.esch2").open("w", encoding="utf-8") as fh:
        _write_records(fh, [*library, page])
    with (sch_dir / f"{sch_name}.ecfg").open("w", encoding="utf-8") as fh:
        _write_records(fh, sch["records"] and [sch] or [sch])
    (sch_dir / f"{sch_name}.evar").write_text("", encoding="utf-8")

    pcb_profile = {}
    pcb_count = 0
    if pcbs:
        pcb = pcbs[0]
        pcb_dir = outdir / "pcb"
        pcb_dir.mkdir(parents=True, exist_ok=True)
        pcb_name = _meta(pcb, "title") or "PCB1"
        with (pcb_dir / f"{pcb_name}.epcb2").open("w", encoding="utf-8") as fh:
            _write_records(fh, [*by_type.get("FOOTPRINT", []), pcb])
        pcb_profile[pcb["header"].get("uuid") or "pcb"] = {
            "uuid": pcb["header"].get("uuid") or "pcb",
            "title": pcb_name,
            "board": board_uuid,
            "parent_uuid": "",
            "source": "",
            "version": str(pcb["header"].get("version") or ""),
            "updateTime": pcb["header"].get("updateTime") or 0,
        }
        pcb_count = 1

    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    index = {
        "name": outdir.name,
        "owner_uuid": owner,
        "creator_uuid": owner,
        "created_at": now,
        "updated_at": now,
        "modifier_uuid": owner,
        "content": package_meta.get("description", "") or "",
        "archive": False,
        "cbb_project": 0,
        "thumb": "",
        "ticket": 1,
        "g_ticket": 1,
        "boards": [],
        "block_symbol_attrs_groups": {},
        "default_sheet": page_uuid,
        "branch_uuid": "",
        "pcb_count": pcb_count,
        "format": "folder",
        "profile": {
            "boards": {board_uuid: {"uuid": board_uuid, "title": board_name, "zIndex": 1}},
            "schematics": {
                sch_uuid: {
                    "uuid": sch_uuid,
                    "name": sch_name,
                    "board": board_uuid,
                    "source": "",
                    "version": str(sch["header"].get("version") or ""),
                    "updateTime": sch["header"].get("updateTime") or 0,
                }
            },
            "sheets": {
                page_uuid: {
                    "uuid": page_uuid,
                    "title": page_name,
                    "schematic_uuid": sch_uuid,
                    "zIndex": 1,
                    "source": "",
                    "version": str(page["header"].get("version") or ""),
                    "updateTime": page["header"].get("updateTime") or 0,
                }
            },
            "pcbs": pcb_profile,
            "panels": {},
            "blockSymbols": {},
            "owner": {"uuid": owner},
            "simSchematics": {},
            "simulations": {},
        },
        "config": {"defaultSheet": page_uuid, "settings": {"UNIVERSAL": {"dataType": "UNIVERSAL", "data": {}}}},
    }
    project_file.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    return project_file
