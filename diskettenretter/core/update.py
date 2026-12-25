"""
DE: Optionale Updateprüfung über GitHubs öffentliche Releases-API (wie im
    PDF-Werkzeug). Vorgabe AUS; nur wenn eingeschaltet bzw. über „Nach
    Updates suchen …“ wird EINE unauthentifizierte HTTPS-Anfrage an GitHub
    gestellt -- es werden keine weiteren Daten gesendet. Jeder Fehler (kein
    Netz, Repo noch nicht vorhanden → 404, Zeitüberschreitung, unerwartete
    Antwort) liefert still None.
EN: Optional update check via GitHub's public releases API (as in the PDF
    tool). Default OFF; only when enabled or via "Check for updates …" is
    ONE unauthenticated HTTPS request sent to GitHub -- no other data is
    sent. Any error (no network, repo not existing yet → 404, timeout,
    unexpected response) silently returns None.
"""

from __future__ import annotations

import json
import re
import ssl
import urllib.request
from dataclasses import dataclass

from ..info import VERSION

API_URL = "https://api.github.com/repos/8818freak/Diskettenretter/releases/latest"
WEBSEITE_URL = "https://www.telefonanleitungen.de/diskettenretter"
_TIMEOUT = 5


def _ssl_kontext() -> ssl.SSLContext:
    """DE: certifi-Bündel, falls vorhanden (python.org-Python hat sonst oft
        keine Zertifikate). EN: certifi bundle if available."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        return ssl.create_default_context()


@dataclass
class UpdateInfo:
    version: str
    url: str


def version_tupel(text: str) -> tuple[int, ...]:
    """DE: "v1.2.3"/"1.2" -> (1, 2, 3)/(1, 2). EN: version text to tuple."""
    z = re.findall(r"\d+", text)
    return tuple(int(x) for x in z) if z else (0,)


def neueste_version_pruefen(url: str = API_URL) -> UpdateInfo | None:
    """DE: UpdateInfo bei neuerer Version, sonst (auch bei jedem Fehler) None.
    EN: UpdateInfo if a newer version exists, else (also on any error) None."""
    try:
        anfrage = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json", "User-Agent": "diskettenretter-update-check"})
        with urllib.request.urlopen(anfrage, timeout=_TIMEOUT, context=_ssl_kontext()) as antwort:
            daten = json.loads(antwort.read().decode("utf-8"))
        tag = daten.get("tag_name") or ""
        if tag and version_tupel(tag) > version_tupel(VERSION):
            return UpdateInfo(tag.lstrip("vV"), daten.get("html_url") or WEBSEITE_URL)
        return None
    except Exception:  # noqa: BLE001 -- darf die App nie stören / must never disturb the app
        return None
