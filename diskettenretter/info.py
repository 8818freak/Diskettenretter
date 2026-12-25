"""
DE: Zentrale Angaben zum Programm (Name, Version, Anbieter).
EN: Central facts about the program (name, version, provider).
"""

from __future__ import annotations

PROGRAMMNAME = "Diskettenretter"
PROGRAMMNAME_EN = "Floppy Rescue"
VERSION = "0.9.1"
BUNDLE_ID = "de.telefonanleitungen.diskettenretter"
ANBIETER = "Telefonanleitungen.de"
WEBSITE = "https://www.telefonanleitungen.de"
COPYRIGHT_JAHR = "2026"
COPYRIGHT_INHABER = "Mathias Herbers (8818freak), Telefonanleitungen.de"
COPYRIGHT = f"© {COPYRIGHT_JAHR} {COPYRIGHT_INHABER}"
# DE: Name des Autors für den Über-Dialog („Programm von …“).
# EN: Author name for the About dialog ("Program by …").
AUTOR = "Mathias"
# DE: Die Kontaktadresse steht absichtlich NICHT hier, sondern wird in
#     kontakt.py erst zur Laufzeit zusammengesetzt (Schutz vor Adresssammlern).
# EN: The contact address is deliberately NOT here; kontakt.py assembles it
#     only at run time (protection against address harvesters).
LIZENZ = "GPL-3.0-only"


def voller_programmname() -> str:
    """DE: Name samt Version. EN: Name including version."""
    return f"{PROGRAMMNAME} {VERSION}"


def copyright_zeile() -> str:
    """DE: Copyright-Zeile (von der GPL-3.0 für interaktive Programme empfohlen).
    EN: Copyright line (recommended by GPL-3.0 for interactive programs)."""
    return f"Copyright (C) {COPYRIGHT_JAHR} {COPYRIGHT_INHABER}"
