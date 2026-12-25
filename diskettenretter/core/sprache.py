"""
DE: Minimal-Zweisprachigkeit: jeder Text steht im Code als Paar (Deutsch,
    Englisch). Deutsch ist Vorgabe. Bewußt ohne Qt-Linguist, damit auch der
    Kern (Prüfbericht) ohne Qt übersetzt werden kann.
EN: Minimal bilingual support: every text is written in code as a pair
    (German, English). German is the default. Deliberately without Qt
    Linguist so the core (report) can be translated without Qt as well.
"""

from __future__ import annotations

_sprache = "de"


def setzen(sprache: str) -> None:
    global _sprache
    _sprache = "en" if sprache == "en" else "de"


def aktuell() -> str:
    return _sprache


def t(de: str, en: str) -> str:
    """DE: Text in der aktuellen Sprache. EN: Text in the current language."""
    return en if _sprache == "en" else de
