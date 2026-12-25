#!/usr/bin/env python3
"""
DE: Prüft, daß die Kontaktadresse nirgends als zusammenhängender Text oder
    mailto-Link steht (Schutz vor Adresssammlern):
      - im Projektordner (alle Textdateien, ohne .venv*/build/dist/.git und
        ohne alte Release_*-Ordner),
      - in angegebenen PDFs: Textauszug (PyMuPDF und, falls vorhanden,
        pdftotext), alle Objekte/Ströme dekomprimiert (PyMuPDF) und die rohen
        Bytes nach "qpdf --qdf --object-streams=disable" (falls vorhanden),
      - in angegebenen Ordnern: alle Dateien darin (PDFs wie oben).
    Die Suchmuster werden selbst erst zur Laufzeit zusammengesetzt, damit
    dieses Skript sich nicht selbst findet.
    Aufruf: python werkzeuge/adresse_pruefen.py [PDF oder Ordner ...]
    Rückgabewert 0 = sauber, 1 = Fund.
EN: Checks that the contact address appears nowhere as contiguous text or
    mailto link (protection against address harvesters): in the project
    folder, in given PDFs (text extraction, all decompressed objects and the
    raw bytes after qpdf --qdf) and in given folders. Patterns are assembled
    at run time so this script does not find itself.
    Usage: python werkzeuge/adresse_pruefen.py [PDF or folder ...]
    Exit code 0 = clean, 1 = found.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
AUSLASSEN = {".git", ".venv", ".venv_win", "build", "dist", "__pycache__", ".pytest_cache"}


def muster() -> list[bytes]:
    """DE: Verbotene Byte-Folgen (klein geschrieben verglichen).
    EN: Forbidden byte sequences (compared in lower case)."""
    name = "telefon" + "mann"
    domain = "telefon" + "anleitungen"
    return [name.encode(), (chr(64) + domain).encode(), ("mail" + "to:").encode()]


def _treffer(daten: bytes) -> list[str]:
    klein = daten.lower()
    return [m.decode() for m in muster() if m in klein]


def repo_pruefen(wurzel: Path = WURZEL) -> list[str]:
    """DE: Alle Dateien im Projekt (ohne Build-/Umgebungs-/Release-Ordner).
    EN: All files in the project (without build/env/release folders)."""
    funde = []
    for pfad in sorted(wurzel.rglob("*")):
        teile = pfad.relative_to(wurzel).parts
        if any(t in AUSLASSEN or t.startswith("Release_") for t in teile) or not pfad.is_file():
            continue
        if pfad.suffix.lower() == ".pdf":
            funde += pdf_pruefen(pfad)
            continue
        try:
            daten = pfad.read_bytes()
        except OSError:
            continue
        for m in _treffer(daten):
            funde.append(f"{pfad.relative_to(wurzel)}: {m}")
    return funde


def pdf_pruefen(pfad: Path) -> list[str]:
    """DE: Textauszug + dekomprimierte Objekte + qpdf-Rohbytes.
    EN: text extraction + decompressed objects + qpdf raw bytes."""
    funde = []
    try:
        import pymupdf
    except ImportError:  # pragma: no cover
        import fitz as pymupdf
    doc = pymupdf.open(pfad)
    text = "".join(seite.get_text() for seite in doc)
    funde += [f"{pfad.name}: Text enthält {m}" for m in _treffer(text.encode())]
    roh = []
    for xref in range(1, doc.xref_length()):
        roh.append(doc.xref_object(xref, compressed=False).encode("latin-1", "replace"))
        if doc.xref_is_stream(xref):
            try:
                roh.append(doc.xref_stream(xref) or b"")
            except Exception:  # noqa: BLE001 -- defekter Strom / broken stream
                pass
    roh.append(str(doc.metadata).encode())
    roh.append(str(doc.get_toc()).encode())
    for seite in doc:
        roh.append(str(seite.get_links()).encode())
    doc.close()
    funde += [f"{pfad.name}: Objekte enthalten {m}" for m in _treffer(b"\n".join(roh))]
    if shutil.which("qpdf"):
        with tempfile.TemporaryDirectory() as tmp:
            qdf = Path(tmp) / "qdf.pdf"
            subprocess.run(["qpdf", "--qdf", "--object-streams=disable", str(pfad), str(qdf)],
                           capture_output=True, check=False)
            if qdf.exists():
                funde += [f"{pfad.name}: qpdf-Rohbytes enthalten {m}" for m in _treffer(qdf.read_bytes())]
    if shutil.which("pdftotext"):
        aus = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pfad), "-"], capture_output=True, check=False)
        funde += [f"{pfad.name}: pdftotext enthält {m}" for m in _treffer(aus.stdout)]
    return funde


def ordner_pruefen(ordner: Path) -> list[str]:
    funde = []
    for pfad in sorted(ordner.rglob("*")):
        if not pfad.is_file() or pfad.name.startswith("._"):
            continue
        if pfad.suffix.lower() == ".pdf":
            funde += pdf_pruefen(pfad)
        elif pfad.suffix.lower() in (".dmg", ".zip", ".gz", ".exe", ".jpg", ".png"):
            continue
        else:
            funde += [f"{pfad}: {m}" for m in _treffer(pfad.read_bytes())]
    return funde


def main(argv: list[str]) -> int:
    funde = repo_pruefen()
    for arg in argv:
        p = Path(arg)
        funde += ordner_pruefen(p) if p.is_dir() else pdf_pruefen(p)
    for f in funde:
        print("FUND / FOUND:", f)
    if not funde:
        print("Sauber / clean: keine Adresse gefunden / no address found.")
    return 1 if funde else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
