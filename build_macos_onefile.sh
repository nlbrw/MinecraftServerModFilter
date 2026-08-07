#!/usr/bin/env bash
set -euo pipefail
SCRIPT_PATH="${1:-./modrinth_server_filter_gui.py}"
OUT_DIR="${2:-./build-artifacts/macos}"
python3 -m pip install --upgrade pyinstaller
python3 -m PyInstaller --noconfirm --onefile --windowed --name modrinth-server-filter-gui --distpath "$OUT_DIR" "$SCRIPT_PATH"
echo "Built: $OUT_DIR/modrinth-server-filter-gui"
