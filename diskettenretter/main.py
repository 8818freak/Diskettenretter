"""
DE: Einstiegspunkt. Ohne Argumente startet die Oberfläche. Zusätzlich:

      --cli                     ohne Oberfläche lesen (für Skripte/Tests)
      --laufwerk X              Laufwerk: Schlüssel (usb:…), Gerät (disk3) oder "auto"
      --ziel ORDNER             Zielordner fürs ZIP (Vorgabe: Downloads)
      --versuche N              max. Versuche je schwachem Sektor (Vorgabe 50)
      --bestaetigung N          nötige identische Lesungen (Vorgabe 3)
      --sitzung DATEI           vorhandene Sitzung fortsetzen
      --name NAME               Diskettenname (sonst Label)
      --sprache de|en           Sprache des Berichts
      --geloeschte              gelöschte Dateien mitretten
      --pause MS                Pause nach jeder Lesung (Vorgabe 20 ms, schont den USB-Bus)
      --zeitlimit S             eigenes Zeitlimit je Lesung (Vorgabe 20 s)
      --sektorweise             auch die schnellen Durchgänge sektorweise lesen
      --sim ABBILD [--sim-schwach 1,2] [--sim-hart 3]   simuliertes Laufwerk

EN: Entry point. Without arguments the GUI starts. Additionally the options
    above (CLI mode for scripts/tests, simulated drive for demos).
"""

from __future__ import annotations

import argparse
import os
import sys
import time


def _sim_laufwerke(args) -> list:
    if not args.sim:
        return []
    from .core.laufwerke import SimLaufwerk, SimZugriff
    with open(args.sim, "rb") as f:
        abbild = f.read()
    zahlen = lambda s: {int(x) for x in s.split(",") if x.strip()} if s else set()  # noqa: E731
    z = SimZugriff(abbild, hart=zahlen(args.sim_hart), schwach=zahlen(args.sim_schwach),
                   seed=None, verzoegerung=args.sim_verzoegerung)
    return [SimLaufwerk(z, "sim:A", "Simulation A"),
            SimLaufwerk(SimZugriff(abbild, hart=zahlen(args.sim_hart), seed=None,
                                   verzoegerung=args.sim_verzoegerung), "sim:B", "Simulation B")]


def _cli(args) -> int:
    from .core import bericht, laufwerke, sprache
    from .core.leser import Einstellungen, Leser
    from .core.sitzung import Sitzung, Zustand
    sprache.setzen(args.sprache)
    liste = _sim_laufwerke(args) + laufwerke.entdecken()
    lw = None
    for l in liste:
        if args.laufwerk in ("auto", None) and l.hat_medium:
            lw = l
            break
        if args.laufwerk and (l.schluessel == args.laufwerk or (l.geraet or "").endswith(args.laufwerk)):
            lw = l
            break
    if lw is None or not lw.hat_medium:
        print("Kein passendes Laufwerk mit Diskette / no matching drive with floppy:")
        for l in liste:
            print("  ", l.schluessel, l.anzeige())
        return 2
    print(f"Laufwerk / drive: {lw.schluessel} – {lw.anzeige()}", flush=True)
    s = Sitzung.laden(args.sitzung) if args.sitzung else Sitzung(lw.groesse, args.bestaetigung)
    zugriff = laufwerke.oeffnen(lw)
    s.laufwerke[lw.schluessel] = lw.name
    letzte = [None]
    # DE: Sitzung laufend sichern; Strg-C/SIGTERM bricht sauber ab (nach der
    #     gerade laufenden Lesung), danach wird das Teilergebnis exportiert.
    # EN: Save the session continuously; Ctrl-C/SIGTERM cancels cleanly
    #     (after the read in progress), then the partial result is exported.
    import signal
    import threading
    ziel = args.ziel or os.path.expanduser("~/Downloads")
    os.makedirs(ziel, exist_ok=True)
    sitzungsdatei = args.sitzung or os.path.join(
        ziel, time.strftime("%Y-%m-%d_%H-%M-%S") + "_" + lw.schluessel.replace(":", "_") + ".drsitzung")
    abbruch = threading.Event()

    def _signal(_n, _f):
        print("Abbruch angefordert / cancel requested – warte auf laufende Lesung …", flush=True)
        abbruch.set()

    signal.signal(signal.SIGINT, _signal)
    signal.signal(signal.SIGTERM, _signal)

    def fortschritt(f):
        key = (f.phase, f.durchgang if f.phase == "schnell" else f.erledigt)
        if key != letzte[0] or f.phase == "fertig":
            letzte[0] = key
            rest = f"{int(f.restzeit or 0)} s"
            if f.phase == "schnell":
                print(f"  schnell/fast {f.durchgang}/{f.durchgaenge} … (Rest/left ~{rest})", flush=True)
            elif f.phase == "wiederholung":
                print(f"  Wiederholung/retry Sektor {f.erledigt + 1}/{f.gesamt} LBA {f.lba}", flush=True)

    leser = Leser(s, zugriff, lw.schluessel,
                  Einstellungen(bestaetigung=args.bestaetigung, max_versuche=args.versuche,
                                pause_ms=args.pause, zeitlimit=args.zeitlimit,
                                spurweise=not args.sektorweise),
                  fortschritt, abbruch=abbruch,
                  zwischenspeichern=lambda: s.speichern(sitzungsdatei))
    try:
        leser.ausfuehren()
    finally:
        if not isinstance(lw, laufwerke.SimLaufwerk):
            leser.freigeben()
    z = s.zaehlung()
    print(f"gut/good {z[Zustand.GUT]}  unsicher/unsure {z[Zustand.UNSICHER]}  "
          f"unlesbar/unreadable {z[Zustand.UNLESBAR]}  ungelesen/unread {z[Zustand.UNGELESEN]}")
    s.speichern(sitzungsdatei)
    print("Sitzung / session:", sitzungsdatei)
    erg = bericht.exportieren(s, ziel, args.name, args.geloeschte)
    print("ZIP:", erg["zip"])
    for p, bl in erg["betroffen"].items():
        bloecke = [b for b, _, _ in bl]
        print("  betroffen/affected:", p, "Blöcke/blocks", bloecke[:30], "…" if len(bloecke) > 30 else "")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="diskettenretter")
    p.add_argument("--cli", action="store_true")
    p.add_argument("--laufwerk", default="auto")
    p.add_argument("--ziel")
    p.add_argument("--versuche", type=int, default=50)
    p.add_argument("--bestaetigung", type=int, default=3)
    p.add_argument("--sitzung")
    p.add_argument("--name")
    p.add_argument("--sprache", default="de")
    p.add_argument("--geloeschte", action="store_true")
    p.add_argument("--pause", type=int, default=20, help="ms nach jeder Lesung / after each read")
    p.add_argument("--zeitlimit", type=float, default=20.0, help="s je Lesung / per read")
    p.add_argument("--sektorweise", action="store_true", help="nicht spurweise lesen / no track reads")
    p.add_argument("--sim")
    p.add_argument("--sim-schwach", default="")
    p.add_argument("--sim-hart", default="")
    p.add_argument("--sim-verzoegerung", type=float, default=0.0)
    # DE: macOS übergibt beim Start aus dem Finder manchmal -psn_…
    # EN: macOS sometimes passes -psn_… when launched from Finder.
    args, _rest = p.parse_known_args()
    if args.cli:
        return _cli(args)

    from PySide6.QtWidgets import QApplication
    from .gui.hauptfenster import Hauptfenster
    app = QApplication(sys.argv[:1])
    app.setOrganizationName("Telefonanleitungen.de")
    app.setApplicationName("Diskettenretter")
    app.setStyleSheet("QPushButton { padding: 4px 12px; }")
    from pathlib import Path
    from PySide6.QtGui import QIcon
    symbol = Path(__file__).parent / "bilder" / "symbol.png"
    if symbol.exists():
        app.setWindowIcon(QIcon(str(symbol)))
    fenster = Hauptfenster(_sim_laufwerke(args))
    fenster.show()
    if os.environ.get("DISKETTENRETTER_SELBSTTEST"):
        # DE: Starttest für den Build: Fenster öffnen und nach 3 s beenden.
        # EN: Start test for the build: open window and quit after 3 s.
        from PySide6.QtCore import QTimer
        QTimer.singleShot(3000, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
