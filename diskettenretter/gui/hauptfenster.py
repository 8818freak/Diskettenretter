"""
DE: Hauptfenster: Laufwerkswahl, Einstellungen, Start/Abbrechen, Sektorkarte,
    Fortschritt mit Restzeit, Dateiliste, Sitzungen, ZIP-Ausgabe und die
    Führung beim Umstecken in das zweite Laufwerk.
EN: Main window: drive selection, settings, start/cancel, sector map,
    progress with remaining time, file list, sessions, ZIP output and the
    guidance when moving the floppy to the second drive.
"""

from __future__ import annotations

import os
import sys
import threading
import time

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox,
                               QProgressBar, QPushButton, QSpinBox, QSplitter, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import info
from ..core import bericht, laufwerke, sprache
from ..core.leser import Abgebrochen, Einstellungen, Fortschritt, Leser
from ..core.sitzung import Sitzung, Zustand
from ..core.sprache import t
from .widgets import FARBEN, Einblendung, Sektorkarte


def _dauer(sek: float | None) -> str:
    if sek is None:
        return "–"
    sek = int(max(0, sek))
    if sek >= 3600:
        return f"{sek // 3600}:{sek // 60 % 60:02d}:{sek % 60:02d}"
    return f"{sek // 60}:{sek % 60:02d}"


class LeseThread(QThread):
    """DE: Führt den Leser im Hintergrund aus. EN: Runs the reader in the background."""

    fortschritt = Signal(object)
    sektoren = Signal(list)
    fertig = Signal(bool, str)

    def __init__(self, sitzung, laufwerk, einstellungen, parent=None):
        super().__init__(parent)
        self.sitzung = sitzung
        self.laufwerk = laufwerk
        self.einstellungen = einstellungen
        self.abbruch = threading.Event()

    def run(self) -> None:
        zugriff = None
        leser = None
        try:
            zugriff = laufwerke.oeffnen(self.laufwerk)
            if zugriff.groesse != self.sitzung.format.groesse:
                raise laufwerke.KeinDiskettenlaufwerk(
                    t("Diskettenformat paßt nicht zur Sitzung.", "Floppy format does not match the session."))
            # DE: Gleiche Diskette? Bootsektor vergleichen (nur bei Fortsetzung).
            # EN: Same floppy? Compare boot sector (only when continuing).
            leser = Leser(self.sitzung, zugriff, self.laufwerk.schluessel, self.einstellungen,
                          self.fortschritt.emit, self.sektoren.emit, self.abbruch,
                          zwischenspeichern=(lambda: self.sitzung.speichern(self.sitzungspfad))
                          if getattr(self, "sitzungspfad", None) else None)
            kennung = self.sitzung.bootsektor_kennung()
            if kennung is not None:
                treffer = 0
                for _ in range(3):
                    try:
                        if leser.arbeiter.lesen(0, 512, self.einstellungen.zeitlimit) == kennung:
                            treffer += 1
                    except OSError:
                        pass
                if treffer == 0:
                    raise laufwerke.KeinDiskettenlaufwerk(t(
                        "Das ist offenbar eine andere Diskette (Bootsektor weicht ab).",
                        "This seems to be a different floppy (boot sector differs)."))
            self.sitzung.laufwerke[self.laufwerk.schluessel] = self.laufwerk.name
            ok = leser.ausfuehren()
            self.fertig.emit(ok, "")
        except Abgebrochen:
            self.fertig.emit(False, "")
        except laufwerke.KeineBerechtigung as e:
            self.fertig.emit(False, t("Keine Berechtigung: ", "No permission: ") + str(e))
        except Exception as e:  # noqa: BLE001
            self.fertig.emit(False, str(e))
        finally:
            if zugriff is not None and not isinstance(self.laufwerk, laufwerke.SimLaufwerk):
                if leser is not None:
                    leser.freigeben()
                else:
                    zugriff.schliessen()


class BeigabenListe(QListWidget):
    """DE: Liste der Beigaben mit Drag & Drop. EN: list of extras with drag & drop."""

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setSelectionMode(QListWidget.ExtendedSelection)

    def hinzu(self, pfad: str) -> None:
        for i in range(self.count()):
            if self.item(i).data(Qt.UserRole) == pfad:
                return
        it = QListWidgetItem(os.path.basename(pfad) + ("/" if os.path.isdir(pfad) else ""))
        it.setData(Qt.UserRole, pfad)
        it.setToolTip(pfad)
        self.addItem(it)

    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dragMoveEvent(self, ev) -> None:
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev) -> None:
        for u in ev.mimeData().urls():
            if u.isLocalFile():
                self.hinzu(u.toLocalFile())
        ev.acceptProposedAction()


class Hauptfenster(QMainWindow):
    # DE: Ergebnis der Updateprüfung (UpdateInfo oder None, manuell?).
    # EN: update check result (UpdateInfo or None, manual?).
    update_gefunden = Signal(object, bool)

    def __init__(self, sim_laufwerke: list | None = None):
        super().__init__()
        self.einst = QSettings()
        sprache.setzen(self.einst.value("sprache", "de"))
        self.sim_laufwerke = sim_laufwerke or []
        self.laufwerksliste: list[laufwerke.Laufwerk] = []
        self.sitzung: Sitzung | None = None
        self.sitzungspfad: str | None = None
        self.thread: LeseThread | None = None
        self.analyse = None
        self.warte_auf_b: str | None = None
        self.warte_auf_anderes = False
        self.genutzte_laufwerke: set[str] = set()
        self._letzter_fortschritt = 0.0
        self._bauen()
        self._texte()
        self.laufwerke_suchen()
        self._suchtimer = QTimer(self, interval=3000, timeout=self._hintergrundsuche)
        self._suchtimer.start()

    # ------------------------------------------------------------------
    # DE: Aufbau. EN: construction.
    def _bauen(self) -> None:
        zentral = QWidget()
        self.setCentralWidget(zentral)
        haupt = QVBoxLayout(zentral)

        # DE: Hinweisleiste fürs Umstecken. EN: banner for moving the floppy.
        self.banner = QFrame()
        self.banner.setStyleSheet("QFrame { background: #fff3c4; border: 1px solid #e0b000; border-radius: 6px; }"
                                  "QLabel { color: #3a2a00; font-size: 14px; font-weight: bold; }")
        bl = QHBoxLayout(self.banner)
        self.banner_text = QLabel()
        self.banner_text.setWordWrap(True)
        self.banner_ueberspringen = QPushButton()
        self.banner_ueberspringen.clicked.connect(self._b_ueberspringen)
        bl.addWidget(self.banner_text, 1)
        bl.addWidget(self.banner_ueberspringen)
        self.banner.hide()
        haupt.addWidget(self.banner)

        # DE: Laufwerke. EN: drives.
        self.gruppe_lw = QGroupBox()
        g = QGridLayout(self.gruppe_lw)
        self.lbl_a = QLabel()
        self.combo_a = QComboBox()
        self.combo_a.setMinimumWidth(380)
        self.btn_suchen = QPushButton()
        self.btn_suchen.clicked.connect(self.laufwerke_suchen)
        self.chk_b = QCheckBox()
        self.combo_b = QComboBox()
        g.addWidget(self.lbl_a, 0, 0)
        g.addWidget(self.combo_a, 0, 1)
        g.addWidget(self.btn_suchen, 0, 2)
        g.addWidget(self.chk_b, 1, 0)
        g.addWidget(self.combo_b, 1, 1)
        self.chk_wechsel = QCheckBox()
        self.chk_wechsel.setChecked(self.einst.value("wechsel_anbieten", "true") == "true")
        self.chk_wechsel.toggled.connect(lambda v: self.einst.setValue("wechsel_anbieten", "true" if v else "false"))
        g.addWidget(self.chk_wechsel, 1, 2)
        self.chk_b.setChecked(self.einst.value("zweites_laufwerk", "false") == "true")
        self.chk_b.toggled.connect(lambda v: self.einst.setValue("zweites_laufwerk", "true" if v else "false"))
        self.lbl_hub = QLabel()
        self.lbl_hub.setWordWrap(True)
        self.lbl_hub.setStyleSheet("color: #8a5a00; font-size: 11px;")
        g.addWidget(self.lbl_hub, 2, 0, 1, 3)
        self.lbl_vmware = QLabel()
        self.lbl_vmware.setWordWrap(True)
        self.lbl_vmware.setStyleSheet("QLabel { background: #fff3c4; color: #3a2a00; padding: 4px; "
                                      "border-radius: 4px; font-size: 11px; }")
        self.lbl_vmware.setVisible(laufwerke.vmware_usb_aktiv())
        g.addWidget(self.lbl_vmware, 3, 0, 1, 3)
        g.setColumnStretch(1, 1)
        haupt.addWidget(self.gruppe_lw)

        # DE: Einstellungen. EN: settings.
        self.gruppe_einst = QGroupBox()
        e = QGridLayout(self.gruppe_einst)
        self.lbl_best = QLabel()
        self.spin_best = QSpinBox(minimum=2, maximum=10, value=int(self.einst.value("bestaetigung", 3)))
        self.lbl_vers = QLabel()
        self.spin_vers = QSpinBox(minimum=1, maximum=500, value=int(self.einst.value("versuche", 50)))
        self.lbl_np = QLabel()
        self.spin_np = QSpinBox(minimum=0, maximum=50, value=int(self.einst.value("neupositionieren", 1)))
        self.chk_geloescht = QCheckBox()
        self.chk_geloescht.setChecked(self.einst.value("geloeschte", "false") == "true")
        e.addWidget(self.lbl_best, 0, 0)
        e.addWidget(self.spin_best, 0, 1)
        e.addWidget(self.lbl_vers, 0, 2)
        e.addWidget(self.spin_vers, 0, 3)
        e.addWidget(self.lbl_np, 0, 4)
        e.addWidget(self.spin_np, 0, 5)
        e.addWidget(self.chk_geloescht, 1, 0, 1, 2)
        self.lbl_pause = QLabel()
        self.spin_pause = QSpinBox(minimum=0, maximum=5000, singleStep=10,
                                   value=int(self.einst.value("pause_ms", 20)))
        self.spin_pause.setSuffix(" ms")
        self.lbl_zeitlimit = QLabel()
        self.spin_zeitlimit = QSpinBox(minimum=2, maximum=300, value=int(self.einst.value("zeitlimit", 20)))
        self.spin_zeitlimit.setSuffix(" s")
        self.chk_spurweise = QCheckBox()
        self.chk_spurweise.setChecked(self.einst.value("spurweise", "true") == "true")
        e.addWidget(self.chk_spurweise, 1, 2)
        e.addWidget(self.lbl_pause, 1, 3)
        e.addWidget(self.spin_pause, 1, 4)
        zl = QHBoxLayout()
        zl.addWidget(self.lbl_zeitlimit)
        zl.addWidget(self.spin_zeitlimit)
        e.addLayout(zl, 1, 5)
        self.lbl_name = QLabel()
        self.edit_name = QLineEdit()
        self.lbl_ziel = QLabel()
        self.edit_ziel = QLineEdit(self.einst.value(
            "zielordner", QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)))
        self.edit_ziel.setReadOnly(True)
        self.btn_ziel = QPushButton()
        self.btn_ziel.clicked.connect(self._ziel_waehlen)
        e.addWidget(self.lbl_name, 2, 0)
        e.addWidget(self.edit_name, 2, 1, 1, 2)
        self.lbl_ordner = QLabel()
        self.lbl_ordner.setStyleSheet("color: #555;")
        e.addWidget(self.lbl_ordner, 3, 0, 1, 6)
        e.addWidget(self.lbl_ziel, 2, 3)
        e.addWidget(self.edit_ziel, 2, 4)
        e.addWidget(self.btn_ziel, 2, 5)
        e.setColumnStretch(4, 1)
        haupt.addWidget(self.gruppe_einst)

        # DE: Knöpfe. EN: buttons.
        knoepfe = QHBoxLayout()
        self.btn_start = QPushButton()
        self.btn_start.setDefault(True)
        self.btn_start.clicked.connect(lambda: self.starten(neu=True))
        self.btn_weiter = QPushButton()
        self.btn_weiter.clicked.connect(lambda: self.starten(neu=False))
        self.btn_abbruch = QPushButton()
        self.btn_abbruch.clicked.connect(self.abbrechen)
        self.btn_zip = QPushButton()
        self.btn_zip.clicked.connect(self.zip_erstellen)
        for b in (self.btn_start, self.btn_weiter, self.btn_abbruch, self.btn_zip):
            knoepfe.addWidget(b)
        knoepfe.addStretch(1)
        haupt.addLayout(knoepfe)

        # DE: Karte + Dateiliste. EN: map + file list.
        teiler = QSplitter(Qt.Horizontal)
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        self.karte = Sektorkarte()
        self.karte.info = self._sektor_info
        self.karte.sektor_gewaehlt.connect(lambda l: self.statusBar().showMessage(self._sektor_info(l), 15000))
        ll.addWidget(self.karte, 1)
        self.legende = QLabel()
        ll.addWidget(self.legende)
        self.zaehler = QLabel()
        ll.addWidget(self.zaehler)
        teiler.addWidget(links)
        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(0, 0, 0, 0)
        self.liste = QTreeWidget()
        self.liste.setColumnCount(4)
        self.liste.setRootIsDecorated(False)
        self.liste.setSortingEnabled(True)
        self.liste.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.liste.itemDoubleClicked.connect(self._datei_oeffnen)
        rl.addWidget(self.liste, 3)
        dk = QHBoxLayout()
        self.btn_herausholen = QPushButton()
        self.btn_herausholen.clicked.connect(self.dateien_herausholen)
        dk.addWidget(self.btn_herausholen)
        dk.addStretch(1)
        rl.addLayout(dk)
        self.lbl_beigaben = QLabel()
        rl.addWidget(self.lbl_beigaben)
        self.beigaben = BeigabenListe()
        rl.addWidget(self.beigaben, 1)
        bk = QHBoxLayout()
        self.btn_beigabe_hinzu = QPushButton()
        self.btn_beigabe_hinzu.clicked.connect(self._beigabe_hinzu)
        self.btn_beigabe_weg = QPushButton()
        self.btn_beigabe_weg.clicked.connect(lambda: [self.beigaben.takeItem(self.beigaben.row(i))
                                                      for i in self.beigaben.selectedItems()])
        bk.addWidget(self.btn_beigabe_hinzu)
        bk.addWidget(self.btn_beigabe_weg)
        bk.addStretch(1)
        rl.addLayout(bk)
        teiler.addWidget(rechts)
        teiler.setSizes([700, 420])
        haupt.addWidget(teiler, 1)

        # DE: Fortschritt. EN: progress.
        fl = QHBoxLayout()
        self.fortschritt = QProgressBar()
        self.fortschritt.setTextVisible(True)
        self.lbl_status = QLabel()
        self.lbl_status.setMinimumWidth(380)
        fl.addWidget(self.fortschritt, 1)
        fl.addWidget(self.lbl_status)
        haupt.addLayout(fl)

        self.einblendung = Einblendung(self)

        # DE: Menüs. EN: menus.
        mb = self.menuBar()
        self.menu_datei = mb.addMenu("")
        self.akt_oeffnen = QAction(self, triggered=self.sitzung_oeffnen)
        self.akt_oeffnen.setShortcut("Ctrl+O")
        self.akt_speichern = QAction(self, triggered=self.sitzung_speichern)
        self.akt_speichern.setShortcut("Ctrl+S")
        self.akt_zip = QAction(self, triggered=self.zip_erstellen)
        self.akt_zip.setShortcut("Ctrl+E")
        self.akt_abbild = QAction(self, triggered=lambda: self.abbild_oeffnen())
        self.akt_abbild.setShortcut("Ctrl+Shift+O")
        for a in (self.akt_abbild, self.akt_oeffnen, self.akt_speichern, self.akt_zip):
            self.menu_datei.addAction(a)
        self.menu_sprache = mb.addMenu("Sprache / Language")
        grp = QActionGroup(self)
        for code, name in (("de", "Deutsch"), ("en", "English")):
            a = QAction(name, self, checkable=True)
            a.setChecked(sprache.aktuell() == code)
            a.triggered.connect(lambda _=False, c=code: self._sprache(c))
            grp.addAction(a)
            self.menu_sprache.addAction(a)
        self.menu_hilfe = mb.addMenu("")
        self.akt_ueber = QAction(self, triggered=self._ueber)
        self.akt_ueber.setMenuRole(QAction.AboutRole)
        self.menu_hilfe.addAction(self.akt_ueber)
        self.akt_update = QAction(self, triggered=lambda: self.update_pruefen(manuell=True))
        self.akt_update.setMenuRole(QAction.ApplicationSpecificRole)
        self.menu_hilfe.addAction(self.akt_update)
        self.akt_update_start = QAction(self, checkable=True)
        self.akt_update_start.setChecked(self.einst.value("updates_pruefen", "false") == "true")
        self.akt_update_start.toggled.connect(
            lambda v: self.einst.setValue("updates_pruefen", "true" if v else "false"))
        self.menu_hilfe.addAction(self.akt_update_start)
        self.update_gefunden.connect(self._update_ergebnis)
        if self.akt_update_start.isChecked():
            QTimer.singleShot(2000, lambda: self.update_pruefen(manuell=False))
        self._knoepfe_setzen()
        self.resize(1180, 820)

    def _texte(self) -> None:
        self.setWindowTitle(f"{t(info.PROGRAMMNAME, info.PROGRAMMNAME_EN)} {info.VERSION}")
        self.gruppe_lw.setTitle(t("Laufwerke", "Drives"))
        self.lbl_a.setText(t("Laufwerk A:", "Drive A:"))
        self.btn_suchen.setText(t("Neu suchen", "Rescan"))
        self.chk_b.setText(t("Zweites Laufwerk B:", "Second drive B:"))
        self.chk_b.setToolTip(t("Nach dem Lesen in A führt das Programm durchs Umstecken nach B; "
                                "die Lesungen beider Laufwerke werden zusammengeführt.",
                                "After reading in A the program guides you to move the floppy to B; "
                                "reads from both drives are merged."))
        self.gruppe_einst.setTitle(t("Einstellungen", "Settings"))
        self.lbl_hub.setText(t(
            "Hinweis: Zwei USB-Diskettenlaufwerke am selben USB-Hub können sich gegenseitig stören – "
            "während hier gelesen wird, funktioniert das andere Laufwerk evtl. nicht. Möglichst getrennte "
            "USB-Anschlüsse verwenden und das andere Laufwerk währenddessen nicht benutzen.",
            "Note: two USB floppy drives on the same USB hub can disturb each other – while reading here "
            "the other drive may not work. Use separate USB ports if possible and do not use the other "
            "drive meanwhile."))
        self.lbl_vmware.setText(t(
            "VMware Fusion läuft: Sein USB-Verteiler kann Diskettenlaufwerke stören, wenn die Diskette erst "
            "nach dem Anstecken eingelegt wird. Besser: Diskette zuerst einlegen, dann das Laufwerk anstecken "
            "und in der Fusion-Abfrage „Mac“ wählen (oder das Laufwerk in Fusion dauerhaft dem Mac zuweisen).",
            "VMware Fusion is running: its USB arbitrator can disturb floppy drives when the floppy is inserted "
            "after plugging in. Better: insert the floppy first, then plug in the drive and choose “Mac” in "
            "Fusion's prompt (or assign the drive to the Mac permanently in Fusion)."))
        self.lbl_pause.setText(t("Lesepause:", "Read pause:"))
        self.spin_pause.setToolTip(t("Pause nach jeder Lesung – gibt dem USB-Bus Luft (nach Fehlern zusätzlich 1,5 s).",
                                     "Pause after each read – gives the USB bus some air (plus 1.5 s after errors)."))
        self.lbl_zeitlimit.setText(t("Zeitlimit je Lesung:", "Time limit per read:"))
        self.spin_zeitlimit.setToolTip(t("Hängt eine Lesung länger (Treiber-Wiederholungen), gilt sie als Fehler; "
                                         "Abbrechen wirkt immer sofort.",
                                         "If a read hangs longer (driver retries) it counts as an error; "
                                         "cancel always works immediately."))
        self.chk_spurweise.setText(t("Spurweise lesen (schneller)", "Read track-wise (faster)"))
        self.chk_spurweise.setToolTip(t("Aus: auch die schnellen Durchgänge lesen Sektor für Sektor – langsamer, "
                                        "aber schonender bei sehr schlechten Disketten.",
                                        "Off: the fast passes also read sector by sector – slower but gentler "
                                        "on very bad floppies."))
        self.lbl_best.setText(t("Bestätigungen:", "Confirmations:"))
        self.spin_best.setToolTip(t("So viele byte-gleiche Lesungen braucht ein Sektor, um als gut zu gelten.",
                                    "This many byte-identical reads make a sector count as good."))
        self.lbl_vers.setText(t("Max. Versuche je schwachem Sektor:", "Max. retries per weak sector:"))
        self.lbl_np.setText(t("Neu positionieren alle:", "Reposition every:"))
        self.spin_np.setToolTip(t("Nach so vielen Versuchen wird eine Nachbarspur gelesen (0 = nie).",
                                  "After this many retries a neighbouring track is read (0 = never)."))
        self.chk_geloescht.setText(t("Gelöschte Dateien mitretten (Inhalt geschätzt)",
                                     "Also recover deleted files (content guessed)"))
        self.lbl_name.setText(t("ZIP-Name:", "ZIP name:"))
        self.edit_name.setPlaceholderText(t("frei wählbar – Vorschlag: Diskettenname", "free choice – suggestion: floppy name"))
        self.chk_wechsel.setText(t("Danach Laufwerkswechsel anbieten (Umstecken)", "Then offer a drive swap (replug)"))
        self.chk_wechsel.setToolTip(t(
            "Für nur ein angeschlossenes Laufwerk: Nach dem Lesen kann man ein anderes Laufwerk an denselben "
            "Anschluß stecken; das Programm erkennt es und liest weiter. Die Lesungen werden je Laufwerk vermerkt.",
            "For a single connected drive: after reading, plug another drive into the same port; the program "
            "detects it and continues. Reads are recorded per drive."))
        self.btn_herausholen.setText(t("Dateien herausholen …", "Extract files …"))
        self.btn_herausholen.setToolTip(t("Markierte (oder alle) Dateien mit Originaldatum in einen Ordner kopieren; "
                                          "Doppelklick öffnet eine Datei.",
                                          "Copy selected (or all) files with original dates to a folder; "
                                          "double-click opens a file."))
        self.lbl_beigaben.setText(t("Beigaben fürs ZIP (z. B. Foto der Beschriftung) – hierher ziehen:",
                                    "Extras for the ZIP (e.g. photo of the label) – drop here:"))
        self.btn_beigabe_hinzu.setText(t("Hinzufügen …", "Add …"))
        self.btn_beigabe_weg.setText(t("Entfernen", "Remove"))
        self.akt_abbild.setText(t("Abbild öffnen …", "Open image …"))
        self._ordner_anzeigen()
        self.lbl_ziel.setText(t("ZIP nach:", "ZIP to:"))
        self.btn_ziel.setText(t("Ändern …", "Change …"))
        self.btn_start.setText(t("Neue Diskette lesen", "Read new floppy"))
        self.btn_weiter.setText(t("Weiterer Durchgang", "Another pass"))
        self.btn_weiter.setToolTip(t("Weitere Lesungen zur aktuellen Sitzung hinzufügen (z. B. mit anderem Laufwerk)",
                                     "Add more reads to the current session (e.g. with another drive)"))
        self.btn_abbruch.setText(t("Abbrechen", "Cancel"))
        self.btn_zip.setText(t("ZIP erstellen", "Create ZIP"))
        self.liste.setHeaderLabels([t("Datei", "File"), t("Größe", "Size"), t("Datum", "Date"), "Status"])
        self.banner_ueberspringen.setText(t("Überspringen", "Skip"))
        self.menu_datei.setTitle(t("Ablage", "File"))
        self.akt_oeffnen.setText(t("Sitzung öffnen …", "Open session …"))
        self.akt_speichern.setText(t("Sitzung speichern unter …", "Save session as …"))
        self.akt_zip.setText(t("ZIP erstellen", "Create ZIP"))
        self.menu_hilfe.setTitle(t("Hilfe", "Help"))
        self.akt_ueber.setText(t(f"Über {info.PROGRAMMNAME}", f"About {info.PROGRAMMNAME_EN}"))
        self.akt_update.setText(t("Nach Updates suchen …", "Check for updates …"))
        self.akt_update_start.setText(t("Beim Start nach Updates suchen", "Check for updates at startup"))
        self.akt_update_start.setToolTip(t("Fragt nur GitHub nach der neuesten Version – es werden keine Daten gesendet.",
                                           "Only asks GitHub for the latest version – no data is sent."))
        farbe = {z: FARBEN[z].name() for z in Zustand}
        self.legende.setText(
            f"<span style='color:{farbe[Zustand.GUT]}'>■</span> {t('gut', 'good')} &nbsp; "
            f"<span style='color:{farbe[Zustand.UNSICHER]}'>■</span> {t('unsicher', 'unsure')} &nbsp; "
            f"<span style='color:{farbe[Zustand.UNLESBAR]}'>■</span> {t('unlesbar', 'unreadable')} &nbsp; "
            f"<span style='color:{farbe[Zustand.UNGELESEN]}'>■</span> {t('ungelesen', 'unread')} &nbsp; "
            + t("(Spalten = Spuren, Zeilen = Seite 0/1 × Sektor)", "(columns = tracks, rows = side 0/1 × sector)"))
        self._zaehler_setzen()
        self._laufwerke_anzeigen()
        if self.analyse:
            self._liste_fuellen()
        self.karte.update()

    def _sprache(self, code: str) -> None:
        sprache.setzen(code)
        self.einst.setValue("sprache", code)
        self._texte()

    def _ueber(self) -> None:
        # DE: Eigene QMessageBox statt .about() -- dort wäre unter macOS der
        #     ganze Text fett (wie im PDF-Werkzeug gelöst).
        # EN: Own QMessageBox instead of .about() -- on macOS that would
        #     render the whole text bold (solved as in the PDF tool).
        from pathlib import Path
        from PySide6.QtGui import QPixmap
        box = QMessageBox(self)
        name = f"{t(info.PROGRAMMNAME, info.PROGRAMMNAME_EN)} {info.VERSION}"
        box.setWindowTitle(t(f"Über {name}", f"About {name}"))
        symbol = QPixmap(str(Path(__file__).resolve().parent.parent / "bilder" / "symbol.png"))
        if not symbol.isNull():
            box.setIconPixmap(symbol.scaledToWidth(96, Qt.TransformationMode.SmoothTransformation))
        box.setText(name)
        w, a = info.WEBSITE, info.ANBIETER
        box.setInformativeText(t(
            f"Programm von {info.AUTOR}<br>"
            f"Kostenlos bereitgestellt von <a href=\"{w}\">{a}</a><br>"
            f"<a href=\"{w}\">{w}</a><br><br>"
            "Kopiert und rettet Disketten – auch beschädigte – in ein ZIP mit Dateien, "
            "Sektorabbild und Prüfbericht.<br><br>"
            f"{info.copyright_zeile()}<br>"
            "Dieses Programm kommt OHNE JEDE GEWÄHRLEISTUNG. Es ist freie Software, und Sie "
            "dürfen es unter bestimmten Bedingungen weiterverbreiten – siehe die Lizenz "
            "GNU GPL 3.0 (Datei LICENSE) für Details.<br><br>"
            "Fehler bitte mit einer genauen, nachvollziehbaren Beschreibung an "
            f"<a href=\"mailto:{info.KONTAKT}\">{info.KONTAKT}</a> schreiben.",
            f"Program by {info.AUTOR}<br>"
            f"Provided free of charge by <a href=\"{w}\">{a}</a><br>"
            f"<a href=\"{w}\">{w}</a><br><br>"
            "Copies and rescues floppies – damaged ones too – into a ZIP with files, "
            "sector image and inspection report.<br><br>"
            f"{info.copyright_zeile()}<br>"
            "This program comes with ABSOLUTELY NO WARRANTY. It is free software, and you are "
            "welcome to redistribute it under certain conditions – see the GNU GPL 3.0 license "
            "(file LICENSE) for details.<br><br>"
            "Please report bugs with an exact, reproducible description to "
            f"<a href=\"mailto:{info.KONTAKT}\">{info.KONTAKT}</a>."))
        box.setTextFormat(Qt.RichText)
        box.exec()

    # ------------------------------------------------------------------
    # DE: Laufwerke. EN: drives.
    def laufwerke_suchen(self) -> None:
        self.laufwerksliste = list(self.sim_laufwerke) + laufwerke.entdecken()
        self._laufwerke_anzeigen()

    def _laufwerke_anzeigen(self) -> None:
        for combo, schl_name in ((self.combo_a, "laufwerk_a"), (self.combo_b, "laufwerk_b")):
            alt = combo.currentData() or self.einst.value(schl_name, "")
            combo.blockSignals(True)
            combo.clear()
            for lw in self.laufwerksliste:
                text = lw.anzeige()
                if lw.einhaengepunkt:
                    text += t(f" – gemountet: {lw.volumename}", f" – mounted: {lw.volumename}")
                combo.addItem(text, lw.schluessel)
            if not self.laufwerksliste:
                combo.addItem(t("(kein Diskettenlaufwerk gefunden)", "(no floppy drive found)"), None)
            i = combo.findData(alt)
            if i >= 0:
                combo.setCurrentIndex(i)
            elif combo is self.combo_b and combo.count() > 1:
                combo.setCurrentIndex(1)
            combo.blockSignals(False)

    def _laufwerk(self, schluessel) -> laufwerke.Laufwerk | None:
        for lw in self.laufwerksliste:
            if lw.schluessel == schluessel:
                return lw
        return None

    def _hintergrundsuche(self) -> None:
        if self.thread is not None:
            return
        vorher = [(l.schluessel, l.geraet, l.groesse) for l in self.laufwerksliste]
        neu = list(self.sim_laufwerke) + laufwerke.entdecken()
        if [(l.schluessel, l.geraet, l.groesse) for l in neu] != vorher:
            self.laufwerksliste = neu
            self._laufwerke_anzeigen()
        if self.warte_auf_anderes:
            for lw in self.laufwerksliste:
                if lw.hat_medium and lw.schluessel not in self.genutzte_laufwerke \
                        and not lw.schluessel.startswith("abbild:"):
                    self.banner.hide()
                    self.warte_auf_anderes = False
                    self.einblendung.zeigen(t(f"Anderes Laufwerk erkannt: {lw.name} – lese weiter.",
                                              f"Other drive detected: {lw.name} – continuing."))
                    self.genutzte_laufwerke.add(lw.schluessel)
                    i = self.combo_a.findData(lw.schluessel)
                    if i >= 0:
                        self.combo_a.setCurrentIndex(i)
                    self._lauf_starten(lw)
                    return
        if self.warte_auf_b:
            lw = self._laufwerk(self.warte_auf_b)
            if lw and lw.hat_medium:
                self.banner.hide()
                b = self.warte_auf_b
                self.warte_auf_b = None
                self.einblendung.zeigen(t(f"Diskette in {lw.name} erkannt – lese weiter.",
                                          f"Floppy detected in {lw.name} – continuing."))
                self._lauf_starten(lw)
                self.genutzte_laufwerke.add(b)

    def _ziel_waehlen(self) -> None:
        d = QFileDialog.getExistingDirectory(self, t("Zielordner für ZIP", "Target folder for ZIP"),
                                             self.edit_ziel.text())
        if d:
            self.edit_ziel.setText(d)
            self.einst.setValue("zielordner", d)

    # ------------------------------------------------------------------
    # DE: Lesen. EN: reading.
    def _einstellungen(self) -> Einstellungen:
        for k, w in (("bestaetigung", self.spin_best), ("versuche", self.spin_vers),
                     ("neupositionieren", self.spin_np)):
            self.einst.setValue(k, w.value())
        self.einst.setValue("geloeschte", "true" if self.chk_geloescht.isChecked() else "false")
        self.einst.setValue("pause_ms", self.spin_pause.value())
        self.einst.setValue("zeitlimit", self.spin_zeitlimit.value())
        self.einst.setValue("spurweise", "true" if self.chk_spurweise.isChecked() else "false")
        self.einst.setValue("laufwerk_a", self.combo_a.currentData() or "")
        self.einst.setValue("laufwerk_b", self.combo_b.currentData() or "")
        return Einstellungen(bestaetigung=self.spin_best.value(), max_versuche=self.spin_vers.value(),
                             neupositionieren_alle=self.spin_np.value(),
                             pause_ms=self.spin_pause.value(), zeitlimit=float(self.spin_zeitlimit.value()),
                             spurweise=self.chk_spurweise.isChecked())

    def starten(self, neu: bool) -> None:
        if self.thread is not None:
            return
        self.laufwerke_suchen()
        lw = self._laufwerk(self.combo_a.currentData())
        if lw is None or not lw.hat_medium:
            self.einblendung.zeigen(t("Keine Diskette im gewählten Laufwerk.", "No floppy in the selected drive."),
                                    warnung=True)
            return
        if neu or self.sitzung is None:
            if self.sitzung is not None:
                self._autospeichern()
            self.sitzung = Sitzung(lw.groesse, self.spin_best.value())
            self.sitzungspfad = None
            self.analyse = None
            self.edit_name.clear()
            self.liste.clear()
            self.beigaben.clear()
            self.genutzte_laufwerke = set()
            self.karte.setzen(self.sitzung.format, self.sitzung.zustaende())
        elif lw.groesse != self.sitzung.format.groesse:
            self.einblendung.zeigen(t("Diese Diskette hat ein anderes Format als die Sitzung.",
                                      "This floppy has a different format than the session."), warnung=True)
            return
        self.genutzte_laufwerke.add(lw.schluessel)
        self._lauf_starten(lw)

    def _lauf_starten(self, lw: laufwerke.Laufwerk) -> None:
        if not isinstance(lw, laufwerke.SimLaufwerk) and sys.platform == "darwin":
            try:
                os.close(os.open(lw.geraet, os.O_RDONLY))
            except PermissionError:
                self.einblendung.zeigen(t("macOS fragt gleich nach dem Admin-Kennwort – nur für das "
                                          "Lesen der Diskette (nur lesend).",
                                          "macOS will ask for the admin password – only to read the "
                                          "floppy (read-only)."), 7)
            except OSError:
                pass
        if not self.sitzungspfad:
            self._autospeichern()
        self.thread = LeseThread(self.sitzung, lw, self._einstellungen(), self)
        self.thread.sitzungspfad = self.sitzungspfad
        self.thread.fortschritt.connect(self._fortschritt)
        self.thread.sektoren.connect(self._sektoren)
        self.thread.fertig.connect(self._fertig)
        self._startzeit = time.monotonic()
        self.lbl_status.setText(t(f"Lese mit {lw.name} …", f"Reading with {lw.name} …"))
        self.thread.start()
        self._knoepfe_setzen()

    def abbrechen(self) -> None:
        if self.thread is not None:
            self.thread.abbruch.set()
            self.lbl_status.setText(t("Breche ab …", "Cancelling …"))
        if self.warte_auf_b or self.warte_auf_anderes:
            self._b_ueberspringen()

    def _fortschritt(self, f: Fortschritt) -> None:
        if f.phase == "fertig":
            return
        self.karte.aktiv = f.lba
        if f.phase == "schnell":
            self.fortschritt.setMaximum(f.gesamt)
            self.fortschritt.setValue(f.erledigt)
            text = t(f"Schneller Durchgang {f.durchgang}/{f.durchgaenge} – Spur/Seite {f.text}",
                     f"Fast pass {f.durchgang}/{f.durchgaenge} – track/side {f.text}")
        else:
            self.fortschritt.setMaximum(max(1, f.gesamt))
            self.fortschritt.setValue(f.erledigt)
            c, h, s = self.sitzung.format.chs(f.lba)
            e = self.sitzung.ergebnis(f.lba)
            text = t(f"Wiederholung Sektor {f.erledigt + 1}/{f.gesamt} (LBA {f.lba}, {c}/{h}/{s}): "
                     f"Versuch {f.durchgang}/{f.durchgaenge}, {e.varianten} Varianten",
                     f"Retry sector {f.erledigt + 1}/{f.gesamt} (LBA {f.lba}, {c}/{h}/{s}): "
                     f"attempt {f.durchgang}/{f.durchgaenge}, {e.varianten} variants")
        rest = (t(" – Rest höchstens ", " – at most ") if f.phase == "wiederholung" else t(" – Rest ca. ", " – approx. ")) \
            + _dauer(f.restzeit) + (t("", " left"))
        self.lbl_status.setText(text + rest)
        jetzt = time.monotonic()
        if jetzt - self._letzter_fortschritt > 0.5:
            self._letzter_fortschritt = jetzt
            self._zaehler_setzen()

    def _sektoren(self, lbas: list) -> None:
        self.karte.aktualisieren(lbas, self.sitzung.zustand)

    def _fertig(self, ok: bool, fehler: str) -> None:
        self.thread.wait()
        self.thread = None
        self.karte.aktiv = None
        self.karte.setzen(self.sitzung.format, self.sitzung.zustaende())
        self._zaehler_setzen()
        dauer = _dauer(time.monotonic() - self._startzeit)
        if fehler:
            self.lbl_status.setText(t("Fehler: ", "Error: ") + fehler)
            self.einblendung.zeigen(fehler, 8, warnung=True)
            self._knoepfe_setzen()
            return
        self._auswerten()
        self._autospeichern()
        z = self.sitzung.zaehlung()
        if not ok:
            self.lbl_status.setText(t(f"Abgebrochen nach {dauer}.", f"Cancelled after {dauer}."))
            self.einblendung.zeigen(t("Abgebrochen – die Sitzung ist gespeichert und kann fortgesetzt werden.",
                                      "Cancelled – the session is saved and can be continued."))
            self._knoepfe_setzen()
            return
        self.lbl_status.setText(t(f"Fertig nach {dauer}.", f"Done after {dauer}."))
        offen = z[Zustand.UNSICHER] + z[Zustand.UNLESBAR]
        b = self.combo_b.currentData()
        if (offen and self.chk_b.isChecked() and b and b not in self.genutzte_laufwerke
                and self._laufwerk(b) is not None):
            lw_b = self._laufwerk(b)
            self.warte_auf_b = b
            # DE: Steckt die Diskette noch im alten Laufwerk, erst auswerfen lassen.
            # EN: If the floppy is still in the old drive, have it ejected first.
            self.banner_text.setText(t(
                f"{offen} Sektoren sind noch nicht sicher. Bitte die Diskette jetzt aus Laufwerk A "
                f"nehmen und in Laufwerk B ({lw_b.name}) einlegen – es geht dann von selbst weiter.",
                f"{offen} sectors are not reliable yet. Please take the floppy out of drive A now "
                f"and insert it into drive B ({lw_b.name}) – it then continues by itself."))
            if lw_b.hat_medium:
                self.banner_text.setText(self.banner_text.text() + t(
                    "\n(In B steckt schon eine Diskette – bitte erst herausnehmen.)",
                    "\n(There is already a floppy in B – please remove it first.)"))
                self._b_alt = lw_b.geraet
                self.warte_auf_b = None
                QTimer.singleShot(1500, lambda: self._warte_auf_leeres_b(b))
            self.banner.show()
            self._knoepfe_setzen()
            return
        if offen and self.chk_wechsel.isChecked() and not self.chk_b.isChecked():
            self.warte_auf_anderes = True
            self.banner_text.setText(t(
                f"{offen} Sektoren sind noch nicht sicher. Weiterlesen mit einem anderen Laufwerk: "
                f"Diskette herausnehmen, Laufwerk abziehen, anderes Laufwerk (gern am selben Anschluß) "
                f"anstecken und die Diskette einlegen – es geht dann von selbst weiter. "
                f"„Überspringen“ erstellt gleich das ZIP.",
                f"{offen} sectors are not reliable yet. Continue with another drive: take out the floppy, "
                f"unplug the drive, plug in another drive (same port is fine) and insert the floppy – "
                f"it then continues by itself. “Skip” creates the ZIP right away."))
            self.banner.show()
            self._knoepfe_setzen()
            return
        self._abschluss()

    def _warte_auf_leeres_b(self, b: str) -> None:
        if not self.banner.isVisible():
            return
        lw = self._laufwerk(b)
        if lw is None or not lw.hat_medium:
            self.warte_auf_b = b
        else:
            QTimer.singleShot(1500, lambda: self._warte_auf_leeres_b(b))

    def _b_ueberspringen(self) -> None:
        self.warte_auf_b = None
        self.warte_auf_anderes = False
        self.banner.hide()
        self._abschluss()

    def _abschluss(self) -> None:
        z = self.sitzung.zaehlung()
        if z[Zustand.UNSICHER] or z[Zustand.UNLESBAR]:
            self.einblendung.zeigen(t(
                f"Fertig: {z[Zustand.UNSICHER]} unsicher, {z[Zustand.UNLESBAR]} unlesbar. "
                f"ZIP wird erstellt; weitere Durchgänge sind jederzeit möglich.",
                f"Done: {z[Zustand.UNSICHER]} unsure, {z[Zustand.UNLESBAR]} unreadable. "
                f"Creating ZIP; more passes are possible any time."), 6)
        self.zip_erstellen(automatisch=True)
        self._knoepfe_setzen()

    # ------------------------------------------------------------------
    # DE: Auswertung. EN: evaluation.
    def _auswerten(self) -> None:
        self.analyse = bericht.analysieren(self.sitzung, self.chk_geloescht.isChecked())
        if not self.edit_name.text().strip():
            self.edit_name.setText(bericht.name_vorschlag(self.sitzung, self.analyse))
        self._ordner_anzeigen()
        self._liste_fuellen()
        self._knoepfe_setzen()

    def _ordner_anzeigen(self) -> None:
        if self.sitzung and self.analyse and self.analyse.fs:
            o = bericht.ordnername(self.sitzung, self.analyse)
            self.lbl_ordner.setText(t(f"Im ZIP liegen die Dateien der Diskette im Ordner „{o}/“ "
                                      f"(Name wie vom System erkannt); Abbild, Bericht und Beigaben daneben.",
                                      f"In the ZIP the floppy's files are in the folder “{o}/” (name as "
                                      f"recognised by the system); image, report and extras next to it."))
        else:
            self.lbl_ordner.setText("")

    def _liste_fuellen(self) -> None:
        self.liste.clear()
        a = self.analyse
        if not a or not a.fs:
            if a:
                QTreeWidgetItem(self.liste, [t("(kein FAT-Dateisystem erkannt)", "(no FAT file system detected)")])
            return
        for e in a.fs.eintraege:
            if e.ordner:
                continue
            if e.pfad in a.betroffen:
                st, farbe = t("betroffen", "affected"), QColor("#b38600")
                if any(z == Zustand.UNLESBAR for _, _, z in a.betroffen[e.pfad].bloecke):
                    farbe = QColor("#c62828")
            elif e.geloescht:
                st, farbe = t("gelöscht", "deleted"), QColor("#777777")
            elif e.probleme:
                st, farbe = t("Fehler", "error"), QColor("#c62828")
            else:
                st, farbe = "ok", QColor("#2e7d32")
            it = QTreeWidgetItem(self.liste, [e.pfad, f"{e.groesse:,}".replace(",", "."),
                                              e.datum.strftime("%Y-%m-%d %H:%M"), st])
            it.setForeground(3, farbe)
            it.setData(1, Qt.UserRole, e.groesse)
            if e.pfad in a.betroffen:
                it.setToolTip(3, ", ".join(f"Block {b} (LBA {l})" for b, l, _ in a.betroffen[e.pfad].bloecke[:40]))
        for i in range(4):
            self.liste.resizeColumnToContents(i)

    def _sektor_info(self, lba: int) -> str:
        if not self.sitzung:
            return ""
        f = self.sitzung.format
        c, h, s = f.chs(lba)
        e = self.sitzung.ergebnis(lba)
        zt = {Zustand.GUT: t("gut", "good"), Zustand.UNSICHER: t("unsicher", "unsure"),
              Zustand.UNLESBAR: t("unlesbar", "unreadable"), Zustand.UNGELESEN: t("ungelesen", "unread")}[e.zustand]
        text = t(f"Spur {c}, Seite {h}, Sektor {s} (LBA {lba}) – {zt}\n"
                 f"{e.lesungen} Lesungen, {e.varianten} Varianten, häufigste {e.beste_anzahl}×, {e.fehler} Fehler",
                 f"Track {c}, side {h}, sector {s} (LBA {lba}) – {zt}\n"
                 f"{e.lesungen} reads, {e.varianten} variants, top {e.beste_anzahl}×, {e.fehler} errors")
        if e.konfidenz:
            text += t(f"\n{sum(1 for k in e.konfidenz if k < 255)} unsichere Bytes",
                      f"\n{sum(1 for k in e.konfidenz if k < 255)} unsure bytes")
        if self.analyse and self.analyse.fs:
            text += "\n" + bericht._region(self.analyse, lba)
        return text

    def _zaehler_setzen(self) -> None:
        if not self.sitzung:
            self.zaehler.setText("")
            return
        z = self.sitzung.zaehlung()
        self.zaehler.setText(t(
            f"{self.sitzung.format.name}: {z[Zustand.GUT]} gut · {z[Zustand.UNSICHER]} unsicher · "
            f"{z[Zustand.UNLESBAR]} unlesbar · {z[Zustand.UNGELESEN]} ungelesen",
            f"{self.sitzung.format.name_en}: {z[Zustand.GUT]} good · {z[Zustand.UNSICHER]} unsure · "
            f"{z[Zustand.UNLESBAR]} unreadable · {z[Zustand.UNGELESEN]} unread"))

    def _knoepfe_setzen(self) -> None:
        laeuft = self.thread is not None
        self.btn_start.setEnabled(not laeuft)
        self.btn_weiter.setEnabled(not laeuft and self.sitzung is not None)
        self.btn_abbruch.setEnabled(laeuft or bool(self.warte_auf_b) or self.warte_auf_anderes
                                    or self.banner.isVisible())
        self.btn_zip.setEnabled(not laeuft and self.sitzung is not None)
        self.akt_zip.setEnabled(not laeuft and self.sitzung is not None)
        self.akt_speichern.setEnabled(not laeuft and self.sitzung is not None)
        self.akt_oeffnen.setEnabled(not laeuft)
        self.btn_herausholen.setEnabled(not laeuft and bool(self.analyse and self.analyse.fs))
        self.akt_abbild.setEnabled(not laeuft)
        for w in (self.spin_best, self.spin_vers, self.spin_np, self.combo_a, self.combo_b, self.chk_b,
                  self.chk_wechsel,
                  self.spin_pause, self.spin_zeitlimit, self.chk_spurweise):
            w.setEnabled(not laeuft)

    # ------------------------------------------------------------------
    # DE: Sitzungen + ZIP. EN: sessions + ZIP.
    def _sitzungsordner(self) -> str:
        d = os.path.join(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation), "Sitzungen")
        os.makedirs(d, exist_ok=True)
        return d

    def _autospeichern(self) -> None:
        if not self.sitzung:
            return
        if not self.sitzungspfad:
            name = bericht.dateiname_sauber(self.edit_name.text().strip() or "Diskette")
            self.sitzungspfad = os.path.join(self._sitzungsordner(),
                                             time.strftime("%Y-%m-%d_%H-%M-%S_") + name + ".drsitzung")
        try:
            self.sitzung.speichern(self.sitzungspfad)
        except OSError as e:
            self.einblendung.zeigen(t("Sitzung nicht gespeichert: ", "Session not saved: ") + str(e), warnung=True)

    def sitzung_speichern(self) -> None:
        if not self.sitzung:
            return
        vorschlag = os.path.join(self.edit_ziel.text(),
                                 bericht.dateiname_sauber(self.edit_name.text() or "Diskette") + ".drsitzung")
        p, _ = QFileDialog.getSaveFileName(self, t("Sitzung speichern", "Save session"), vorschlag,
                                           "Diskettenretter (*.drsitzung)")
        if p:
            self.sitzung.name = self.edit_name.text().strip()
            self.sitzung.speichern(p)
            self.sitzungspfad = p
            self.einblendung.zeigen(t("Sitzung gespeichert.", "Session saved."))

    def sitzung_oeffnen(self, pfad: str | None = None) -> None:
        if not pfad:
            pfad, _ = QFileDialog.getOpenFileName(self, t("Sitzung öffnen", "Open session"),
                                                  self._sitzungsordner(), "Diskettenretter (*.drsitzung)")
        if not pfad:
            return
        try:
            s = Sitzung.laden(pfad)
        except Exception as e:  # noqa: BLE001
            self.einblendung.zeigen(t("Sitzung nicht lesbar: ", "Session unreadable: ") + str(e), warnung=True)
            return
        if self.sitzung is not None:
            self._autospeichern()
        self.sitzung = s
        self.sitzungspfad = pfad
        self.spin_best.setValue(s.bestaetigung)
        self.genutzte_laufwerke = set(s.laufwerke)
        self.edit_name.setText(s.name)
        self.karte.setzen(s.format, s.zustaende())
        self._auswerten()
        self._zaehler_setzen()
        self._knoepfe_setzen()
        self.einblendung.zeigen(t("Sitzung geladen – mit „Weiterer Durchgang“ weiterlesen.",
                                  "Session loaded – continue with “Another pass”."))

    def zip_erstellen(self, automatisch: bool = False) -> None:
        if not self.sitzung or self.thread is not None:
            return
        name = self.edit_name.text().strip() or None
        self.sitzung.name = name or ""
        try:
            beigaben = [self.beigaben.item(i).data(Qt.UserRole) for i in range(self.beigaben.count())]
            erg = bericht.exportieren(self.sitzung, self.edit_ziel.text(), name,
                                      self.chk_geloescht.isChecked(), beigaben)
        except Exception as e:  # noqa: BLE001
            self.einblendung.zeigen(t("ZIP fehlgeschlagen: ", "ZIP failed: ") + str(e), 8, warnung=True)
            return
        self._autospeichern()
        z = erg["zaehlung"]
        self.einblendung.zeigen(t(
            f"ZIP erstellt: {os.path.basename(erg['zip'])} – {erg['dateien']} Dateien, "
            f"{z[Zustand.UNSICHER]} unsichere / {z[Zustand.UNLESBAR]} unlesbare Sektoren.",
            f"ZIP created: {os.path.basename(erg['zip'])} – {erg['dateien']} files, "
            f"{z[Zustand.UNSICHER]} unsure / {z[Zustand.UNLESBAR]} unreadable sectors."), 7)
        self.statusBar().showMessage(erg["zip"])
        self.letztes_zip = erg["zip"]

    # ------------------------------------------------------------------
    # DE: Abbilder, Dateien, Beigaben. EN: images, files, extras.
    def abbild_oeffnen(self, pfad: str | None = None) -> None:
        """
        DE: Vorhandenes Rohabbild (.img/.ima/.dsk/.vfd/.flp), eine Sitzung
            (.drsitzung) oder ein Diskettenretter-ZIP öffnen. Liegt neben dem
            Abbild eine gleichnamige .drsitzung, wird diese genommen (dann
            mit echter Sektorkarte).
        EN: Open an existing raw image, a session or a Floppy Rescue ZIP. If a
            .drsitzung of the same name lies next to the image, it is used
            (then with a real sector map).
        """
        if self.thread is not None:
            return
        if not pfad:
            pfad, _ = QFileDialog.getOpenFileName(
                self, t("Abbild öffnen", "Open image"), self.edit_ziel.text(),
                t("Disketten-Abbilder", "Floppy images")
                + " (*.img *.ima *.dsk *.vfd *.flp *.bin *.drsitzung *.zip);;"
                + t("Alle Dateien", "All files") + " (*)")
        if not pfad:
            return
        try:
            s = self._abbild_laden(pfad)
        except Exception as e:  # noqa: BLE001
            self.einblendung.zeigen(t("Abbild nicht lesbar: ", "Image unreadable: ") + str(e), 8, warnung=True)
            return
        if self.sitzung is not None:
            self._autospeichern()
        self.sitzung = s
        self.sitzungspfad = None
        self.genutzte_laufwerke = set(s.laufwerke)
        self.edit_name.setText(s.name or os.path.splitext(os.path.basename(pfad))[0])
        self.karte.setzen(s.format, s.zustaende())
        self.analyse = None
        self._auswerten()
        self._zaehler_setzen()
        self._knoepfe_setzen()
        self.einblendung.zeigen(t(f"Geöffnet: {os.path.basename(pfad)}", f"Opened: {os.path.basename(pfad)}"))

    def _abbild_laden(self, pfad: str) -> Sitzung:
        import zipfile
        endung = os.path.splitext(pfad)[1].lower()
        if endung == ".drsitzung":
            return Sitzung.laden(pfad)
        if endung == ".zip":
            import tempfile
            with zipfile.ZipFile(pfad) as zf:
                namen = zf.namelist()
                sitz = [n for n in namen if n.endswith(".drsitzung") and "/" not in n]
                if sitz:
                    with tempfile.TemporaryDirectory() as td:
                        p = zf.extract(sitz[0], td)
                        return Sitzung.laden(p)
                img = [n for n in namen if os.path.splitext(n)[1].lower() in (".img", ".ima", ".dsk", ".vfd", ".flp")]
                if not img:
                    raise ValueError(t("kein Abbild im ZIP", "no image in the ZIP"))
                return Sitzung.aus_abbild(zf.read(img[0]), os.path.basename(img[0]), self.spin_best.value())
        neben = os.path.splitext(pfad)[0] + ".drsitzung"
        if os.path.exists(neben):
            return Sitzung.laden(neben)
        with open(pfad, "rb") as f:
            daten = f.read(4 * 1024 * 1024)
        from ..core.geometrie import format_fuer_groesse
        if format_fuer_groesse(len(daten)) is None:
            raise ValueError(t(f"Größe {len(daten)} Byte ist kein bekanntes Diskettenformat (nur Rohabbilder).",
                               f"size {len(daten)} bytes is not a known floppy format (raw images only)."))
        return Sitzung.aus_abbild(daten, os.path.basename(pfad), self.spin_best.value())

    def _eintraege_auswahl(self, nur_markierte: bool = True) -> list:
        if not self.analyse or not self.analyse.fs:
            return []
        markiert = {it.text(0) for it in self.liste.selectedItems()} if nur_markierte else set()
        return [e for e in self.analyse.fs.eintraege
                if not e.ordner and (not e.geloescht or self.chk_geloescht.isChecked())
                and (not markiert or e.pfad in markiert)]

    def _datei_bytes(self, e) -> bytes:
        from ..core import fat as fatmod
        abbild = self.sitzung.abbild()
        return fatmod.datei_inhalt(e, lambda l: abbild[l * 512:(l + 1) * 512])

    def _datei_oeffnen(self, item, _spalte=0) -> None:
        import tempfile
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        e = next((x for x in self._eintraege_auswahl(False) if x.pfad == item.text(0)), None)
        if e is None:
            return
        d = tempfile.mkdtemp(prefix="Diskettenretter-")
        p = os.path.join(d, os.path.basename(e.pfad))
        with open(p, "wb") as f:
            f.write(self._datei_bytes(e))
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def dateien_herausholen(self) -> None:
        eintraege = self._eintraege_auswahl(True)
        if not eintraege:
            return
        ziel = QFileDialog.getExistingDirectory(self, t("Dateien herausholen nach", "Extract files to"),
                                                self.edit_ziel.text())
        if not ziel:
            return
        abbild = self.sitzung.abbild()
        from ..core import fat as fatmod
        basis = os.path.join(ziel, bericht.ordnername(self.sitzung, self.analyse))
        n = 0
        for e in eintraege:
            p = os.path.join(basis, *(("_geloescht",) if e.geloescht else ()), *e.pfad.split("/"))
            if os.path.exists(p):
                continue    # DE: nie überschreiben / EN: never overwrite
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(fatmod.datei_inhalt(e, lambda l: abbild[l * 512:(l + 1) * 512]))
            ts = e.datum.timestamp()
            os.utime(p, (ts, ts))
            n += 1
        self.einblendung.zeigen(t(f"{n} Dateien herausgeholt nach {basis}", f"{n} files extracted to {basis}"))

    def _beigabe_hinzu(self) -> None:
        pfade, _ = QFileDialog.getOpenFileNames(self, t("Beigaben wählen", "Choose extras"),
                                                os.path.expanduser("~"))
        for p in pfade:
            self.beigaben.hinzu(p)

    def update_pruefen(self, manuell: bool) -> None:
        """DE: Updateprüfung im Hintergrund (eine Anfrage an GitHub).
        EN: Update check in the background (one request to GitHub)."""
        from ..core.update import neueste_version_pruefen
        if manuell:
            self.einblendung.zeigen(t("Suche nach Updates …", "Checking for updates …"), 3)
        threading.Thread(target=lambda: self.update_gefunden.emit(neueste_version_pruefen(), manuell),
                         daemon=True).start()

    def _update_ergebnis(self, info_update, manuell: bool) -> None:
        if info_update is None:
            if manuell:
                self.einblendung.zeigen(t(f"Kein Update gefunden – {info.VERSION} ist aktuell "
                                          f"(oder GitHub nicht erreichbar).",
                                          f"No update found – {info.VERSION} is current "
                                          f"(or GitHub unreachable)."))
            return
        from ..core.update import WEBSEITE_URL
        box = QMessageBox(self)
        box.setWindowTitle(t("Update verfügbar", "Update available"))
        box.setText(t(f"Version {info_update.version} ist verfügbar (installiert: {info.VERSION}).",
                      f"Version {info_update.version} is available (installed: {info.VERSION})."))
        box.setInformativeText(t(
            f"<a href=\"{WEBSEITE_URL}\">Telefonanleitungen.de – Diskettenretter</a><br>"
            f"<a href=\"{info_update.url}\">GitHub-Release</a>",
            f"<a href=\"{WEBSEITE_URL}\">Telefonanleitungen.de – Floppy Rescue</a><br>"
            f"<a href=\"{info_update.url}\">GitHub release</a>"))
        box.setTextFormat(Qt.RichText)
        box.exec()

    def closeEvent(self, ev) -> None:
        if self.thread is not None:
            self.thread.abbruch.set()
            self.thread.wait(15000)
        if self.sitzung is not None:
            self._autospeichern()
        super().closeEvent(ev)
