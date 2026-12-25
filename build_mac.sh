#!/bin/bash
# DE: Baut "Diskettenretter.app" und "Diskettenretter Ver. <x.y> Mac.dmg".
#     Aufruf: ./build_mac.sh
#     Signiert wird in GENAU EINEM codesign-Aufruf am Ende (jede Nutzung des
#     privaten Schlüssels kann eine Schlüsselbund-Abfrage auslösen -- beim
#     ersten Mal „Immer erlauben“ wählen, sonst fragt macOS je eingebetteter
#     Datei). Identität: Umgebungsvariable DISKETTENRETTER_CODESIGN_IDENTITAET,
#     Vorgabe "8818freak Codesign"; fehlt sie, bleibt die App ad-hoc signiert.
# EN: Builds "Diskettenretter.app" and "Diskettenretter Ver. <x.y> Mac.dmg".
#     Run: ./build_mac.sh
#     Signing happens in EXACTLY ONE codesign call at the end (every use of
#     the private key may trigger a keychain prompt -- choose "Always Allow"
#     the first time, otherwise macOS asks per embedded file). Identity: env
#     var DISKETTENRETTER_CODESIGN_IDENTITAET, default "8818freak Codesign";
#     without it the app stays ad-hoc signed.

set -euo pipefail
cd "$(dirname "$0")"

APPNAME="Diskettenretter"
BUNDLE_ID="de.telefonanleitungen.diskettenretter"
IDENTITAET="${DISKETTENRETTER_CODESIGN_IDENTITAET:-8818freak Codesign}"

if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
# DE: Immer "python -m …" statt Startskripten (Pfade brechen beim Verschieben).
# EN: Always "python -m …" instead of launcher scripts (paths break on move).
PY="$(pwd)/.venv/bin/python"
"$PY" -m pip install -q -r requirements.txt pyinstaller==6.22.2

VERSION=$(sed -n 's/^VERSION *= *"\([^"]*\)".*/\1/p' diskettenretter/info.py)
case "$VERSION" in *.*.0) KURZ="${VERSION%.0}";; *) KURZ="$VERSION";; esac

echo "Symbol erzeugen / creating icon ..."
"$PY" werkzeuge/symbol_erzeugen.py

echo "Baue / building $APPNAME $VERSION ..."
rm -rf build "dist/$APPNAME.app"
# DE: --specpath build: die Spec landet in build/ (Diskettenretter.spec bleibt
#     unberührt); deshalb absolute Pfade.
# EN: --specpath build: the spec goes to build/ (Diskettenretter.spec stays
#     untouched); hence absolute paths.
"$PY" -m PyInstaller --noconfirm --windowed --name "$APPNAME" --specpath build \
  --osx-bundle-identifier "$BUNDLE_ID" \
  --icon "$(pwd)/diskettenretter/bilder/symbol.icns" \
  --add-data "$(pwd)/diskettenretter/bilder:diskettenretter/bilder" \
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtQml \
  --exclude-module PySide6.QtQuick --exclude-module PySide6.Qt3DCore \
  --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtPdf \
  "$(pwd)/Diskettenretter.py"

# DE: Versionsnummer + Copyright ins Info.plist. EN: version + copyright into Info.plist.
PLIST="dist/$APPNAME.app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :CFBundleVersion string $VERSION" "$PLIST" 2>/dev/null || \
  /usr/libexec/PlistBuddy -c "Set :CFBundleVersion $VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :NSHumanReadableCopyright string © 2026 Mathias Herbers (8818freak), GPL-3.0" "$PLIST" 2>/dev/null || true

if [ "${OHNE_SIGNATUR:-0}" != "1" ] && security find-certificate -c "$IDENTITAET" >/dev/null 2>&1; then
  echo "Signiere (ein Durchgang) / signing (single pass) mit \"$IDENTITAET\" ..."
  codesign --force --deep --sign "$IDENTITAET" --identifier "$BUNDLE_ID" "dist/$APPNAME.app"
  codesign --verify --deep --strict "dist/$APPNAME.app" && echo "Signatur geprueft / signature verified."
else
  # DE: Info.plist wurde oben geändert -> ad-hoc neu signieren (kein Schlüsselbund nötig).
  # EN: Info.plist was changed above -> re-sign ad hoc (no keychain needed).
  codesign --force --deep --sign - --identifier "$BUNDLE_ID" "dist/$APPNAME.app"
  echo "HINWEIS: ohne eigene Signatur (ad-hoc) / NOTE: ad-hoc signature only."
fi

DMGNAME="$APPNAME Ver. $KURZ Mac.dmg"
rm -rf dist/dmg_tmp "dist/$DMGNAME"
mkdir -p dist/dmg_tmp
cp -R "dist/$APPNAME.app" dist/dmg_tmp/
ln -s /Applications dist/dmg_tmp/Applications
hdiutil create -volname "$APPNAME" -srcfolder dist/dmg_tmp -ov -format UDZO "dist/$DMGNAME" >/dev/null
rm -rf dist/dmg_tmp
echo "Fertig / done: dist/$APPNAME.app, dist/$DMGNAME"
