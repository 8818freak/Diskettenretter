"""
DE: Kerntests ohne Hardware: simulierte Laufwerke mit schwachen, kippenden
    und harten Fehlersektoren; FAT12-Abbild wird synthetisch erzeugt.
EN: Core tests without hardware: simulated drives with weak, bit-flipping
    and hard error sectors; the FAT12 image is synthesised.
Aufruf / run:  .venv/bin/python -m pytest -q tests   (oder / or: python tests/test_kern.py)
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import struct
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from diskettenretter.core import fat, sprache
from diskettenretter.core.bericht import analysieren, exportieren, name_vorschlag
from diskettenretter.core.laufwerke import KeinDiskettenlaufwerk, SimZugriff, groesse_pruefen
import functools

from diskettenretter.core.leser import Einstellungen as _Einstellungen
from diskettenretter.core.leser import Leser

# DE: In Tests ohne Bus-Pausen (sonst minutenlang). EN: no bus pauses in tests.
Einstellungen = functools.partial(_Einstellungen, pause_ms=0, fehlerpause_ms=0)
from diskettenretter.core.sitzung import Sitzung, Zustand


def fat12_abbild(dateien: dict[str, bytes], label=b"TESTDISK   ", geloescht=None):
    """DE: Minimales 1,44-MB-FAT12-Abbild mit Stammdateien und einem Ordner.
    EN: Minimal 1.44 MB FAT12 image with root files and one directory."""
    img = bytearray(1474560)
    bs = bytearray(512)
    bs[0:3] = b"\xEB\x3C\x90"
    bs[3:11] = b"MSDOS5.0"
    struct.pack_into("<HBHBHHBHHHII", bs, 11, 512, 1, 1, 2, 224, 2880, 0xF0, 9, 18, 2, 0, 0)
    bs[36] = 0
    bs[38] = 0x29
    struct.pack_into("<I", bs, 39, 0x12345678)
    bs[43:54] = label
    bs[54:62] = b"FAT12   "
    bs[510:512] = b"\x55\xAA"
    img[0:512] = bs
    fatt = [0xFF0, 0xFFF] + [0] * 3000
    stamm = bytearray()
    stamm += label + b"\x08" + bytes(20)
    naechster = [2]
    datum = ((2001 - 1980) << 9) | (5 << 5) | 17
    zeit = (13 << 11) | (37 << 5) | 21

    def schreibe(daten: bytes) -> int:
        if not daten:
            return 0
        n = (len(daten) + 511) // 512
        start = naechster[0]
        for i in range(n):
            c = start + i
            fatt[c] = c + 1 if i < n - 1 else 0xFFF
            off = (33 + c - 2) * 512
            stueck = daten[i * 512:(i + 1) * 512]
            img[off:off + len(stueck)] = stueck
        naechster[0] += n
        return start

    def eintrag(name83: bytes, attr: int, start: int, groesse: int) -> bytes:
        return name83 + bytes([attr]) + bytes(10) + struct.pack("<HHHI", zeit, datum, start, groesse)

    ordner_inhalt = {k.split("/", 1)[1]: v for k, v in dateien.items() if "/" in k}
    for k, v in dateien.items():
        if "/" in k:
            continue
        b, _, e = k.partition(".")
        stamm += eintrag(b.ljust(8).encode() + e.ljust(3).encode(), 0x20, schreibe(v), len(v))
    if ordner_inhalt:
        unter = bytearray()
        unter += eintrag(b".          ", 0x10, 0, 0) + eintrag(b"..         ", 0x10, 0, 0)
        for k, v in ordner_inhalt.items():
            b, _, e = k.partition(".")
            unter += eintrag(b.ljust(8).encode() + e.ljust(3).encode(), 0x20, schreibe(v), len(v))
        start = schreibe(bytes(unter) + bytes(512 - len(unter) % 512))
        stamm += eintrag(b"UNTER      ", 0x10, start, 0)
    if geloescht:
        start = naechster[0] + 5
        for i in range((len(geloescht) + 511) // 512):
            off = (33 + start + i - 2) * 512
            img[off:off + 512] = geloescht[i * 512:(i + 1) * 512].ljust(512, b"\0")
        stamm += eintrag(b"\xe5ELOESCHTXT", 0x20, start, len(geloescht))
    img[19 * 512:19 * 512 + len(stamm)] = stamm
    fb = bytearray(9 * 512)
    for n in range(0, 3000, 2):
        a, b = fatt[n], fatt[n + 1]
        o = n * 3 // 2
        if o + 2 < len(fb):
            fb[o] = a & 0xFF
            fb[o + 1] = (a >> 8) | ((b & 0xF) << 4)
            fb[o + 2] = b >> 4
    img[512:512 + len(fb)] = fb
    img[512 + len(fb):512 + 2 * len(fb)] = fb
    return bytes(img)


GROSS = os.urandom(300 * 512 + 123)
DATEIEN = {"SYS1.CAB": GROSS, "README.TXT": b"Hallo Diskette\r\n" * 10, "UNTER/IN.DAT": b"x" * 3000}


def _lesen(zugriff, einst=None, lw="sim:A", sitzung=None):
    s = sitzung or Sitzung(zugriff.groesse, (einst or Einstellungen()).bestaetigung)
    Leser(s, zugriff, lw, einst or Einstellungen(max_versuche=30)).ausfuehren()
    return s


def test_sicherheitspruefung():
    for g in (0, 1000, 1474561, 4 * 1024 ** 3, 500 * 1024 ** 3):
        try:
            groesse_pruefen(g)
        except KeinDiskettenlaufwerk:
            continue
        raise AssertionError(g)
    groesse_pruefen(1474560)


def test_fehlerfrei_exakt():
    img = fat12_abbild(DATEIEN)
    s = _lesen(SimZugriff(img))
    assert s.zaehlung()[Zustand.GUT] == 2880
    assert s.abbild() == img
    fs = fat.lesen(s.format, s.sektor_daten, s.zustand)
    namen = {e.pfad: e for e in fs.eintraege}
    assert fs.label == "TESTDISK"
    assert fat.datei_inhalt(namen["SYS1.CAB"], lambda l: img[l * 512:(l + 1) * 512]) == GROSS
    assert "UNTER/IN.DAT" in namen and namen["UNTER/IN.DAT"].groesse == 3000
    assert namen["README.TXT"].datum == dt.datetime(2001, 5, 17, 13, 37, 42)


def test_schwach_hart_kippend():
    img = fat12_abbild(DATEIEN)
    # DE: SYS1.CAB beginnt bei Cluster 2 = LBA 33; Block 279 = LBA 312.
    # EN: SYS1.CAB starts at cluster 2 = LBA 33; block 279 = LBA 312.
    z = SimZugriff(img, hart={100}, schwach={312}, kippend={200: 0.02}, manchmal={250: 0.5})
    s = _lesen(z, Einstellungen(max_versuche=40))
    assert s.zustand(100) == Zustand.UNLESBAR
    assert s.zustand(312) == Zustand.UNSICHER
    assert s.zustand(250) == Zustand.GUT                       # DE: durch Wiederholung bestätigt
    assert s.ergebnis(250).daten == img[250 * 512:251 * 512]
    e200 = s.ergebnis(200)
    assert e200.zustand == Zustand.UNSICHER
    # DE: Mehrheitsentscheid stellt die Originaldaten (nahezu) wieder her.
    # EN: majority vote (nearly) restores the original data.
    falsch = sum(1 for a, b in zip(e200.daten, img[200 * 512:201 * 512]) if a != b)
    assert falsch <= 2, falsch
    a = analysieren(s)
    b = a.betroffen["SYS1.CAB"]
    bloecke = {blk for blk, lba, zs in b.bloecke}
    assert {279, 100 - 33, 200 - 33, }.issubset(bloecke), bloecke


def test_fat_zweite_kopie():
    img = bytearray(fat12_abbild(DATEIEN))
    # DE: Erste FAT kaputt (harter Fehler) -> zweite Kopie wird benutzt.
    z = SimZugriff(bytes(img), hart={1})
    s = _lesen(z, Einstellungen(max_versuche=3))
    fs = fat.lesen(s.format, s.sektor_daten, s.zustand)
    e = {x.pfad: x for x in fs.eintraege}["SYS1.CAB"]
    assert not e.probleme and len(e.sektoren) == 301


def test_zwei_laufwerke_und_sitzung():
    img = fat12_abbild(DATEIEN)
    s = _lesen(SimZugriff(img, schwach={500}), Einstellungen(max_versuche=5), "sim:A")
    assert s.zustand(500) == Zustand.UNSICHER
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "x.drsitzung")
        s.speichern(p)
        s2 = Sitzung.laden(p)
    assert s2.zustand(500) == Zustand.UNSICHER and s2.zaehlung() == s.zaehlung()
    vorher = len(s2.durchgaenge)
    # DE: Laufwerk B liest den Sektor sauber -> zusammengeführt bestätigt,
    #     andere Spuren werden nicht neu gelesen.
    zb = SimZugriff(img)
    _lesen(zb, Einstellungen(max_versuche=5), "sim:B", s2)
    assert s2.zustand(500) == Zustand.GUT and s2.ergebnis(500).daten == img[500 * 512:501 * 512]
    assert zb.lesezugriffe < 20, zb.lesezugriffe
    assert set(s2.laufwerke) == {"sim:A", "sim:B"} and len(s2.durchgaenge) > vorher


def test_export_zip():
    for sp in ("de", "en"):
        sprache.setzen(sp)
        img = fat12_abbild(DATEIEN, geloescht=b"geheim" * 100)
        s = _lesen(SimZugriff(img, schwach={312}, hart={2000}), Einstellungen(max_versuche=5))
        with tempfile.TemporaryDirectory() as td:
            notiz = os.path.join(td, "Hinweis.txt")
            with open(notiz, "w") as f:
                f.write("Beschriftung: Testdiskette")
            erg = exportieren(s, os.path.join(td, "aus"), geloeschte=True, beigaben=[notiz])
            assert os.path.basename(erg["zip"]) == "TESTDISK.zip"
            with zipfile.ZipFile(erg["zip"]) as zf:
                namen = zf.namelist()
                bericht = zf.read("Pruefbericht.txt" if sp == "de" else "Report.txt").decode()
                basis = "TESTDISK"
                # DE: Diskettenordner enthält NUR Diskettendateien. EN: only floppy files.
                assert {n.split("/")[1] for n in namen if n.startswith("TESTDISK/") and n.count("/") >= 1
                        and n.split("/")[1]} == {"SYS1.CAB", "README.TXT", "UNTER"}
                assert ("Beigaben/" if sp == "de" else "Extras/") + "Hinweis.txt" in namen
                assert f"{basis}/README.TXT" in namen and f"{basis}/UNTER/IN.DAT" in namen
                assert zf.getinfo(f"{basis}/README.TXT").date_time == (2001, 5, 17, 13, 37, 42)
                assert ("Geloescht/" if sp == "de" else "Deleted/") + "_ELOESCH.TXT" in namen
                assert zf.read(f"{basis}/README.TXT") == DATEIEN["README.TXT"]
                assert "TESTDISK.img" in namen and "konfidenz.bin" in namen
                assert "SYS1.CAB" in bericht and "279" in bericht
                assert hashlib.sha256(zf.read(f"{basis}/README.TXT")).hexdigest() in bericht
                assert len(zf.read("TESTDISK.img")) == 1474560
    sprache.setzen("de")


def test_kein_dateisystem():
    s = _lesen(SimZugriff(os.urandom(737280)), Einstellungen(max_versuche=1))
    assert name_vorschlag(s).startswith("Diskette_")
    with tempfile.TemporaryDirectory() as td:
        erg = exportieren(s, td)
        assert os.path.exists(erg["zip"])


def test_bootsektor_defekt():
    """DE: Bootsektor unlesbar -> Standardwerte, Dateien trotzdem da.
    EN: boot sector unreadable -> defaults, files still there."""
    img = fat12_abbild(DATEIEN)
    s = _lesen(SimZugriff(img, hart={0}), Einstellungen(max_versuche=2))
    a = analysieren(s)
    assert a.fs is not None and not a.fs.bpb.aus_bootsektor
    assert "SYS1.CAB" in {e.pfad for e in a.fs.eintraege}


def test_haengen_zeitlimit_und_abbruch():
    """DE: Hängende Lesung -> eigenes Zeitlimit greift; Abbrechen wirkt sofort.
    EN: hanging read -> own time limit applies; cancel works immediately."""
    import threading
    import time
    img = fat12_abbild(DATEIEN)
    z = SimZugriff(img, haengen={600: 3.0})
    e = Einstellungen(max_versuche=1, zeitlimit=0.5, fehlerpause_ms=0, pause_ms=0, spurweise=False,
                      schnell_durchgaenge=1)
    s = Sitzung(z.groesse, 3)
    t0 = time.monotonic()
    Leser(s, z, "sim:A", e).ausfuehren()
    assert s.zustand(600) == Zustand.UNLESBAR
    # DE: Abbrechen während einer hängenden Lesung. EN: cancel during a hanging read.
    z2 = SimZugriff(img, haengen={0: 30.0})
    ab = threading.Event()
    threading.Timer(0.3, ab.set).start()
    t0 = time.monotonic()
    ok = Leser(Sitzung(z2.groesse, 3), z2, "sim:A", Einstellungen(zeitlimit=60), abbruch=ab).ausfuehren()
    assert not ok and time.monotonic() - t0 < 2.0



def test_abbild_oeffnen_und_zip_name():
    img = fat12_abbild(DATEIEN)
    s = Sitzung.aus_abbild(img, "test.img")
    assert s.zaehlung()[Zustand.GUT] == 2880 and s.abbild() == img
    with tempfile.TemporaryDirectory() as td:
        erg = exportieren(s, td, name="Mein eigener Name")
        assert os.path.basename(erg["zip"]) == "Mein eigener Name.zip" and erg["ordner"] == "TESTDISK"
        with zipfile.ZipFile(erg["zip"]) as zf:
            assert "TESTDISK/SYS1.CAB" in zf.namelist()
            assert zf.read("TESTDISK/SYS1.CAB") == GROSS



def test_updatepruefung():
    """DE: Neuere Version erkannt; Fehler/404 still None. EN: newer version; errors -> None."""
    import io
    import json
    from unittest import mock
    from diskettenretter.core import update

    def antwort(tag):
        return mock.MagicMock(__enter__=lambda s: io.BytesIO(json.dumps(
            {"tag_name": tag, "html_url": "https://github.com/x"}).encode()), __exit__=lambda *a: False)

    with mock.patch("urllib.request.urlopen", return_value=antwort("1.0.0")):
        assert update.neueste_version_pruefen().version == "1.0.0"
    with mock.patch("urllib.request.urlopen", return_value=antwort("0.9.0")):
        assert update.neueste_version_pruefen() is None
    with mock.patch("urllib.request.urlopen", side_effect=OSError("404")):
        assert update.neueste_version_pruefen() is None


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
