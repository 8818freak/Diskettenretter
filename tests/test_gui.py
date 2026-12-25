"""
DE: Oberflächentest mit simuliertem Laufwerk (ohne Bildschirm: offscreen).
EN: GUI test with a simulated drive (headless: offscreen).
"""
import os
import sys
import tempfile
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QCoreApplication, QSettings
from PySide6.QtWidgets import QApplication

from diskettenretter.core.laufwerke import SimLaufwerk, SimZugriff
from diskettenretter.core.sitzung import Zustand
from tests.test_kern import DATEIEN, fat12_abbild


def test_gui_ablauf():
    app = QApplication.instance() or QApplication([])
    QCoreApplication.setOrganizationName("Diskettenretter-Test")
    QCoreApplication.setApplicationName("Diskettenretter-Test")
    QSettings().clear()
    from diskettenretter.gui.hauptfenster import Hauptfenster
    img = fat12_abbild(DATEIEN)
    a = SimLaufwerk(SimZugriff(img, schwach={312}, hart={40}), "sim:A", "Sim A")
    b = SimLaufwerk(SimZugriff(img, hart={40}), "sim:B", "Sim B")
    with tempfile.TemporaryDirectory() as td:
        f = Hauptfenster([a, b])
        f.edit_ziel.setText(td)
        f.spin_vers.setValue(10)
        f.chk_b.setChecked(True)
        f.combo_b.setCurrentIndex(1)
        f.show()
        f.starten(neu=True)
        # DE: warten bis fertig (Banner für Laufwerk B erscheint, B hat "Medium" -> Wartelogik)
        import time
        t0 = time.time()
        while time.time() - t0 < 60:
            app.processEvents()
            if f.thread is None and (f.banner.isVisible() or getattr(f, "letztes_zip", None)):
                break
            time.sleep(0.01)
        assert f.banner.isVisible(), "Banner B fehlt"
        # DE: B hat schon ein Medium (Simulation) -> Umstecken überspringen und direkt B lesen.
        f.banner.hide()
        f.warte_auf_b = None
        f.combo_a.setCurrentIndex(1)
        f.starten(neu=False)
        t0 = time.time()
        while time.time() - t0 < 60:
            app.processEvents()
            if f.thread is None and getattr(f, "letztes_zip", None):
                break
            if f.thread is None and f.banner.isVisible():
                f._b_ueberspringen()
            time.sleep(0.01)
        s = f.sitzung
        assert s.zustand(312) == Zustand.GUT, s.zustand(312)
        assert s.zustand(40) == Zustand.UNLESBAR
        assert set(s.laufwerke) == {"sim:A", "sim:B"}
        zips = [x for x in os.listdir(td) if x.endswith(".zip")]
        assert zips, os.listdir(td)
        with zipfile.ZipFile(os.path.join(td, zips[-1])) as zf:
            assert "Pruefbericht.txt" in zf.namelist()
        # DE: Umstecken mit nur einem Anschluß: A verschwindet, C erscheint.
        # EN: swap with a single port: A disappears, C appears.
        f.sim_laufwerke = [SimLaufwerk(SimZugriff(img, hart={40}, schwach={777}), "sim:A", "Sim A")]
        f.laufwerke_suchen()
        f.combo_a.setCurrentIndex(0)
        f.chk_b.setChecked(False)
        f.chk_wechsel.setChecked(True)
        f.starten(neu=True)
        t0 = time.time()
        while time.time() - t0 < 60 and not (f.thread is None and f.warte_auf_anderes):
            app.processEvents()
            time.sleep(0.01)
        assert f.warte_auf_anderes and f.banner.isVisible()
        f.sim_laufwerke = [SimLaufwerk(SimZugriff(img, hart={40}), "sim:C", "Sim C")]
        f._hintergrundsuche()
        t0 = time.time()
        while time.time() - t0 < 60:
            app.processEvents()
            if f.thread is None and not f.warte_auf_anderes and f.banner.isHidden():
                break
            if f.thread is None and f.banner.isVisible():
                f._b_ueberspringen()
            time.sleep(0.01)
        assert f.sitzung.zustand(777) == Zustand.GUT and set(f.sitzung.laufwerke) == {"sim:A", "sim:C"}
        # DE: Abbild öffnen. EN: open image.
        p = os.path.join(td, "x.img")
        with open(p, "wb") as fh:
            fh.write(img)
        f.abbild_oeffnen(p)
        assert f.analyse and f.analyse.fs and f.sitzung.zaehlung()[Zustand.GUT] == 2880
        f._sprache("en")
        assert f.btn_zip.text() == "Create ZIP"
        f._sprache("de")
        f.close()


if __name__ == "__main__":
    test_gui_ablauf()
    print("ok test_gui_ablauf")
