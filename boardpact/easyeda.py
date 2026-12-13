"""Adapter for the JLCEDA Pro / EasyEDA Pro desktop CLI.

The competition toolchain exposes a built-in command line client.  We use it as
the authoritative reader for schematic connectivity: open a project (headless
works), ask the editor for the JLCEDA netlist, and close the session again.

Only the Python standard library is used so the tool can run on a clean
engineering workstation.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Iterable


class EasyEDAError(RuntimeError):
    """Raised when the EasyEDA CLI cannot be found or returns an error."""


# ---------------------------------------------------------------------------
# Executable discovery
# ---------------------------------------------------------------------------

_COMMON_WINDOWS_PATHS = [
    r"C:\Program Files\lceda-pro\lceda-pro.exe",
    r"C:\Program Files (x86)\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\easyeda-pro\easyeda-pro.exe",
    r"C:\Program Files (x86)\easyeda-pro\easyeda-pro.exe",
    r"D:\嘉立创文件\lceda-pro\lceda-pro\lceda-pro.exe",
]


def _registry_candidates() -> Iterable[Path]:
    """Yield install locations registered by the Windows installer."""
    if sys.platform != "win32":
        return
    try:
        import winreg  # type: ignore[import-not-found]
    except Exception:  # pragma: no cover - non-Windows
        return

    roots = [
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ),
    ]
    for root, subkey in roots:
        try:
            key = winreg.OpenKey(root, subkey)
        except OSError:
            continue
        try:
            count = winreg.QueryInfoKey(key)[0]
            for i in range(count):
                try:
                    name = winreg.EnumKey(key, i)
                    item = winreg.OpenKey(key, name)
                    try:
                        display = str(winreg.QueryValueEx(item, "DisplayName")[0])
                        location = str(winreg.QueryValueEx(item, "InstallLocation")[0])
                    except OSError:
                        continue
                    finally:
                        item.Close()
                    lowered = display.lower()
                    if "lceda" in lowered or "easyeda" in lowered or "嘉立创" in display:
                        for exe in ("lceda-pro.exe", "easyeda-pro.exe"):
                            p = Path(location) / exe
                            if p.exists():
                                yield p
                except OSError:
                    continue
        finally:
            key.Close()


def find_cli(explicit: str | os.PathLike[str] | None = None) -> Path:
    """Find the desktop CLI executable.

    Priority: explicit argument, environment variable, PATH, registry, common
    install locations.
    """
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    for env_name in ("BOARDPACT_EDA_CLI", "LCEDA_PRO_CLI", "EASYEDA_PRO_CLI"):
        env = os.environ.get(env_name)
        if env:
            candidates.append(Path(env))
    for name in ("lceda-pro", "easyeda-pro"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    candidates.extend(_registry_candidates())
    candidates.extend(Path(p) for p in _COMMON_WINDOWS_PATHS)

    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate
    raise EasyEDAError(
        "未找到 lceda-pro / easyeda-pro 可执行文件。\n"
        "请安装嘉立创EDA专业版桌面客户端（V4.1.70+，推荐 4.1.118+），"
        "或用 --eda-cli 指定路径，或设置环境变量 BOARDPACT_EDA_CLI。"
    )


# ---------------------------------------------------------------------------
# Thin JSON wrapper around the CLI
# ---------------------------------------------------------------------------


def _extract_json(stdout: str) -> dict[str, Any]:
    """Parse the JSON envelope emitted by the CLI.

    Diagnostics may be printed before the envelope; the envelope itself is a
    single JSON object.  Try the whole output first, then line-by-line from the
    first line that starts with '{'.
    """
    text = stdout.strip()
    if not text:
        raise EasyEDAError("EasyEDA CLI 返回了空输出")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for idx, line in enumerate(text.splitlines()):
        if line.lstrip().startswith("{"):
            candidate = "\n".join(text.splitlines()[idx:])
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
    raise EasyEDAError(f"无法解析 EasyEDA CLI 输出：{text[:500]}")


class EasyEDA:
    def __init__(self, cli: str | os.PathLike[str] | None = None, *, verbose: bool = False):
        self.cli = find_cli(cli)
        self.verbose = verbose

    # -- low level ---------------------------------------------------------
    def _run(self, args: list[str], *, timeout: float = 120.0) -> dict[str, Any]:
        cmd = [str(self.cli), *args]
        if self.verbose:
            print("+", " ".join(cmd), file=sys.stderr)
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:  # pragma: no cover - environment dependent
            raise EasyEDAError(f"EasyEDA CLI 超时（{timeout:.0f}s）：{' '.join(args)}") from exc
        if proc.stderr and self.verbose:
            print(proc.stderr.strip(), file=sys.stderr)
        out = proc.stdout
        if not out.strip():
            raise EasyEDAError(
                f"EasyEDA CLI 无输出（exit={proc.returncode}）：{' '.join(args)}\n{proc.stderr[:800]}"
            )
        return _extract_json(out)

    def _ok_value(self, envelope: dict[str, Any], what: str) -> Any:
        if not envelope.get("ok"):
            err = envelope.get("error") or envelope
            raise EasyEDAError(f"{what} 失败：{json.dumps(err, ensure_ascii=False)}")
        return envelope.get("value")

    def version(self) -> str:
        proc = subprocess.run(
            [str(self.cli), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        first = (proc.stdout or proc.stderr).strip().splitlines()
        return first[0].strip() if first else "unknown"

    # -- session -----------------------------------------------------------
    def open(self, project: str | os.PathLike[str], *, headless: bool = True) -> str:
        path = Path(project).resolve()
        if path.is_dir():
            candidates = sorted(path.glob("*.eprj3"))
            if len(candidates) == 1:
                path = candidates[0]
            elif len(candidates) > 1:
                raise EasyEDAError(f"目录中存在多个 .eprj3 工程，请显式指定：{[c.name for c in candidates]}")
            else:
                raise EasyEDAError(f"目录中没有 .eprj3 工程文件：{path}")
        args = ["open", "--path", str(path), "--headless", "true" if headless else "false"]
        env = self._run(args, timeout=180)
        value = self._ok_value(env, "打开工程")
        session = (value or {}).get("sessionId")
        if not session:
            raise EasyEDAError(f"打开工程未返回 sessionId：{value}")
        return str(session)

    def invoke(self, session: str, code: str, *, timeout_ms: int = 120000) -> Any:
        env = self._run(
            [
                "invoke",
                "--session",
                session,
                "--code",
                code,
                "--timeout",
                str(timeout_ms),
            ],
            timeout=timeout_ms / 1000.0 + 45,
        )
        return self._ok_value(env, "执行编辑器脚本")

    def close(self, session: str) -> None:
        try:
            self._run(
                ["session", "close", "--session", session, "--destroy", "true"],
                timeout=30,
            )
        except Exception:
            # Cleanup must never mask the original error.
            pass

    def wait_ready(self, session: str, *, timeout_s: float = 60.0) -> None:
        deadline = time.time() + timeout_s
        last = None
        while time.time() < deadline:
            try:
                state = self.invoke(
                    session,
                    "try { return await eda.dmt_Project.getReadyState(); } catch(e) { return 'ERR:' + String(e); }",
                    timeout_ms=10000,
                )
                last = state
                if state == "ready":
                    return
            except EasyEDAError:
                pass
            time.sleep(0.5)
        raise EasyEDAError(f"工程未在 {timeout_s:.0f}s 内就绪（last={last!r}）")

    def pages(self, session: str) -> list[dict[str, Any]]:
        code = """
const out = [];
try {
  const list = await eda.dmt_Schematic.getAllSchematicPagesInfo();
  for (const p of (list || [])) out.push({name: p.name, uuid: p.uuid});
} catch (e) {}
if (!out.length) {
  try {
    const info = await eda.dmt_Project.getCurrentProjectInfo();
    for (const item of (info && info.data) || []) {
      for (const p of (item.page || [])) out.push({name: p.name, uuid: p.uuid});
    }
  } catch (e) {}
}
return out;
"""
        value = self.invoke(session, code, timeout_ms=15000)
        return value if isinstance(value, list) else []

    def wait_pages(self, session: str, *, timeout_s: float = 60.0) -> list[dict[str, Any]]:
        """The project tree is refreshed asynchronously after opening."""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                pages = self.pages(session)
                if pages:
                    return pages
            except EasyEDAError:
                pass
            time.sleep(0.5)
        raise EasyEDAError(f"工程打开后 {timeout_s:.0f}s 内仍未发现原理图页")

    # -- high level --------------------------------------------------------
    def extract_netlist(self, project: str | os.PathLike[str], *, headless: bool = True) -> dict[str, Any]:
        """Open *project*, export the JLCEDA netlist of every schematic page."""
        session = self.open(project, headless=headless)
        try:
            self.wait_ready(session)
            pages = self.wait_pages(session)
            merged: dict[str, Any] = {"version": None, "components": {}}
            for page in pages:
                uuid = str(page.get("uuid") or "")
                if not uuid:
                    continue
                code = f"""
const tab = await eda.dmt_EditorControl.openDocument({json.dumps(uuid)});
if (tab) {{
  await eda.dmt_EditorControl.waitForDocumentReady(tab);
  try {{ await eda.sch_Document.waitForAllDocsConsistent(); }} catch (e) {{}}
}}
const text = await eda.sch_Netlist.getNetlist('JLCEDA');
if (!text) return null;
return JSON.parse(text);
"""
                one = self.invoke(session, code, timeout_ms=180000)
                if not isinstance(one, dict):
                    continue
                if not merged["version"]:
                    merged["version"] = one.get("version")
                for key, comp in (one.get("components") or {}).items():
                    # Netlist keys are only unique inside one page (gge1, gge2, ...).
                    # Scope them by page UUID so multi-page projects do not overwrite.
                    merged_key = key
                    if merged_key in merged["components"]:
                        merged_key = f"{uuid}:{key}"
                    props = comp.setdefault("props", {})
                    props["__pageUuid"] = uuid
                    merged["components"][merged_key] = comp
            if not merged["components"]:
                raise EasyEDAError("网表为空：项目可能没有原理图，或原理图尚未保存")
            return merged
        finally:
            self.close(session)
