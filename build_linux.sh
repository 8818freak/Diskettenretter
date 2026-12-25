#!/bin/bash
# DE: Baut eine eigenständige Linux-Version (Ordner dist/Diskettenretter).
#     Lesezugriff auf /dev/fd0 bzw. /dev/sdX braucht Gruppe "disk"/"floppy".
# EN: Builds a standalone Linux version (folder dist/Diskettenretter).
#     Reading /dev/fd0 or /dev/sdX needs group "disk"/"floppy".
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
PY="$(pwd)/.venv/bin/python"
"$PY" -m pip install -q -r requirements.txt pyinstaller==6.22.2
"$PY" werkzeuge/symbol_erzeugen.py
"$PY" -m PyInstaller --noconfirm --windowed --name Diskettenretter \
  --add-data "diskettenretter/bilder:diskettenretter/bilder" Diskettenretter.py
echo "Fertig / done: dist/Diskettenretter/"
