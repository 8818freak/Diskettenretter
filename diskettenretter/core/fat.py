"""
DE: Eigenständiger FAT12-Leser (FAT16 nebenbei) -- ohne externe Werkzeuge,
    damit auch aus teilbeschädigten Abbildern noch Dateien geholt werden
    können:

    * Bootsektor unbrauchbar -> Standardwerte des erkannten Formats.
    * FAT-Eintrag in einem schlechten Sektor -> zweite FAT-Kopie nutzen
      (je Eintrag die Kopie mit dem besseren Sektorzustand).
    * Lange Dateinamen (VFAT/LFN) werden zusammengesetzt.
    * Gelöschte Einträge (0xE5) können optional mitgerettet werden
      (klassisches Undelete: zusammenhängende, freie Cluster ab Startcluster).
    * Für jede Datei wird die Clusterkette in Sektornummern übersetzt --
      so läßt sich sagen, welche Dateien von unsicheren/unlesbaren Sektoren
      betroffen sind.

EN: Standalone FAT12 reader (FAT16 as a bonus) -- no external tools, so
    files can still be extracted from partly damaged images:

    * boot sector unusable -> defaults of the detected format.
    * FAT entry in a bad sector -> use the second FAT copy (per entry the
      copy whose sector is in better state).
    * Long file names (VFAT/LFN) are assembled.
    * Deleted entries (0xE5) can optionally be recovered too (classic
      undelete: contiguous free clusters from the start cluster).
    * Each file's cluster chain is translated into sector numbers -- so it
      can be said which files are affected by unsure/unreadable sectors.
"""

from __future__ import annotations

import datetime as _dt
import struct
from dataclasses import dataclass, field
from typing import Callable

from .geometrie import SEKTORGROESSE, Format
from .sitzung import Zustand

# DE: Standard-BPB je Format: (Sekt./Cluster, reserviert, FATs, Stammeinträge, Sekt./FAT, Media)
# EN: default BPB per format: (sec/cluster, reserved, FATs, root entries, sec/FAT, media)
STANDARD_BPB = {
    163840: (1, 1, 2, 64, 1, 0xFE),
    184320: (1, 1, 2, 64, 2, 0xFC),
    327680: (2, 1, 2, 112, 1, 0xFF),
    368640: (2, 1, 2, 112, 2, 0xFD),
    737280: (2, 1, 2, 112, 3, 0xF9),
    1228800: (1, 1, 2, 224, 7, 0xF9),
    1474560: (1, 1, 2, 224, 9, 0xF0),
    1720320: (4, 1, 2, 16, 3, 0xF0),
    2949120: (2, 1, 2, 240, 9, 0xF0),
}

_GUETE = {Zustand.GUT: 3, Zustand.UNSICHER: 2, Zustand.UNLESBAR: 0, Zustand.UNGELESEN: 0}


@dataclass
class Bpb:
    bytes_je_sektor: int
    sektoren_je_cluster: int
    reserviert: int
    anzahl_fats: int
    stammeintraege: int
    sektoren_gesamt: int
    media: int
    sektoren_je_fat: int
    oem: str = ""
    seriennummer: int | None = None
    label_boot: str = ""
    fs_typ: str = ""
    aus_bootsektor: bool = True

    @property
    def fat_start(self) -> int:
        return self.reserviert

    @property
    def stamm_start(self) -> int:
        return self.reserviert + self.anzahl_fats * self.sektoren_je_fat

    @property
    def stamm_sektoren(self) -> int:
        return (self.stammeintraege * 32 + SEKTORGROESSE - 1) // SEKTORGROESSE

    @property
    def daten_start(self) -> int:
        return self.stamm_start + self.stamm_sektoren

    @property
    def cluster_anzahl(self) -> int:
        return max(0, (self.sektoren_gesamt - self.daten_start) // self.sektoren_je_cluster)

    @property
    def fat16(self) -> bool:
        return self.cluster_anzahl >= 4085

    def cluster_sektoren(self, cluster: int) -> range:
        erster = self.daten_start + (cluster - 2) * self.sektoren_je_cluster
        return range(erster, erster + self.sektoren_je_cluster)


@dataclass
class Eintrag:
    """DE: Datei oder Ordner. EN: File or directory."""

    pfad: str
    groesse: int
    datum: _dt.datetime
    attribute: int
    startcluster: int
    ordner: bool = False
    geloescht: bool = False
    sektoren: list[int] = field(default_factory=list)
    probleme: list[str] = field(default_factory=list)


@dataclass
class Dateisystem:
    bpb: Bpb
    label: str
    eintraege: list[Eintrag]
    warnungen: list[str]
    fat_abweichungen: int
    bereiche: dict[int, str]    # DE: LBA -> Bereich (Systembereiche) / EN: LBA -> region

    def bereich(self, lba: int) -> str:
        if lba in self.bereiche:
            return self.bereiche[lba]
        b = self.bpb
        if lba >= b.daten_start:
            return f"Cluster {(lba - b.daten_start) // b.sektoren_je_cluster + 2}"
        return "?"


def _bpb_lesen(boot: bytes | None, fmt: Format) -> tuple[Bpb, list[str]]:
    warn = []
    if boot is not None:
        try:
            (bps, spc, rsv, nf, re_, ts16, media, spf) = struct.unpack_from("<HBHBHHBH", boot, 11)
            ts32 = struct.unpack_from("<I", boot, 32)[0]
            ts = ts16 or ts32
            ok = (bps == 512 and spc in (1, 2, 4, 8, 16, 32, 64, 128) and 1 <= rsv <= 64
                  and nf in (1, 2) and 16 <= re_ <= 1024 and 1 <= spf <= 64 and media >= 0xF0
                  and abs(ts - fmt.anzahl_sektoren) <= fmt.sektoren_je_zylinder * 2)
            if ok:
                b = Bpb(bps, spc, rsv, nf, re_, min(ts, fmt.anzahl_sektoren), media, spf,
                        boot[3:11].decode("cp437", "replace").strip())
                if boot[38] in (0x28, 0x29):
                    b.seriennummer = struct.unpack_from("<I", boot, 39)[0]
                if boot[38] == 0x29:
                    b.label_boot = boot[43:54].decode("cp437", "replace").strip()
                    b.fs_typ = boot[54:62].decode("cp437", "replace").strip()
                return b, warn
            warn.append("bpb_ungueltig")
        except struct.error:
            warn.append("bpb_ungueltig")
    else:
        warn.append("boot_unlesbar")
    spc, rsv, nf, re_, spf, media = STANDARD_BPB.get(fmt.groesse, (1, 1, 2, 224, 9, 0xF0))
    return Bpb(512, spc, rsv, nf, re_, fmt.anzahl_sektoren, media, spf, aus_bootsektor=False), warn


def _fat_datum(datum: int, zeit: int) -> _dt.datetime:
    try:
        return _dt.datetime(1980 + (datum >> 9), (datum >> 5) & 15 or 1, datum & 31 or 1,
                            min(zeit >> 11, 23), min((zeit >> 5) & 63, 59), min((zeit & 31) * 2, 58))
    except ValueError:
        return _dt.datetime(1980, 1, 1)


def _sauber(name: str) -> str:
    """DE: Dateinamen für ZIP/Dateisystem entschärfen. EN: Make names safe."""
    s = "".join("_" if (ord(ch) < 32 or ch in '/\\:*?"<>|') else ch for ch in name).strip()
    if s in ("", ".", ".."):
        s = "_"
    return s


def lesen(fmt: Format,
          sektor: Callable[[int], bytes | None],
          zustand: Callable[[int], Zustand],
          geloeschte: bool = False) -> Dateisystem:
    """
    DE: Dateisystem einlesen. ``sektor(lba)`` liefert die (beste) Sektor-
        Schätzung oder None, ``zustand(lba)`` den Zustand.
    EN: Read the file system. ``sektor(lba)`` returns the (best) sector
        estimate or None, ``zustand(lba)`` its state.
    """
    bpb, warnungen = _bpb_lesen(sektor(0), fmt)
    leer = bytes(SEKTORGROESSE)

    def s(lba: int) -> bytes:
        if lba >= fmt.anzahl_sektoren:
            return leer
        d = sektor(lba)
        return d if d is not None else leer

    bereiche: dict[int, str] = {}
    for i in range(bpb.reserviert):
        bereiche[i] = "Bootsektor/Boot sector" if i == 0 else "Reserviert/Reserved"
    for k in range(bpb.anzahl_fats):
        for i in range(bpb.sektoren_je_fat):
            bereiche[bpb.fat_start + k * bpb.sektoren_je_fat + i] = f"FAT{k + 1}"
    for i in range(bpb.stamm_sektoren):
        bereiche[bpb.stamm_start + i] = "Stammverzeichnis/Root directory"

    # DE: FAT-Kopien laden. EN: Load FAT copies.
    kopien = []
    for k in range(bpb.anzahl_fats):
        start = bpb.fat_start + k * bpb.sektoren_je_fat
        roh = b"".join(s(start + i) for i in range(bpb.sektoren_je_fat))
        guete = [_GUETE[zustand(start + i)] if start + i < fmt.anzahl_sektoren else 0
                 for i in range(bpb.sektoren_je_fat)]
        kopien.append((roh, guete))
    anz = bpb.cluster_anzahl + 2
    fat16 = bpb.fat16

    def eintrag_aus(roh: bytes, n: int) -> tuple[int, tuple[int, int]]:
        if fat16:
            o = n * 2
            return (struct.unpack_from("<H", roh, o)[0] if o + 2 <= len(roh) else 0), (o, o + 1)
        o = n * 3 // 2
        if o + 1 >= len(roh):
            return 0, (o, o)
        w = roh[o] | roh[o + 1] << 8
        return (w >> 4 if n & 1 else w & 0xFFF), (o, o + 1)

    fat: list[int] = []
    abweichungen = 0
    for n in range(anz):
        bester, beste_guete, werte = 0, -1, []
        for roh, guete in kopien:
            w, (a, b) = eintrag_aus(roh, n)
            g = min(guete[min(a // SEKTORGROESSE, len(guete) - 1)],
                    guete[min(b // SEKTORGROESSE, len(guete) - 1)])
            werte.append((w, g))
            if g > beste_guete:
                bester, beste_guete = w, g
        if len(werte) > 1 and werte[0][1] == 3 and werte[1][1] == 3 and werte[0][0] != werte[1][0]:
            abweichungen += 1
        fat.append(bester)
    if abweichungen:
        warnungen.append(f"fat_abweichung:{abweichungen}")
    eoc = 0xFFF8 if fat16 else 0xFF8
    bad = 0xFFF7 if fat16 else 0xFF7

    def kette(start: int, max_cluster: int) -> tuple[list[int], str | None]:
        cl, gesehen, problem = [], set(), None
        c = start
        while True:
            if c < 2 or c >= anz:
                problem = "kette_ungueltig"
                break
            if c in gesehen:
                problem = "kette_schleife"
                break
            gesehen.add(c)
            cl.append(c)
            if len(cl) >= max_cluster:
                break
            nxt = fat[c]
            if nxt >= eoc:
                break
            if nxt == bad:
                problem = "kette_defekt"
                break
            if nxt == 0:
                problem = "kette_frei"
                break
            c = nxt
        return cl, problem

    cluster_bytes = bpb.sektoren_je_cluster * SEKTORGROESSE
    eintraege: list[Eintrag] = []
    label = ""
    besucht: set[int] = set()

    def verzeichnis(sektoren: list[int], pfad: str, tiefe: int) -> None:
        nonlocal label
        roh = b"".join(s(l) for l in sektoren)
        lfn: dict[int, str] = {}
        lfn_pruef = None
        for o in range(0, len(roh) - 31, 32):
            e = roh[o:o + 32]
            erster = e[0]
            if erster == 0x00:
                break
            attr = e[11]
            if attr == 0x0F:  # LFN
                if erster != 0xE5:
                    teil = (e[1:11] + e[14:26] + e[28:32]).decode("utf-16-le", "replace")
                    teil = teil.split("\x00")[0].replace("\uffff", "")
                    nummer = erster & 0x1F
                    if erster & 0x40:
                        lfn = {}
                    lfn[nummer] = teil
                    lfn_pruef = e[13]
                continue
            geloescht = erster == 0xE5
            if geloescht and not geloeschte:
                lfn = {}
                continue
            name83 = e[0:8]
            if erster == 0x05:
                name83 = b"\xe5" + name83[1:]
            if geloescht:
                name83 = b"_" + name83[1:]
            basis = name83.decode("cp437", "replace").rstrip()
            ext = e[8:11].decode("cp437", "replace").rstrip()
            if attr & 0x08 and not attr & 0x10:
                if not geloescht and tiefe == 0 and not label:
                    label = e[0:11].decode("cp437", "replace").rstrip()
                lfn = {}
                continue
            if basis in (".", ".."):
                lfn = {}
                continue
            name = basis + ("." + ext if ext else "")
            if lfn and not geloescht:
                pruef = 0
                for ch in e[0:11]:
                    pruef = ((pruef >> 1) | ((pruef & 1) << 7)) + ch & 0xFF
                if pruef == lfn_pruef:
                    name = "".join(lfn[k] for k in sorted(lfn))
            lfn = {}
            groesse = struct.unpack_from("<I", e, 28)[0]
            start = struct.unpack_from("<H", e, 26)[0]
            datum = _fat_datum(struct.unpack_from("<H", e, 24)[0], struct.unpack_from("<H", e, 22)[0])
            ist_ordner = bool(attr & 0x10)
            voll = (pfad + "/" if pfad else "") + _sauber(name)
            ein = Eintrag(voll, 0 if ist_ordner else groesse, datum, attr, start, ist_ordner, geloescht)
            if geloescht:
                # DE: Undelete: zusammenhängende freie Cluster. EN: contiguous free clusters.
                bedarf = (groesse + cluster_bytes - 1) // cluster_bytes if not ist_ordner else 1
                cl = []
                c = start
                while len(cl) < bedarf and 2 <= c < anz and fat[c] == 0:
                    cl.append(c)
                    c += 1
                if len(cl) < bedarf:
                    ein.probleme.append("geloescht_ueberschrieben")
                ein.probleme.append("geloescht_unsicher")
                for c in cl:
                    ein.sektoren.extend(bpb.cluster_sektoren(c))
                eintraege.append(ein)
                continue
            if ist_ordner:
                eintraege.append(ein)
                if start in besucht or tiefe > 32:
                    ein.probleme.append("ordner_schleife")
                    continue
                besucht.add(start)
                cl, problem = kette(start, 4096)
                if problem or not cl:
                    ein.probleme.append(problem or "kette_ungueltig")
                for c in cl:
                    ein.sektoren.extend(bpb.cluster_sektoren(c))
                if cl:
                    verzeichnis(list(ein.sektoren), voll, tiefe + 1)
                continue
            bedarf = (groesse + cluster_bytes - 1) // cluster_bytes
            if bedarf:
                cl, problem = kette(start, bedarf)
                if len(cl) < bedarf:
                    ein.probleme.append(problem or "kette_zu_kurz")
                for c in cl:
                    ein.sektoren.extend(bpb.cluster_sektoren(c))
                # DE: Nur so viele Sektoren, wie die Dateigröße braucht.
                # EN: Only as many sectors as the file size needs.
                ein.sektoren = ein.sektoren[:(groesse + SEKTORGROESSE - 1) // SEKTORGROESSE]
            eintraege.append(ein)

    verzeichnis(list(range(bpb.stamm_start, bpb.stamm_start + bpb.stamm_sektoren)), "", 0)
    # DE: Doppelte Pfade (z. B. gelöschte Dateien, die sich nur im ersten
    #     Zeichen unterschieden) eindeutig machen.
    # EN: Make duplicate paths unique (e.g. deleted files that differed only
    #     in the first character).
    vergeben: set[str] = set()
    for ein in eintraege:
        p = ein.pfad
        if p.lower() in vergeben:
            basis, punkt, ext = p.rpartition(".")
            if not punkt or "/" in ext:
                basis, punkt, ext = p, "", ""
            n = 2
            while f"{basis}~{n}{punkt}{ext}".lower() in vergeben:
                n += 1
            p = ein.pfad = f"{basis}~{n}{punkt}{ext}"
        vergeben.add(p.lower())
    if not label and bpb.label_boot and bpb.label_boot.upper() != "NO NAME":
        label = bpb.label_boot
    return Dateisystem(bpb, label.strip(), eintraege, warnungen, abweichungen, bereiche)


def datei_inhalt(ein: Eintrag, sektor_bytes: Callable[[int], bytes]) -> bytes:
    """DE: Dateiinhalt aus Sektoren zusammensetzen (fehlende Teile werden mit
        dem Füllmuster belegt, Länge = Dateigröße, soweit Sektoren bekannt).
    EN: Assemble file content from sectors (missing parts use the fill
        pattern; length = file size as far as sectors are known)."""
    daten = b"".join(sektor_bytes(l) for l in ein.sektoren)
    return daten[:ein.groesse]
