"""
DE: Auswertung und Ausgabe: erzeugt das Ergebnis-ZIP mit
    * <Name>.img                 -- Sektorabbild 1:1 (bester Schätzwert)
    * Dateien/...                -- alle Dateien mit Originaldatum + Ordnern
    * Geloescht/...              -- (optional) gerettete gelöschte Dateien
    * Pruefbericht.txt/Report.txt
    * unsichere_bytes.csv        -- jedes unsichere Byte mit Konfidenz
    * konfidenz.bin              -- Konfidenzkarte, 1 Byte je Abbild-Byte
                                    (255 = sicher, 0 = keine Daten)
    * <Name>.drsitzung           -- alle Rohlesungen zum späteren Fortsetzen
EN: Evaluation and output: creates the result ZIP (see list above; report
    and CSV names follow the UI language).
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import io
import os
import re
import tempfile
import zipfile
from dataclasses import dataclass, field

from . import fat as fatmod
from .geometrie import SEKTORGROESSE
from .. import info as proginfo
from .sitzung import Sitzung, Zustand
from .sprache import aktuell, t


@dataclass
class Betroffen:
    eintrag: fatmod.Eintrag
    bloecke: list[tuple[int, int, Zustand]] = field(default_factory=list)  # (Block, LBA, Zustand)


@dataclass
class Analyse:
    fs: fatmod.Dateisystem | None
    zustaende: list[Zustand]
    betroffen: dict[str, Betroffen]
    lba_zu_datei: dict[int, str]


def analysieren(s: Sitzung, geloeschte: bool = False) -> Analyse:
    zust = s.zustaende()
    fs = None
    try:
        fs = fatmod.lesen(s.format, s.sektor_daten, lambda l: zust[l], geloeschte)
        # DE: Kein plausibles Dateisystem? EN: no plausible file system?
        # DE: Ohne gültigen Bootsektor muß wenigstens eine FAT-Kopie mit der
        #     typischen Kennung (Media-Byte, FF, FF) beginnen.
        # EN: Without a valid boot sector at least one FAT copy must start
        #     with the usual signature (media byte, FF, FF).
        if not fs.bpb.aus_bootsektor:
            b = fs.bpb
            kennung = False
            for k in range(b.anzahl_fats):
                d = s.sektor_daten(b.fat_start + k * b.sektoren_je_fat)
                if d and d[0] >= 0xF0 and d[1] == 0xFF and d[2] == 0xFF:
                    kennung = True
            if not kennung:
                fs = None
    except Exception:
        fs = None
    betroffen: dict[str, Betroffen] = {}
    lba_zu_datei: dict[int, str] = {}
    if fs:
        for e in fs.eintraege:
            for block, lba in enumerate(e.sektoren):
                if not e.ordner:
                    lba_zu_datei.setdefault(lba, e.pfad)
                else:
                    lba_zu_datei.setdefault(lba, e.pfad + "/")
                if zust[lba] != Zustand.GUT:
                    betroffen.setdefault(e.pfad, Betroffen(e)).bloecke.append((block, lba, zust[lba]))
    return Analyse(fs, zust, betroffen, lba_zu_datei)


def name_vorschlag(s: Sitzung, a: Analyse | None = None) -> str:
    """DE: Diskettenname = Volume-Label; sonst Seriennummer/Datum.
    EN: Floppy name = volume label; otherwise serial number/date."""
    if s.name:
        return s.name
    a = a or analysieren(s)
    if a.fs and a.fs.label and a.fs.label.upper() != "NO NAME":
        return dateiname_sauber(a.fs.label)
    heute = _dt.date.today().isoformat()
    if a.fs and a.fs.bpb.seriennummer:
        sn = a.fs.bpb.seriennummer
        return f"Diskette_{sn >> 16:04X}-{sn & 0xFFFF:04X}_{heute}"
    return f"Diskette_{heute}"


def ordnername(s: Sitzung, a: Analyse) -> str:
    """
    DE: Name des Diskettenordners im ZIP = Volume-Label, so wie das System
        die Diskette beim Einlegen anzeigt; ohne Label der Namensvorschlag.
    EN: Name of the floppy folder in the ZIP = volume label, as the system
        shows the floppy when inserted; without label the name suggestion.
    """
    if a.fs and a.fs.label and a.fs.label.upper() != "NO NAME":
        return dateiname_sauber(a.fs.label)
    return dateiname_sauber(name_vorschlag(s, a))


def dateiname_sauber(name: str) -> str:
    n = re.sub(r'[\x00-\x1f/\\:*?"<>|]', "_", name).strip(" .")
    return n or "Diskette"


def _region(a: Analyse, lba: int) -> str:
    if a.fs is None:
        return ""
    r = a.fs.bereich(lba)
    datei = a.lba_zu_datei.get(lba)
    return f"{r} – {datei}" if datei and lba >= a.fs.bpb.daten_start else r


def _zust_text(z: Zustand) -> str:
    return {
        Zustand.GUT: t("gut", "good"),
        Zustand.UNSICHER: t("UNSICHER", "UNSURE"),
        Zustand.UNLESBAR: t("UNLESBAR", "UNREADABLE"),
        Zustand.UNGELESEN: t("ungelesen", "unread"),
    }[z]


def sektorkarte_text(s: Sitzung, zust: list[Zustand]) -> str:
    """DE: Sektorkarte als Text, eine Zeile je Spur.
    EN: Sector map as text, one line per track."""
    f = s.format
    zeichen = {Zustand.GUT: ".", Zustand.UNSICHER: "?", Zustand.UNLESBAR: "X", Zustand.UNGELESEN: " "}
    zeilen = [t("Legende: . gut   ? unsicher   X unlesbar   (leer) ungelesen",
                "Legend:  . good  ? unsure     X unreadable (blank) unread")]
    kopf = "      " + "   ".join(t(f"Seite {h}", f"Side {h}").ljust(f.sektoren) for h in range(f.seiten))
    zeilen.append(kopf)
    for c in range(f.spuren):
        teile = []
        for h in range(f.seiten):
            st = f.spur_start(c, h)
            teile.append("".join(zeichen[zust[l]] for l in range(st, st + f.sektoren)))
        zeilen.append(f"{t('Sp', 'Tr')} {c:2d}  " + " | ".join(teile))
    return "\n".join(zeilen)


def _dauer(sek: float) -> str:
    sek = int(sek)
    return f"{sek // 3600}:{sek // 60 % 60:02d}:{sek % 60:02d}"


def bericht_text(s: Sitzung, a: Analyse, name: str, abbild_sha: str,
                 datei_sha: dict[str, str], geloeschte: bool, ordner: str = "",
                 beigaben: list[str] | None = None) -> str:
    f = s.format
    zust = a.zustaende
    zaehl = {k: zust.count(k) for k in Zustand}
    z = []
    z.append(f"{t(proginfo.PROGRAMMNAME, proginfo.PROGRAMMNAME_EN)} {proginfo.VERSION} – {proginfo.WEBSITE}")
    z.append("=" * 72)
    z.append(t("PRÜFBERICHT", "INSPECTION REPORT") + f" – {name}")
    z.append("=" * 72)
    z.append(t("Erstellt:   ", "Created:    ") + _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    z.append(t("Format:     ", "Format:     ") + (f.name if aktuell() == "de" else f.name_en)
             + f" – {f.spuren} {t('Spuren', 'tracks')} × {f.seiten} {t('Seiten', 'sides')} × "
             f"{f.sektoren} {t('Sektoren', 'sectors')} = {f.anzahl_sektoren} × 512 Byte")
    if a.fs:
        b = a.fs.bpb
        typ = "FAT16" if b.fat16 else "FAT12"
        z.append(t("Dateisystem:", "File system:") + f" {typ}"
                 + ("" if b.aus_bootsektor else t(" (Bootsektor unbrauchbar – Standardwerte benutzt)",
                                                   " (boot sector unusable – defaults used)")))
        z.append(t("Name (Label):", "Name (label):") + f" {a.fs.label or '–'}")
        if b.seriennummer is not None:
            z.append(t("Seriennummer:", "Serial no.:  ") + f" {b.seriennummer >> 16:04X}-{b.seriennummer & 0xFFFF:04X}")
        if b.oem:
            z.append(f"OEM:         {b.oem}")
        z.append(t("Cluster:     ", "Clusters:    ") + f"{b.cluster_anzahl} × {b.sektoren_je_cluster * 512} Byte, "
                 f"{b.anzahl_fats} FAT × {b.sektoren_je_fat} {t('Sektoren', 'sectors')}, "
                 f"{b.stammeintraege} {t('Stammeinträge', 'root entries')}")
        for w in a.fs.warnungen:
            if w.startswith("fat_abweichung"):
                z.append(t(f"WARNUNG: Die beiden FAT-Kopien weichen in {a.fs.fat_abweichungen} Einträgen ab (FAT1 benutzt).",
                           f"WARNING: the two FAT copies differ in {a.fs.fat_abweichungen} entries (FAT1 used)."))
            elif w == "boot_unlesbar":
                z.append(t("WARNUNG: Bootsektor unlesbar.", "WARNING: boot sector unreadable."))
            elif w == "bpb_ungueltig":
                z.append(t("WARNUNG: Bootsektor ohne gültige FAT-Angaben.", "WARNING: boot sector without valid FAT data."))
    else:
        z.append(t("Dateisystem: kein FAT-Dateisystem erkannt – nur das Abbild ist verwertbar.",
                   "File system: no FAT file system detected – only the image is usable."))
    z.append("")
    z.append(t("LAUFWERKE", "DRIVES"))
    for k, n in s.laufwerke.items():
        z.append(f"  {k}: {n}")
    z.append("")
    z.append(t(f"LESEDURCHGÄNGE (Bestätigung: {s.bestaetigung} identische Lesungen je Sektor)",
               f"READ PASSES (confirmation: {s.bestaetigung} identical reads per sector)"))
    for i, d in enumerate(s.durchgaenge, 1):
        beginn = _dt.datetime.fromtimestamp(d.get("beginn", 0)).strftime("%Y-%m-%d %H:%M:%S")
        dauer = _dauer(d.get("ende", d.get("beginn", 0)) - d.get("beginn", 0)) if "ende" in d else "–"
        lw = s.laufwerke.get(d.get("laufwerk", ""), d.get("laufwerk", ""))
        if d.get("art") == "abbild":
            info = t("aus vorhandenem Abbild übernommen (keine Lesedaten je Sektor)",
                     "taken from an existing image (no per-sector read data)")
        elif d.get("art") == "schnell":
            info = t(f"schneller Durchgang {d.get('nummer')}: {d.get('spuren')} Spurseiten, {d.get('spurfehler')} mit Fehler",
                     f"fast pass {d.get('nummer')}: {d.get('spuren')} track sides, {d.get('spurfehler')} with error")
        else:
            info = t(f"Wiederholungen: {d.get('sektoren')} Sektoren, {d.get('versuche')} Lesungen, {d.get('gerettet')} bestätigt",
                     f"retries: {d.get('sektoren')} sectors, {d.get('versuche')} reads, {d.get('gerettet')} confirmed")
        abg = t(" – ABGEBROCHEN", " – CANCELLED") if d.get("abgebrochen") else ""
        z.append(f"  {i:2d}. {beginn}  {dauer}  {lw}: {info}{abg}")
    z.append("")
    z.append(t("ERGEBNIS", "RESULT"))
    z.append(t(f"  gut: {zaehl[Zustand.GUT]}   unsicher: {zaehl[Zustand.UNSICHER]}   "
               f"unlesbar: {zaehl[Zustand.UNLESBAR]}   ungelesen: {zaehl[Zustand.UNGELESEN]}   "
               f"(von {f.anzahl_sektoren} Sektoren)",
               f"  good: {zaehl[Zustand.GUT]}   unsure: {zaehl[Zustand.UNSICHER]}   "
               f"unreadable: {zaehl[Zustand.UNLESBAR]}   unread: {zaehl[Zustand.UNGELESEN]}   "
               f"(of {f.anzahl_sektoren} sectors)"))
    z.append(t("  Abbild", "  Image") + f" SHA-256: {abbild_sha}")
    if zaehl[Zustand.GUT] == f.anzahl_sektoren:
        z.append(t("  Alle Sektoren sicher gelesen – das Abbild ist eine exakte Kopie.",
                   "  All sectors read reliably – the image is an exact copy."))
    z.append("")
    schlechte = [l for l in range(f.anzahl_sektoren) if zust[l] != Zustand.GUT]
    if schlechte:
        z.append(t("UNSICHERE / UNLESBARE SEKTOREN", "UNSURE / UNREADABLE SECTORS"))
        z.append(t("  LBA   Spur Seite Sektor  Byte-Versatz  Zustand     Lesungen Varianten Häufigste Fehler  unsichere Bytes  Bereich",
                   "  LBA   Trk  Side  Sector  Byte offset   State       Reads    Variants  Top       Errors  unsure bytes     Region"))
        for l in schlechte:
            e = s.ergebnis(l)
            c, h, sek = f.chs(l)
            unsicher = sum(1 for k in e.konfidenz if k < 255) if e.konfidenz else (512 if e.zustand != Zustand.GUT else 0)
            z.append(f"  {l:4d}  {c:4d} {h:5d} {sek:6d}  0x{l * 512:06X}      {_zust_text(e.zustand):10s}  "
                     f"{e.lesungen:7d} {e.varianten:9d} {e.beste_anzahl:9d} {e.fehler:6d}  {unsicher:15d}  {_region(a, l)}")
        z.append("")
    if a.fs:
        if a.betroffen:
            z.append(t("BETROFFENE DATEIEN (Block = 512-Byte-Block innerhalb der Datei, ab 0)",
                       "AFFECTED FILES (block = 512-byte block within the file, from 0)"))
            for pfad, b in sorted(a.betroffen.items()):
                bl = ", ".join(f"{t('Block', 'block')} {blk} (LBA {lba}, {_zust_text(zs)})" for blk, lba, zs in b.bloecke)
                z.append(f"  {pfad}: {bl}")
            z.append("")
        sys_schlecht = [l for l in schlechte if l < a.fs.bpb.daten_start]
        if sys_schlecht:
            z.append(t("SYSTEMBEREICH BETROFFEN: ", "SYSTEM AREA AFFECTED: ")
                     + ", ".join(f"LBA {l} ({a.fs.bereich(l)})" for l in sys_schlecht))
            z.append("")
        z.append(t("DATEIEN", "FILES"))
        z.append(t("  Größe     Datum             Status        SHA-256                                                           Pfad",
                   "  Size      Date              Status        SHA-256                                                           Path"))
        for e in a.fs.eintraege:
            if e.ordner:
                continue
            if e.geloescht and not geloeschte:
                continue
            if e.pfad in a.betroffen:
                stz = t("BETROFFEN", "AFFECTED")
            elif e.probleme and not e.geloescht:
                stz = t("FEHLER", "ERROR")
            else:
                stz = "ok"
            if e.geloescht:
                stz = t("gelöscht", "deleted")
            prob = ""
            if e.probleme:
                prob = "  [" + ", ".join(_problem_text(p) for p in e.probleme) + "]"
            z.append(f"  {e.groesse:8d}  {e.datum:%Y-%m-%d %H:%M}  {stz:12s}  {datei_sha.get(e.pfad, '–'):64s}  "
                     f"{(t('Geloescht/', 'Deleted/') if e.geloescht else (ordner + '/' if ordner else '')) + e.pfad}{prob}")
        z.append("")
    if beigaben:
        z.append(t("BEIGABEN (vom Nutzer hinzugefügt, nicht von der Diskette)",
                   "EXTRAS (added by the user, not from the floppy)"))
        for b in beigaben:
            z.append(f"  {b}")
        z.append("")
    z.append(t("SEKTORKARTE", "SECTOR MAP"))
    z.append(sektorkarte_text(s, zust))
    z.append("")
    z.append(t("HINWEISE", "NOTES"))
    z.append(t(
        "  * Ein Sektor gilt nur als gut, wenn mehrere Lesungen byte-genau übereinstimmen.\n"
        "  * Unsichere Sektoren enthalten im Abbild den besten Schätzwert (bitweise Mehrheit\n"
        "    aller Lesungen). Je Byte steht die Konfidenz in konfidenz.bin (255 = alle Lesungen\n"
        "    gleich, 0 = keine Daten) und in unsichere_bytes.csv.\n"
        "  * Unlesbare Sektoren sind mit dem Text <<UNLESBAR/UNREADABLE LBA nnnn>> aufgefüllt.\n"
        "  * Die .drsitzung-Datei enthält alle Rohlesungen; mit ihr kann man später weitere\n"
        "    Durchgänge (auch mit anderem Laufwerk) hinzufügen.",
        "  * A sector only counts as good when several reads match byte for byte.\n"
        "  * Unsure sectors contain the best estimate in the image (bitwise majority of all\n"
        "    reads). Per-byte confidence is in konfidenz.bin (255 = all reads equal, 0 = no\n"
        "    data) and in uncertain_bytes.csv.\n"
        "  * Unreadable sectors are filled with the text <<UNLESBAR/UNREADABLE LBA nnnn>>.\n"
        "  * The .drsitzung file holds all raw reads; use it to add more passes later\n"
        "    (also with another drive)."))
    return "\n".join(z) + "\n"


def _problem_text(p: str) -> str:
    return {
        "kette_ungueltig": t("Clusterkette ungültig", "invalid cluster chain"),
        "kette_frei": t("Kette endet in freiem Cluster", "chain ends in a free cluster"),
        "kette_schleife": t("Clusterkette mit Schleife", "cluster chain loops"),
        "kette_defekt": t("Kette läuft in defekten Cluster", "chain runs into a bad cluster"),
        "kette_zu_kurz": t("Clusterkette zu kurz", "cluster chain too short"),
        "ordner_schleife": t("Ordnerschleife", "directory loop"),
        "geloescht_unsicher": t("gelöscht – Inhalt geschätzt", "deleted – content guessed"),
        "geloescht_ueberschrieben": t("teilweise überschrieben", "partly overwritten"),
    }.get(p, p)


def exportieren(s: Sitzung, zielordner: str, name: str | None = None,
                geloeschte: bool = False, beigaben: list[str] | None = None) -> dict:
    """
    DE: Schreibt das Ergebnis-ZIP und gibt eine Zusammenfassung zurück.
        Aufbau: Ordner <Label>/ mit NUR den Dateien der Diskette (Ordner-
        struktur, Originaldatum); daneben Abbild, Bericht, Karten, Sitzung,
        Geloescht/ und Beigaben/ (vom Nutzer hinzugefügte Dateien, z. B. ein
        Foto der Beschriftung). ``name`` = frei wählbarer ZIP-Name.
    EN: Writes the result ZIP and returns a summary. Layout: folder <label>/
        with ONLY the floppy's files (directory structure, original dates);
        next to it image, report, maps, session, Deleted/ and Extras/ (files
        added by the user, e.g. a photo of the label). ``name`` = freely
        chosen ZIP name.
    """
    a = analysieren(s, geloeschte)
    name = dateiname_sauber(name or name_vorschlag(s, a))
    ordner = ordnername(s, a)
    abbild = s.abbild()
    abbild_sha = hashlib.sha256(abbild).hexdigest()
    os.makedirs(zielordner, exist_ok=True)
    ziel = os.path.join(zielordner, name + ".zip")
    n = 2
    while os.path.exists(ziel):
        ziel = os.path.join(zielordner, f"{name} ({n}).zip")
        n += 1

    def sektor_bytes(lba: int) -> bytes:
        return abbild[lba * SEKTORGROESSE:(lba + 1) * SEKTORGROESSE]

    datei_sha: dict[str, str] = {}
    tmp = ziel + ".tmp"
    jetzt = _dt.datetime.now().timetuple()[:6]
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        def hinzu(arcname: str, daten: bytes, datum=None) -> None:
            zi = zipfile.ZipInfo(arcname, date_time=datum or jetzt)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, daten)

        hinzu(f"{name}.img", abbild)
        if a.fs:
            ordner_basis = ordner
            zi = zipfile.ZipInfo(f"{ordner}/", date_time=jetzt)
            zi.external_attr = (0o40755 << 16) | 0x10
            zf.writestr(zi, b"")
            for e in a.fs.eintraege:
                if e.geloescht and not geloeschte:
                    continue
                basis = t("Geloescht", "Deleted") if e.geloescht else ordner_basis
                dt = max(e.datum, _dt.datetime(1980, 1, 1)).timetuple()[:6]
                if e.ordner:
                    zi = zipfile.ZipInfo(f"{basis}/{e.pfad}/", date_time=dt)
                    zi.external_attr = (0o40755 << 16) | 0x10
                    zf.writestr(zi, b"")
                    continue
                inhalt = fatmod.datei_inhalt(e, sektor_bytes)
                datei_sha[e.pfad] = hashlib.sha256(inhalt).hexdigest()
                hinzu(f"{basis}/{e.pfad}", inhalt, dt)
        # DE: Unsichere Bytes. EN: unsure bytes.
        unsichere = [l for l in range(s.format.anzahl_sektoren) if a.zustaende[l] == Zustand.UNSICHER]
        nicht_gut = [l for l in range(s.format.anzahl_sektoren) if a.zustaende[l] != Zustand.GUT]
        if nicht_gut:
            konf = bytearray(b"\xff" * len(abbild))
            csv = io.StringIO()
            csv.write(t("lba;spur;seite;sektor;versatz_im_sektor;versatz_im_abbild;wert_hex;konfidenz_prozent;bereich\n",
                        "lba;track;side;sector;offset_in_sector;offset_in_image;value_hex;confidence_percent;region\n"))
            for l in nicht_gut:
                e = s.ergebnis(l)
                c, h, sek = s.format.chs(l)
                if e.zustand == Zustand.UNSICHER and e.konfidenz:
                    konf[l * 512:(l + 1) * 512] = e.konfidenz
                    reg = _region(a, l).replace(";", ",")
                    for i, k in enumerate(e.konfidenz):
                        if k < 255:
                            csv.write(f"{l};{c};{h};{sek};{i};{l * 512 + i};{e.daten[i]:02X};"
                                      f"{k * 100 / 255:.0f};{reg}\n")
                else:
                    konf[l * 512:(l + 1) * 512] = bytes(512)
            hinzu("konfidenz.bin", bytes(konf))
            hinzu(t("unsichere_bytes.csv", "uncertain_bytes.csv"), csv.getvalue().encode("utf-8"))
        beigaben_namen = []
        for pfad in beigaben or []:
            pfad = os.path.abspath(pfad)
            wurzel = os.path.dirname(pfad)
            dateien = [pfad] if os.path.isfile(pfad) else [
                os.path.join(d, f) for d, _, fs in os.walk(pfad) for f in sorted(fs)
                if not f.startswith(".")]
            for f in dateien:
                arc = t("Beigaben", "Extras") + "/" + os.path.relpath(f, wurzel).replace(os.sep, "/")
                if arc in zf.namelist():
                    continue
                dt = _dt.datetime.fromtimestamp(max(os.path.getmtime(f), 315532800)).timetuple()[:6]
                with open(f, "rb") as fh:
                    hinzu(arc, fh.read(), dt)
                beigaben_namen.append(arc)
        text = bericht_text(s, a, name, abbild_sha, datei_sha, geloeschte, ordner, beigaben_namen)
        hinzu(t("Pruefbericht.txt", "Report.txt"), text.encode("utf-8"))
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, "s.drsitzung")
            alt_name = s.name
            s.name = name
            s.speichern(sp)
            s.name = alt_name
            with open(sp, "rb") as fsp:
                zi = zipfile.ZipInfo(f"{name}.drsitzung", date_time=jetzt)
                zi.compress_type = zipfile.ZIP_STORED
                zf.writestr(zi, fsp.read())
    os.replace(tmp, ziel)
    zaehl = {k: a.zustaende.count(k) for k in Zustand}
    return {"zip": ziel, "name": name, "ordner": ordner, "zaehlung": zaehl, "abbild_sha256": abbild_sha,
            "betroffen": {p: [(b, l, int(z)) for b, l, z in x.bloecke] for p, x in a.betroffen.items()},
            "dateien": len(datei_sha), "unsicher": len(unsichere)}
