"""
DE: Die Kontaktadresse darf im Quelltext/Repo nirgends als zusammenhängender
    Text oder mailto stehen, muß aber zur Laufzeit richtig entstehen.
    Erzeugte PDFs (Release-Ordner der aktuellen Version) werden mitgeprüft,
    wenn es sie gibt und PyMuPDF installiert ist.
EN: The contact address must never appear in the source/repo as contiguous
    text or mailto, but must be assembled correctly at run time. Generated
    PDFs (release folder of the current version) are checked too if they
    exist and PyMuPDF is installed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "werkzeuge"))

import adresse_pruefen  # noqa: E402
from diskettenretter import info, kontakt  # noqa: E402


def test_adresse_entsteht_zur_laufzeit():
    a = kontakt.adresse()
    name, _, domain = a.partition(chr(64))
    assert name and domain.endswith(".de") and " " not in a
    assert kontakt.mailto() == "mail" + "to:" + a
    assert a in kontakt.link_html()
    # DE: Über-Fenster-Text nutzt das Modul. EN: About text uses the module.
    quelle = (WURZEL / "diskettenretter" / "gui" / "hauptfenster.py").read_text(encoding="utf-8")
    assert "kontakt.link_html()" in quelle
    assert not hasattr(info, "KONTAKT")


def test_repo_ohne_adresse():
    funde = adresse_pruefen.repo_pruefen(WURZEL)
    assert funde == [], funde


def test_pdfs_ohne_adresse():
    pytest.importorskip("pymupdf")
    doku = WURZEL / f"Release_{info.VERSION}" / "Dokumentation"
    pdfs = sorted(doku.glob("*.pdf")) if doku.is_dir() else []
    if not pdfs:
        pytest.skip("keine erzeugten PDFs / no generated PDFs")
    for pdf in pdfs:
        assert adresse_pruefen.pdf_pruefen(pdf) == [], pdf.name


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__), "-q"]))
