"""
DE: Eigene Bedienelemente: Sektorkarte und kurze Einblendungen (statt
    Bestätigungsdialogen).
EN: Custom widgets: sector map and short toasts (instead of confirmation
    dialogs).
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel, QToolTip, QWidget

from ..core.geometrie import Format
from ..core.sitzung import Zustand
from ..core.sprache import t

FARBEN = {
    Zustand.GUT: QColor("#3cb043"),
    Zustand.UNSICHER: QColor("#f2c200"),
    Zustand.UNLESBAR: QColor("#d83a3a"),
    Zustand.UNGELESEN: QColor("#c8c8c8"),
}


class Sektorkarte(QWidget):
    """
    DE: Raster aller Sektoren: Spalten = Spuren, Zeilen = Seite × Sektor.
        Grün gut, gelb unsicher, rot unlesbar, grau ungelesen; der gerade
        gelesene Sektor ist blau umrandet.
    EN: Grid of all sectors: columns = tracks, rows = side × sector. Green
        good, yellow unsure, red unreadable, grey unread; the sector being
        read is outlined in blue.
    """

    sektor_gewaehlt = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.format: Format | None = None
        self.zustaende: list[Zustand] = []
        self.aktiv: int | None = None
        self.info = None  # DE: Rückruf lba -> Tooltip-Text / EN: callback lba -> tooltip
        self.setMouseTracking(True)
        self.setMinimumSize(420, 220)

    def sizeHint(self) -> QSize:
        return QSize(820, 400)

    def setzen(self, fmt: Format | None, zustaende: list[Zustand] | None = None) -> None:
        self.format = fmt
        self.zustaende = list(zustaende) if zustaende else (
            [Zustand.UNGELESEN] * fmt.anzahl_sektoren if fmt else [])
        self.update()

    def aktualisieren(self, lbas, zustaende_fn) -> None:
        for l in lbas:
            if 0 <= l < len(self.zustaende):
                self.zustaende[l] = zustaende_fn(l)
        self.update()

    # DE: Geometrie des Rasters. EN: grid geometry.
    def _raster(self):
        f = self.format
        zeilen = f.seiten * f.sektoren
        rand_l, rand_o = 34, 16
        luecke = 6 if f.seiten > 1 else 0
        b = max(2.0, (self.width() - rand_l - 4) / f.spuren)
        h = max(2.0, (self.height() - rand_o - 4 - luecke) / zeilen)
        return rand_l, rand_o, b, h, luecke

    def _zelle(self, lba: int) -> QRect:
        f = self.format
        c, kopf, s = f.chs(lba)
        rl, ro, b, h, lu = self._raster()
        zeile = kopf * f.sektoren + (s - 1)
        y = ro + zeile * h + (lu if kopf else 0)
        return QRect(int(rl + c * b), int(y), max(1, int(b) - 1), max(1, int(h) - 1))

    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), self.palette().base())
        if not self.format:
            p.drawText(self.rect(), Qt.AlignCenter, t("Noch keine Diskette gelesen", "No floppy read yet"))
            return
        f = self.format
        rl, ro, b, h, lu = self._raster()
        for lba, z in enumerate(self.zustaende):
            p.fillRect(self._zelle(lba), FARBEN[z])
        p.setPen(self.palette().text().color())
        fnt = p.font()
        fnt.setPointSizeF(max(7.0, fnt.pointSizeF() - 3))
        p.setFont(fnt)
        for c in range(0, f.spuren, 10):
            p.drawText(QPoint(int(rl + c * b), ro - 4), str(c))
        for kopf in range(f.seiten):
            y = ro + kopf * f.sektoren * h + (lu if kopf else 0)
            p.drawText(QRect(0, int(y), rl - 4, int(f.sektoren * h)), Qt.AlignRight | Qt.AlignVCenter,
                       t(f"S{kopf}", f"S{kopf}"))
        if self.aktiv is not None and 0 <= self.aktiv < f.anzahl_sektoren:
            p.setPen(QPen(QColor("#1565c0"), 2))
            p.drawRect(self._zelle(self.aktiv).adjusted(-1, -1, 1, 1))

    def _lba_bei(self, pos) -> int | None:
        if not self.format:
            return None
        f = self.format
        rl, ro, b, h, lu = self._raster()
        c = int((pos.x() - rl) // b)
        y = pos.y() - ro
        kopf = 0
        if y >= f.sektoren * h + lu and f.seiten > 1:
            kopf, y = 1, y - lu - f.sektoren * h
        s = int(y // h)
        if 0 <= c < f.spuren and 0 <= s < f.sektoren and y >= 0:
            return f.lba(c, kopf, s + 1)
        return None

    def mouseMoveEvent(self, ev) -> None:
        lba = self._lba_bei(ev.position().toPoint())
        if lba is not None and self.info:
            QToolTip.showText(ev.globalPosition().toPoint(), self.info(lba), self)
        else:
            QToolTip.hideText()

    def mousePressEvent(self, ev) -> None:
        lba = self._lba_bei(ev.position().toPoint())
        if lba is not None:
            self.sektor_gewaehlt.emit(lba)


class Einblendung(QLabel):
    """DE: Kurze, selbst verschwindende Meldung über dem Fenster.
    EN: Short, self-dismissing message over the window."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("QLabel { background: rgba(40,40,40,225); color: white; "
                           "border-radius: 9px; padding: 10px 16px; font-size: 13px; }")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()
        self._timer = QTimer(self, singleShot=True, timeout=self.hide)

    def zeigen(self, text: str, sekunden: float = 4.0, warnung: bool = False) -> None:
        farbe = "rgba(170,40,40,235)" if warnung else "rgba(40,40,40,225)"
        self.setStyleSheet(f"QLabel {{ background: {farbe}; color: white; border-radius: 9px; "
                           f"padding: 10px 16px; font-size: 13px; }}")
        self.setText(text)
        p = self.parentWidget()
        breite = min(560, p.width() - 40)
        self.setFixedWidth(breite)
        self.adjustSize()
        self.move((p.width() - breite) // 2, p.height() - self.height() - 48)
        self.show()
        self.raise_()
        self._timer.start(int(sekunden * 1000))
