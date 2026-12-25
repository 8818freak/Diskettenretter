"""
DE: Sitzung = alles, was über eine Diskette bisher gelesen wurde: jede
    einzelne Lesung jedes Sektors (dedupliziert nach Inhalt), getrennt nach
    Laufwerk, plus Lesefehler. Daraus wird per Abstimmung der Zustand jedes
    Sektors bestimmt:

    * GUT       -- mindestens ``bestaetigung`` (z. B. 3) Lesungen lieferten
                   byte-genau denselben Inhalt und dieser Inhalt ist der
                   häufigste.
    * UNSICHER  -- es gibt Daten, aber keine ausreichende Übereinstimmung.
                   Das Ergebnis ist eine bitweise Mehrheitsentscheidung, je
                   Byte mit Konfidenz (Anteil der Lesungen, die genau dieses
                   Byte lieferten).
    * UNLESBAR  -- nur Lesefehler, keine Daten.
    * UNGELESEN -- noch nie versucht.

    Hintergrund: USB-UFI-Laufwerke melden bei schwachen Sektoren oft KEINEN
    Fehler mehr, sondern liefern bei jedem Lesen andere Daten. Eine einzelne
    fehlerfreie Lesung beweist daher nichts.

    Sitzungen lassen sich speichern und später fortsetzen (weitere Durchgänge,
    auch mit einem anderen Laufwerk). Dateiformat: gzip-komprimiertes JSON,
    Sektorinhalte base64 -- bewußt kein pickle, damit fremde Sitzungsdateien
    keinen Code ausführen können.

EN: Session = everything read from one floppy so far: every single read of
    every sector (deduplicated by content), split by drive, plus read errors.
    Voting yields each sector's state:

    * GOOD      -- at least ``confirmations`` (e.g. 3) reads returned the
                   byte-identical content, and that content is the most
                   frequent one.
    * UNSURE    -- there is data, but not enough agreement. The result is a
                   bitwise majority vote with a per-byte confidence (share of
                   reads that returned exactly this byte).
    * UNREADABLE -- only read errors, no data.
    * UNREAD    -- never tried.

    Background: USB UFI drives often report NO error for weak sectors any
    more but return different data on every read. A single error-free read
    therefore proves nothing.

    Sessions can be saved and resumed later (more passes, also with another
    drive). File format: gzip-compressed JSON, sector contents base64 --
    deliberately no pickle, so foreign session files cannot execute code.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import time
from dataclasses import dataclass, field
from enum import IntEnum

from .geometrie import SEKTORGROESSE, Format, format_fuer_groesse

SITZUNG_FORMAT_VERSION = 1


class Zustand(IntEnum):
    """DE: Sektorzustand. EN: Sector state."""

    UNGELESEN = 0
    GUT = 1
    UNSICHER = 2
    UNLESBAR = 3


@dataclass
class Variante:
    """DE: Ein bestimmter gelesener Inhalt eines Sektors und wie oft er kam.
    EN: One particular content read from a sector and how often it came."""

    daten: bytes
    anzahl: int = 0
    laufwerke: dict[str, int] = field(default_factory=dict)


@dataclass
class Ergebnis:
    """DE: Abstimmungsergebnis eines Sektors. EN: Voting result of a sector."""

    zustand: Zustand
    daten: bytes                      # DE: bester Schätzwert / EN: best estimate
    konfidenz: bytes | None = None    # DE: je Byte 0..255 (nur UNSICHER) / EN: per byte
    lesungen: int = 0                 # DE: Lesungen mit Daten / EN: reads with data
    fehler: int = 0                   # DE: Lesefehler / EN: read errors
    varianten: int = 0                # DE: verschiedene Inhalte / EN: distinct contents
    beste_anzahl: int = 0             # DE: Häufigkeit des häufigsten Inhalts / EN: top count


class SektorProtokoll:
    """DE: Alle Lesungen eines Sektors. EN: All reads of one sector."""

    __slots__ = ("varianten", "fehler", "_cache", "_cache_b")

    def __init__(self) -> None:
        self.varianten: dict[str, Variante] = {}
        self.fehler: dict[str, int] = {}
        self._cache: Ergebnis | None = None
        self._cache_b = 0

    @property
    def lesungen(self) -> int:
        return sum(v.anzahl for v in self.varianten.values())

    @property
    def fehler_gesamt(self) -> int:
        return sum(self.fehler.values())

    def daten_hinzu(self, daten: bytes, laufwerk: str) -> None:
        schluessel = hashlib.sha1(daten).hexdigest()
        v = self.varianten.get(schluessel)
        if v is None:
            v = self.varianten[schluessel] = Variante(daten)
        v.anzahl += 1
        v.laufwerke[laufwerk] = v.laufwerke.get(laufwerk, 0) + 1
        self._cache = None

    def fehler_hinzu(self, laufwerk: str) -> None:
        self.fehler[laufwerk] = self.fehler.get(laufwerk, 0) + 1
        self._cache = None

    def beste_anzahl(self) -> int:
        return max((v.anzahl for v in self.varianten.values()), default=0)

    def bestaetigt(self, bestaetigung: int) -> bool:
        """DE: Gilt der Sektor als sicher gelesen? EN: Is the sector confirmed?"""
        if not self.varianten:
            return False
        anz = sorted((v.anzahl for v in self.varianten.values()), reverse=True)
        return anz[0] >= bestaetigung and (len(anz) == 1 or anz[0] > anz[1])

    def auswerten(self, bestaetigung: int) -> Ergebnis:
        """DE: Abstimmung durchführen (mit Zwischenspeicher).
        EN: Run the vote (cached)."""
        if self._cache is not None and self._cache_b == bestaetigung:
            return self._cache
        self._cache = self._auswerten(bestaetigung)
        self._cache_b = bestaetigung
        return self._cache

    def _auswerten(self, bestaetigung: int) -> Ergebnis:
        fehler = self.fehler_gesamt
        if not self.varianten:
            zustand = Zustand.UNLESBAR if fehler else Zustand.UNGELESEN
            return Ergebnis(zustand, bytes(SEKTORGROESSE), None, 0, fehler, 0, 0)
        varianten = sorted(self.varianten.values(), key=lambda v: -v.anzahl)
        gesamt = sum(v.anzahl for v in varianten)
        beste = varianten[0]
        if self.bestaetigt(bestaetigung):
            return Ergebnis(Zustand.GUT, beste.daten, None, gesamt, fehler,
                            len(varianten), beste.anzahl)
        daten, konf = mehrheit(varianten)
        return Ergebnis(Zustand.UNSICHER, daten, konf, gesamt, fehler,
                        len(varianten), beste.anzahl)


def mehrheit(varianten: list[Variante]) -> tuple[bytes, bytes]:
    """
    DE: Bitweise Mehrheitsentscheidung über alle Lesungen (gewichtet nach
        Häufigkeit). Bei Gleichstand gewinnt das Bit der häufigsten Variante.
        Konfidenz je Byte = Anteil der Lesungen, deren Byte exakt dem
        Ergebnisbyte entspricht, skaliert auf 0..255.
    EN: Bitwise majority vote over all reads (weighted by frequency). On a
        tie the bit of the most frequent variant wins. Per-byte confidence =
        share of reads whose byte exactly equals the result byte, scaled to
        0..255.
    """
    laenge = len(varianten[0].daten)
    gesamt = sum(v.anzahl for v in varianten)
    # DE: Je Bitposition die Anzahl gesetzter Bits zählen -- über große
    #     Ganzzahlen geht das in reinem Python schnell genug.
    # EN: Count set bits per bit position -- using big integers this is fast
    #     enough in pure Python.
    zaehler = [0] * (laenge * 8)
    for v in varianten:
        n = v.anzahl
        for i, b in enumerate(v.daten):
            if b:
                basis = i * 8
                for bit in range(8):
                    if b >> bit & 1:
                        zaehler[basis + bit] += n
    vorzug = varianten[0].daten
    ergebnis = bytearray(laenge)
    for i in range(laenge):
        wert = 0
        basis = i * 8
        for bit in range(8):
            z = zaehler[basis + bit]
            if z * 2 > gesamt or (z * 2 == gesamt and vorzug[i] >> bit & 1):
                wert |= 1 << bit
        ergebnis[i] = wert
    konfidenz = bytearray(laenge)
    for i in range(laenge):
        treffer = sum(v.anzahl for v in varianten if v.daten[i] == ergebnis[i])
        konfidenz[i] = round(255 * treffer / gesamt)
    return bytes(ergebnis), bytes(konfidenz)


class Sitzung:
    """DE: Lesesitzung einer Diskette. EN: Read session of one floppy."""

    def __init__(self, groesse: int, bestaetigung: int = 3) -> None:
        fmt = format_fuer_groesse(groesse)
        if fmt is None:
            raise ValueError(f"Unbekannte Diskettengröße / unknown floppy size: {groesse}")
        self.format: Format = fmt
        self.bestaetigung = bestaetigung
        self.sektoren = [SektorProtokoll() for _ in range(fmt.anzahl_sektoren)]
        self.name = ""                      # DE: Diskettenname / EN: floppy name
        self.erstellt = time.time()
        # DE: Protokoll der Durchgänge / EN: log of passes
        self.durchgaenge: list[dict] = []
        # DE: bekannte Laufwerke, Schlüssel -> Anzeigename / EN: known drives
        self.laufwerke: dict[str, str] = {}

    # ------------------------------------------------------------------
    def zustand(self, lba: int) -> Zustand:
        return self.sektoren[lba].auswerten(self.bestaetigung).zustand

    def ergebnis(self, lba: int) -> Ergebnis:
        return self.sektoren[lba].auswerten(self.bestaetigung)

    def zustaende(self) -> list[Zustand]:
        return [self.zustand(i) for i in range(len(self.sektoren))]

    def zaehlung(self) -> dict[Zustand, int]:
        z = {k: 0 for k in Zustand}
        for s in self.zustaende():
            z[s] += 1
        return z

    def abbild(self) -> bytes:
        """DE: Bester Schätzwert des Gesamtabbilds (unlesbare Sektoren mit
            Markierungstext aufgefüllt).
        EN: Best-estimate full image (unreadable sectors filled with a marker
            text)."""
        teile = []
        for lba in range(len(self.sektoren)):
            e = self.ergebnis(lba)
            if e.zustand in (Zustand.UNLESBAR, Zustand.UNGELESEN):
                teile.append(fuellmuster(lba, e.zustand))
            else:
                teile.append(e.daten)
        return b"".join(teile)

    def sektor_daten(self, lba: int) -> bytes | None:
        """DE: Daten eines Sektors für den FAT-Parser (None = keine Daten).
        EN: Sector data for the FAT parser (None = no data)."""
        e = self.ergebnis(lba)
        if e.zustand in (Zustand.UNLESBAR, Zustand.UNGELESEN):
            return None
        return e.daten

    # ------------------------------------------------------------------
    def speichern(self, pfad: str) -> None:
        obj = {
            "format": SITZUNG_FORMAT_VERSION,
            "programm": "Diskettenretter",
            "groesse": self.format.groesse,
            "bestaetigung": self.bestaetigung,
            "name": self.name,
            "erstellt": self.erstellt,
            "durchgaenge": self.durchgaenge,
            "laufwerke": self.laufwerke,
            "sektoren": [
                {
                    "v": [
                        [base64.b64encode(v.daten).decode("ascii"), v.anzahl, v.laufwerke]
                        for v in s.varianten.values()
                    ],
                    "f": s.fehler,
                }
                if (s.varianten or s.fehler) else None
                for s in self.sektoren
            ],
        }
        roh = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        tmp = pfad + ".tmp"
        with gzip.open(tmp, "wb", compresslevel=6) as f:
            f.write(roh)
        import os
        os.replace(tmp, pfad)

    @classmethod
    def laden(cls, pfad: str) -> "Sitzung":
        with gzip.open(pfad, "rb") as f:
            obj = json.loads(f.read().decode("utf-8"))
        if obj.get("programm") != "Diskettenretter" or obj.get("format") != SITZUNG_FORMAT_VERSION:
            raise ValueError("Keine Diskettenretter-Sitzung / not a Floppy Rescue session")
        s = cls(int(obj["groesse"]), int(obj.get("bestaetigung", 3)))
        s.name = str(obj.get("name", ""))
        s.erstellt = float(obj.get("erstellt", time.time()))
        s.durchgaenge = list(obj.get("durchgaenge", []))
        s.laufwerke = dict(obj.get("laufwerke", {}))
        for prot, eintrag in zip(s.sektoren, obj["sektoren"]):
            if not eintrag:
                continue
            for b64, anzahl, lw in eintrag.get("v", []):
                daten = base64.b64decode(b64)
                if len(daten) != SEKTORGROESSE:
                    raise ValueError("Beschädigte Sitzung / corrupt session")
                prot.varianten[hashlib.sha1(daten).hexdigest()] = Variante(
                    daten, int(anzahl), {str(k): int(n) for k, n in lw.items()})
            prot.fehler = {str(k): int(n) for k, n in eintrag.get("f", {}).items()}
        return s

    @classmethod
    def aus_abbild(cls, daten: bytes, quelle: str, bestaetigung: int = 3) -> "Sitzung":
        """
        DE: Sitzung aus einem vorhandenen Rohabbild (.img/.ima/.dsk/.vfd/.flp).
            Alle Sektoren gelten als gut (das Abbild ist, was es ist); Quelle
            wird als „Laufwerk“ vermerkt.
        EN: Session from an existing raw image. All sectors count as good
            (the image is what it is); the source is noted as "drive".
        """
        s = cls(len(daten), bestaetigung)
        schluessel = "abbild:" + quelle
        s.laufwerke[schluessel] = t_abbild(quelle)
        for lba, prot in enumerate(s.sektoren):
            stueck = daten[lba * SEKTORGROESSE:(lba + 1) * SEKTORGROESSE]
            v = Variante(stueck, bestaetigung, {schluessel: bestaetigung})
            prot.varianten[hashlib.sha1(stueck).hexdigest()] = v
        s.durchgaenge.append({"laufwerk": schluessel, "art": "abbild", "beginn": time.time(),
                              "ende": time.time(), "abgebrochen": False})
        return s

    def bootsektor_kennung(self) -> bytes | None:
        """DE: Kennung zum Wiedererkennen der Diskette (bestätigter Bootsektor).
        EN: Identifier to recognise the floppy (confirmed boot sector)."""
        e = self.ergebnis(0)
        return e.daten if e.zustand == Zustand.GUT else None


def t_abbild(quelle: str) -> str:
    return f"Abbild/Image: {quelle}"


def fuellmuster(lba: int, zustand: Zustand) -> bytes:
    """
    DE: Füllinhalt für Sektoren ohne Daten -- im Hex-Editor sofort erkennbar.
    EN: Fill content for sectors without data -- instantly visible in a hex
        editor.
    """
    wort = "UNLESBAR/UNREADABLE" if zustand == Zustand.UNLESBAR else "UNGELESEN/UNREAD"
    text = f"<<{wort} LBA {lba:04d}>>".encode("ascii")
    return (text * (SEKTORGROESSE // len(text) + 1))[:SEKTORGROESSE]
