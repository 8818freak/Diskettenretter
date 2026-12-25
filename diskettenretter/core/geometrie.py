"""
DE: Diskettenformate und Umrechnung zwischen LBA (fortlaufende Sektornummer)
    und CHS (Spur/Zylinder, Seite/Kopf, Sektor). Die Formate werden allein an
    der Mediengröße erkannt, die das Laufwerk meldet.
EN: Floppy formats and conversion between LBA (linear sector number) and CHS
    (track/cylinder, side/head, sector). Formats are recognised solely by the
    media size reported by the drive.
"""

from __future__ import annotations

from dataclasses import dataclass

SEKTORGROESSE = 512


@dataclass(frozen=True)
class Format:
    """DE: Ein physisches Diskettenformat. EN: A physical floppy format."""

    name: str          # DE: Anzeigename / EN: display name, e.g. "1,44 MB"
    name_en: str
    spuren: int        # DE: Spuren (Zylinder) / EN: tracks (cylinders)
    seiten: int        # DE: Seiten (Köpfe) / EN: sides (heads)
    sektoren: int      # DE: Sektoren je Spur / EN: sectors per track

    @property
    def anzahl_sektoren(self) -> int:
        return self.spuren * self.seiten * self.sektoren

    @property
    def groesse(self) -> int:
        return self.anzahl_sektoren * SEKTORGROESSE

    @property
    def sektoren_je_zylinder(self) -> int:
        return self.seiten * self.sektoren

    def chs(self, lba: int) -> tuple[int, int, int]:
        """DE: LBA -> (Spur, Seite, Sektor ab 1). EN: LBA -> (track, side, sector from 1)."""
        spur, rest = divmod(lba, self.sektoren_je_zylinder)
        seite, sektor = divmod(rest, self.sektoren)
        return spur, seite, sektor + 1

    def lba(self, spur: int, seite: int, sektor: int) -> int:
        """DE: (Spur, Seite, Sektor ab 1) -> LBA. EN: (track, side, sector from 1) -> LBA."""
        return (spur * self.seiten + seite) * self.sektoren + (sektor - 1)

    def spur_start(self, spur: int, seite: int) -> int:
        """DE: Erster LBA einer Spurseite. EN: First LBA of a track side."""
        return self.lba(spur, seite, 1)


# DE: Bekannte Formate, Schlüssel = Mediengröße in Byte.
# EN: Known formats, key = media size in bytes.
FORMATE: dict[int, Format] = {
    f.groesse: f
    for f in (
        Format("160 KB (5,25\" SS)", "160 KB (5.25\" SS)", 40, 1, 8),
        Format("180 KB (5,25\" SS)", "180 KB (5.25\" SS)", 40, 1, 9),
        Format("320 KB (5,25\" DS)", "320 KB (5.25\" DS)", 40, 2, 8),
        Format("360 KB (5,25\" DD)", "360 KB (5.25\" DD)", 40, 2, 9),
        Format("720 KB (3,5\" DD)", "720 KB (3.5\" DD)", 80, 2, 9),
        Format("1,2 MB (5,25\" HD)", "1.2 MB (5.25\" HD)", 80, 2, 15),
        Format("1,44 MB (3,5\" HD)", "1.44 MB (3.5\" HD)", 80, 2, 18),
        Format("1,68 MB (DMF)", "1.68 MB (DMF)", 80, 2, 21),
        Format("2,88 MB (3,5\" ED)", "2.88 MB (3.5\" ED)", 80, 2, 36),
    )
}

# DE: Obergrenze, die nie überschritten werden darf -- Schutz davor, je eine
#     Festplatte oder einen USB-Stick zu lesen.
# EN: Hard upper limit that must never be exceeded -- protection against ever
#     reading a hard disk or USB stick.
MAX_DISKETTENGROESSE = 2_949_120


def format_fuer_groesse(groesse: int) -> Format | None:
    """DE: Format zur Mediengröße oder None. EN: Format for the media size or None."""
    if groesse <= 0 or groesse > MAX_DISKETTENGROESSE:
        return None
    return FORMATE.get(groesse)
