"""
DE: Kontaktadresse für Fehlermeldungen. Sie steht absichtlich nirgends im
    Quelltext als zusammenhängender Text oder als mailto-Link, damit
    Adresssammler (Bots, die Repos und Webseiten durchsuchen) sie nicht
    finden. Erst zur Laufzeit wird sie aus Teilen zusammengesetzt und im
    Über-Fenster angezeigt.
EN: Contact address for bug reports. On purpose it never appears in the
    source as contiguous text or as a mailto link, so address harvesters
    (bots crawling repos and websites) cannot find it. It is assembled from
    parts only at run time and shown in the About window.
"""

from __future__ import annotations

# DE: Teile der Adresse (Name, Domain, Endung) -- nicht zusammenfassen!
# EN: Parts of the address (name, domain, suffix) -- do not merge them!
_NAME = ("tele", "fon", "mann")
_DOMAIN = ("tele", "fon", "anlei", "tungen")
_ENDUNG = "de"


def adresse() -> str:
    """DE: Die Adresse als Text (nur zur Laufzeit zusammengesetzt).
    EN: The address as text (assembled only at run time)."""
    return "".join(_NAME) + chr(64) + "".join(_DOMAIN) + "." + _ENDUNG


def mailto() -> str:
    """DE: mailto-Verweis auf die Adresse (nur zur Laufzeit).
    EN: mailto link target for the address (run time only)."""
    return "mail" + "to:" + adresse()


def link_html() -> str:
    """DE: Anklickbarer HTML-Link für Qt-RichText (Über-Fenster).
    EN: Clickable HTML link for Qt rich text (About window)."""
    return f'<a href="{mailto()}">{adresse()}</a>'
