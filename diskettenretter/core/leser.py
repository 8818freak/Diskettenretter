"""
DE: Lesestrategie für (auch beschädigte) Disketten.

    1. Schnelle Durchgänge: spurweise lesen (eine Leseanforderung je
       Spurseite). Schlägt eine Spur fehl, werden ihre Sektoren einzeln
       gelesen. Es werden so viele Durchgänge gemacht, wie Bestätigungen
       nötig sind (Vorgabe 3) -- jeder Sektor braucht ja mehrere
       übereinstimmende Lesungen. Spuren, deren Sektoren alle schon
       bestätigt sind, werden übersprungen (wichtig beim Fortsetzen oder
       beim zweiten Laufwerk).
    2. Wiederholungen: Jeder noch nicht bestätigte Sektor wird einzeln bis zu
       ``max_versuche`` mal gelesen, bis ``bestaetigung`` Lesungen
       übereinstimmen. Zwischendurch wird neu positioniert (eine
       Nachbarspur bzw. gelegentlich Spur 0 gelesen), damit der Kopf neu
       anfährt und kein Laufwerkspuffer dieselben Daten wiederholt.

EN: Read strategy for (also damaged) floppies.

    1. Fast passes: read track by track (one read request per track side).
       If a track fails, its sectors are read one by one. As many passes are
       made as confirmations are needed (default 3) -- every sector needs
       several matching reads. Tracks whose sectors are all confirmed
       already are skipped (important when resuming or with the second
       drive).
    2. Retries: every still unconfirmed sector is read individually up to
       ``max_versuche`` times until ``bestaetigung`` reads match. In between
       the head is repositioned (reading a neighbouring track, now and then
       track 0), so the head approaches anew and no drive buffer repeats
       the same data.
"""

from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass
from typing import Callable

from .geometrie import SEKTORGROESSE
from .laufwerke import Zugriff
from .sitzung import Sitzung


@dataclass
class Einstellungen:
    """DE: Lese-Einstellungen. EN: Read settings."""

    bestaetigung: int = 3          # DE: übereinstimmende Lesungen / EN: matching reads
    max_versuche: int = 50         # DE: Wiederholungen je schwachem Sektor / EN: retries per weak sector
    neupositionieren_alle: int = 1 # DE: alle n Versuche neu positionieren (0 = nie) / EN: reposition every n
    schnell_durchgaenge: int = 0   # DE: 0 = so viele wie Bestätigungen / EN: 0 = as many as confirmations
    wiederholen: bool = True       # DE: Phase 2 durchführen / EN: run phase 2
    # DE: Bus schonen (Erkenntnis aus dem Praxistest 25.12.2026: zwei
    #     USB-Diskettenlaufwerke am selben Hub stören sich; Fehlerwieder-
    #     holungen des Treibers blockieren den Bus z. T. sehr lange).
    # EN: Spare the bus (lesson from the field test on 2026-12-25: two USB
    #     floppy drives on the same hub interfere; driver retries on errors
    #     can block the bus for a long time).
    pause_ms: int = 20             # DE: Pause nach jeder Lesung / EN: pause after each read
    fehlerpause_ms: int = 1500     # DE: Pause nach Lesefehler / EN: pause after a read error
    zeitlimit: float = 20.0        # DE: eigenes Zeitlimit je Lesung (s) / EN: own per-read time limit (s)
    spurweise: bool = True         # DE: schnelle Durchgänge spurweise / EN: fast passes track-wise


@dataclass
class Fortschritt:
    """DE: Fortschrittsmeldung. EN: Progress report."""

    phase: str                 # "schnell" | "wiederholung" | "fertig"
    durchgang: int
    durchgaenge: int
    erledigt: int
    gesamt: int
    restzeit: float | None     # DE: Sekunden (Schätzung) / EN: seconds (estimate)
    lba: int | None = None
    text: str = ""


class Abgebrochen(Exception):
    pass


class _LeseArbeiter:
    """
    DE: Führt jede Gerätelesung in einem eigenen Hintergrund-Thread aus. So
        greifen Abbrechen und das eigene Zeitlimit sofort, auch wenn der
        Treiber in einer Lesung minutenlang hängt (Fehlerwiederholungen).
        Eine hängende Lesung läuft im Kern weiter; die nächste wartet, bis
        sie zurückkommt (ebenfalls abbrechbar). Das Gerät wird erst
        geschlossen, wenn keine Lesung mehr läuft.
    EN: Runs every device read in its own background thread. Cancel and the
        own time limit thus take effect immediately even if the driver hangs
        in a read for minutes (error retries). A hanging read continues in
        the kernel; the next one waits until it returns (also cancellable).
        The device is only closed once no read is running.
    """

    def __init__(self, zugriff: Zugriff, abbruch: threading.Event):
        self.z = zugriff
        self.abbruch = abbruch
        self._lock = threading.Lock()
        self._fertig = threading.Event()
        self._fertig.set()
        self._ergebnis = None
        self._schliessen = False

    def _lauf(self, versatz: int, laenge: int) -> None:
        try:
            self._ergebnis = ("ok", self.z.lesen(versatz, laenge))
        except BaseException as e:  # noqa: BLE001
            self._ergebnis = ("fehler", e)
        with self._lock:
            self._fertig.set()
            if self._schliessen:
                self._zu()

    def _warten(self, frist: float | None) -> bool:
        ende = None if frist is None else time.monotonic() + frist
        while not self._fertig.wait(0.1):
            if self.abbruch.is_set():
                raise Abgebrochen()
            if ende is not None and time.monotonic() > ende:
                return False
        return True

    def lesen(self, versatz: int, laenge: int, zeitlimit: float) -> bytes:
        # DE: Hängt noch eine alte Lesung, erst auf sie warten.
        # EN: If an old read still hangs, wait for it first.
        self._warten(None)
        self._fertig.clear()
        threading.Thread(target=self._lauf, args=(versatz, laenge), daemon=True).start()
        if not self._warten(zeitlimit):
            raise OSError(60, f"Zeitlimit {zeitlimit:.0f} s überschritten / time limit exceeded")
        art, wert = self._ergebnis
        if art == "fehler":
            raise wert
        return wert

    def _zu(self) -> None:
        try:
            self.z.schliessen()
        except Exception:  # noqa: BLE001
            pass

    def freigeben(self) -> None:
        """DE: Gerät schließen, sobald keine Lesung mehr läuft.
        EN: Close the device as soon as no read is running."""
        with self._lock:
            if self._fertig.is_set():
                self._zu()
            else:
                self._schliessen = True


class Leser:
    """DE: Führt Lesedurchgänge auf einer Sitzung aus.
    EN: Runs read passes on a session."""

    def __init__(self, sitzung: Sitzung, zugriff: Zugriff, laufwerk: str,
                 einstellungen: Einstellungen,
                 fortschritt: Callable[[Fortschritt], None] | None = None,
                 sektor_geaendert: Callable[[list[int]], None] | None = None,
                 abbruch: threading.Event | None = None,
                 zwischenspeichern: Callable[[], None] | None = None,
                 speicher_intervall: float = 30.0) -> None:
        if zugriff.groesse != sitzung.format.groesse:
            raise ValueError("Diskettengröße paßt nicht zur Sitzung / floppy size does not match session")
        self.s = sitzung
        self.z = zugriff
        self.lw = laufwerk
        self.e = einstellungen
        self.s.bestaetigung = einstellungen.bestaetigung
        self.fortschritt = fortschritt or (lambda f: None)
        self.geaendert = sektor_geaendert or (lambda l: None)
        self.abbruch = abbruch or threading.Event()
        self.zufall = random.Random()
        self.zeit_spur: list[float] = []
        self.zeit_sektor: list[float] = []
        # DE: Regelmäßiges Zwischenspeichern der Sitzung (im Lesethread, also
        #     ohne Konkurrenz), damit bei Abbruch/Absturz nichts verloren geht.
        # EN: Periodic session saving (in the reader thread, so no races), so
        #     nothing is lost on cancel/crash.
        self.zwischenspeichern = zwischenspeichern
        self.speicher_intervall = speicher_intervall
        self._gespeichert = time.monotonic()
        self.arbeiter = _LeseArbeiter(zugriff, self.abbruch)

    def freigeben(self) -> None:
        """DE: Gerät schließen (ggf. verzögert, falls eine Lesung hängt).
        EN: Close the device (deferred if a read is hanging)."""
        self.arbeiter.freigeben()

    def _pause(self, ms: int) -> None:
        if ms > 0 and self.abbruch.wait(ms / 1000):
            raise Abgebrochen()

    # ------------------------------------------------------------------
    def _pruefen(self) -> None:
        if self.zwischenspeichern and time.monotonic() - self._gespeichert > self.speicher_intervall:
            self._gespeichert = time.monotonic()
            try:
                self.zwischenspeichern()
            except Exception:  # noqa: BLE001
                pass
        if self.abbruch.is_set():
            raise Abgebrochen()

    def _lies_bereich(self, lba: int, anzahl: int) -> bool:
        """DE: Liest ``anzahl`` Sektoren ab ``lba`` in einem Zug; trägt Daten
            oder (bei anzahl == 1) Fehler ein. Gibt False bei Fehler zurück.
        EN: Reads ``anzahl`` sectors starting at ``lba`` in one go; records
            data or (if anzahl == 1) errors. Returns False on error."""
        t0 = time.monotonic()
        try:
            daten = self.arbeiter.lesen(lba * SEKTORGROESSE, anzahl * SEKTORGROESSE, self.e.zeitlimit)
        except OSError:
            if anzahl == 1:
                self.s.sektoren[lba].fehler_hinzu(self.lw)
                self.zeit_sektor.append(time.monotonic() - t0)
            self._pause(self.e.fehlerpause_ms)
            return False
        dt = time.monotonic() - t0
        self._pause(self.e.pause_ms)
        (self.zeit_spur if anzahl > 1 else self.zeit_sektor).append(dt)
        for i in range(anzahl):
            self.s.sektoren[lba + i].daten_hinzu(daten[i * SEKTORGROESSE:(i + 1) * SEKTORGROESSE], self.lw)
        return True

    def _bestaetigt(self, lba: int) -> bool:
        return self.s.sektoren[lba].bestaetigt(self.e.bestaetigung)

    @staticmethod
    def _mittel(werte: list[float], vorgabe: float) -> float:
        w = werte[-50:]
        return sum(w) / len(w) if w else vorgabe

    # ------------------------------------------------------------------
    def ausfuehren(self) -> bool:
        """DE: Alle Phasen; True = vollständig, False = abgebrochen.
        EN: All phases; True = complete, False = cancelled."""
        fmt = self.s.format
        self.s.laufwerke.setdefault(self.lw, self.lw)
        try:
            n = self.e.schnell_durchgaenge or self.e.bestaetigung
            for d in range(1, n + 1):
                self._schneller_durchgang(d, n)
            if self.e.wiederholen:
                self._wiederholungen()
        except Abgebrochen:
            self.fortschritt(Fortschritt("fertig", 0, 0, 0, 0, 0, None, "abgebrochen"))
            return False
        self.fortschritt(Fortschritt("fertig", 0, 0, fmt.anzahl_sektoren, fmt.anzahl_sektoren, 0))
        return True

    def _schneller_durchgang(self, d: int, n: int) -> None:
        fmt = self.s.format
        spuren = [(c, h) for c in range(fmt.spuren) for h in range(fmt.seiten)]
        offen = [(c, h) for c, h in spuren
                 if not all(self._bestaetigt(l) for l in range(fmt.spur_start(c, h),
                                                               fmt.spur_start(c, h) + fmt.sektoren))]
        eintrag = {"laufwerk": self.lw, "art": "schnell", "nummer": d, "beginn": time.time(),
                   "spuren": len(offen), "spurfehler": 0, "abgebrochen": True}
        self.s.durchgaenge.append(eintrag)
        if not offen:
            eintrag["abgebrochen"] = False
            eintrag["ende"] = time.time()
            return
        for i, (c, h) in enumerate(offen):
            self._pruefen()
            start = fmt.spur_start(c, h)
            if not self.e.spurweise:
                for l in range(start, start + fmt.sektoren):
                    self._pruefen()
                    if not self._bestaetigt(l):
                        self._lies_bereich(l, 1)
            elif not self._lies_bereich(start, fmt.sektoren):
                eintrag["spurfehler"] += 1
                # DE: Spur am Stück fehlgeschlagen -> Sektor für Sektor.
                # EN: Whole-track read failed -> sector by sector.
                for l in range(start, start + fmt.sektoren):
                    self._pruefen()
                    self._lies_bereich(l, 1)
            self.geaendert(list(range(start, start + fmt.sektoren)))
            rest_spuren = (len(offen) - i - 1) + len(offen) * (n - d)
            restzeit = rest_spuren * self._mittel(self.zeit_spur, 0.4)
            self.fortschritt(Fortschritt("schnell", d, n, i + 1, len(offen), restzeit, start,
                                         f"{c}/{h}"))
        eintrag["abgebrochen"] = False
        eintrag["ende"] = time.time()

    def _neupositionieren(self, lba: int, runde: int) -> None:
        """DE: Kopf woandershin bewegen (Nachbarspur, jedes 10. Mal Spur 0).
        EN: Move the head elsewhere (neighbour track, every 10th time track 0)."""
        fmt = self.s.format
        c, h, _ = fmt.chs(lba)
        if runde % 10 == 9:
            ziel_c = 0 if c > 0 else fmt.spuren - 1
        else:
            abstand = self.zufall.randint(1, 5) * self.zufall.choice((-1, 1))
            ziel_c = min(max(c + abstand, 0), fmt.spuren - 1)
            if ziel_c == c:
                ziel_c = c + 1 if c + 1 < fmt.spuren else c - 1
        ziel = fmt.lba(ziel_c, self.zufall.randrange(fmt.seiten), self.zufall.randint(1, fmt.sektoren))
        # DE: Das Ergebnis zählt als zusätzliche Lesung des Zielsektors.
        # EN: The result counts as an extra read of the target sector.
        self._lies_bereich(ziel, 1)

    def _wiederholungen(self) -> None:
        fmt = self.s.format
        offen = [l for l in range(fmt.anzahl_sektoren) if not self._bestaetigt(l)]
        eintrag = {"laufwerk": self.lw, "art": "wiederholung", "beginn": time.time(),
                   "sektoren": len(offen), "versuche": 0, "gerettet": 0, "abgebrochen": True}
        self.s.durchgaenge.append(eintrag)
        np_alle = max(0, self.e.neupositionieren_alle)
        faktor = 1 + (1 / np_alle if np_alle else 0)
        for i, lba in enumerate(offen):
            versuche = 0
            while versuche < self.e.max_versuche and not self._bestaetigt(lba):
                self._pruefen()
                if np_alle and versuche % np_alle == 0 and versuche > 0:
                    self._neupositionieren(lba, versuche // np_alle)
                self._lies_bereich(lba, 1)
                versuche += 1
                eintrag["versuche"] += 1
                if versuche % 5 == 0 or self._bestaetigt(lba):
                    self.geaendert([lba])
                    rest = ((self.e.max_versuche - versuche)
                            + (len(offen) - i - 1) * self.e.max_versuche) * faktor
                    self.fortschritt(Fortschritt(
                        "wiederholung", versuche, self.e.max_versuche, i, len(offen),
                        rest * self._mittel(self.zeit_sektor, 0.25), lba))
            if self._bestaetigt(lba):
                eintrag["gerettet"] += 1
            self.geaendert([lba])
        eintrag["abgebrochen"] = False
        eintrag["ende"] = time.time()
