#!/usr/bin/env bash
# BoardPact end-to-end demo (Git Bash / Linux / macOS)
set -euo pipefail
cd "$(dirname "$0")/.."

python -m boardpact probe demo/board/prompt-badge-4layer \
  --firmware demo/badge-firmware \
  --contract-out demo/badge.contract.json \
  --format html -o demo/report.html || true

echo
echo "Broken firmware report: demo/report.html"

python -m boardpact check \
  --contract demo/badge.contract.json \
  --firmware demo/badge-firmware-fixed \
  --format text
