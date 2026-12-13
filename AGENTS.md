# AGENTS.md — BoardPact repository guide

This repository contains **BoardPact（板约）**, a firmware–hardware contract audit tool for JLCEDA Pro / EasyEDA Pro `.eprj3` projects.

## When working in this repo

1. Read `README.md` first, then `skills/boardpact/SKILL.md` if you are an AI coding assistant.
2. Core code lives in `boardpact/`:
   - `easyeda.py` — lceda-pro CLI adapter
   - `contract.py` — netlist → board contract
   - `firmware.py` — firmware source scanner
   - `rules.py` — deterministic audit rules
   - `report.py` — text/Markdown/HTML/JSON/SARIF renderers
   - `mcp_server.py` — dependency-free MCP stdio server
3. Run tests before submitting:

   ```bash
   python -m unittest discover -s tests -v
   ```

4. Demo workflow:

   ```bash
   python -m boardpact probe demo/board/prompt-badge-4layer \
     --firmware demo/badge-firmware --format html -o demo/report.html
   ```

5. Do not modify `demo/board/prompt-badge-4layer/**`; it is a reference `.eprj3` project used as a fixture.
6. MCU rule extensions go in `boardpact/data/mcus.json`.
