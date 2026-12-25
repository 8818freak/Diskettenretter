"""
DE: Zeichnet das Programmsymbol (3,5"-Diskette mit rotem Rettungskreuz) in
    der Gestaltungslinie von Telefonanleitungen.de (Farben und Punktreihe wie
    im Schriftzug, abgerundetes Quadrat wie Favicon und PDF-Werkzeug) und
    schreibt nach diskettenretter/bilder/:
      - symbol.png  (256 px, Fenstersymbol zur Laufzeit)
      - symbol.icns (macOS, alle Groessen 16..1024, via iconutil)
      - symbol.ico  (Windows, 16/24/32/48/64/128/256 px als PNG-Eintraege)
    Vier Entwuerfe, umschaltbar ueber ENTWURF ("A" bis "D"; Vorgabe D):
      A = Diskette auf heller abgerundeter Flaeche mit blaugrauem Rand,
          darunter die Punktreihe (2 hohl + 3 rot).
      B = die Diskette selbst ist die Flaeche (randlos), Punktreihe auf dem
          Etikett ueber dem roten Kreuz.
      C = wie PDF-Werkzeug (Kombination C+B): abgerundeter Rahmen wie das
          Favicon, Punktreihe oben links, Hoerer, Diskette rechts unten.
      D = wie C, aber Hoerer gross wie im Favicon, Punktreihe oben rechts.
    Farben stammen aus Gemeinsame-Grafik/gestaltung.py (dort mit Pillow; hier
    nur die Werte, damit kein Pillow noetig ist).
    Aufruf: .venv/bin/python werkzeuge/symbol_erzeugen.py [A|B|C|D]
EN: Draws the program icon (3.5" floppy with a red rescue cross) in the
    Telefonanleitungen.de design line (colours and dot row as in the
    lettering, rounded square as in the favicon and the PDF tool) and writes
    to diskettenretter/bilder/:
      - symbol.png  (256 px, runtime window icon)
      - symbol.icns (macOS, all sizes 16..1024, via iconutil)
      - symbol.ico  (Windows, 16/24/32/48/64/128/256 px as PNG entries)
    Four drafts, switchable via ENTWURF ("A" to "D"; default D):
      A = floppy on a light rounded tile with a blue-grey border, dot row
          (2 hollow + 3 red) below.
      B = the floppy itself is the tile (borderless), dot row on the label
          above the red cross.
      C = like the PDF tool (combination C+B): rounded frame as in the
          favicon, dot row top left, handset, floppy bottom right.
      D = like C, but large handset as in the favicon, dot row top right.
    Colours come from Gemeinsame-Grafik/gestaltung.py (Pillow-based there;
    only the values here, so no Pillow is needed).
    Run: .venv/bin/python werkzeuge/symbol_erzeugen.py [A|B|C|D]
"""
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF

ZIEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "diskettenretter", "bilder")

# DE: Gewaehlter Entwurf. EN: Chosen draft.
ENTWURF = "D"

# DE: Farben (wie Gemeinsame-Grafik/gestaltung.py). EN: Colours (as in gestaltung.py).
BLAUGRAU = QColor("#4A6A80")        # DE: Diskettenkoerper, Rand / EN: floppy body, border
BLAUGRAU_DUNKEL = QColor("#344D5E")  # DE: Schieberfenster / EN: shutter window
ROT = QColor("#C0452C")             # DE: Kreuz, Punkte / EN: cross, dots
PAPIER = QColor("#FBFAF6")          # DE: Flaeche, Etikett / EN: tile, label
FALZ = QColor("#DDE3E8")            # DE: Metallschieber / EN: metal shutter


def _diskette(p: QPainter, s: float, x: float, y: float, b: float, punkte_auf_etikett: bool) -> None:
    """DE: Diskette im 64er-Raster zeichnen: linke obere Ecke (x, y), Breite b.
    Rechts oben die typische abgeschraegte Ecke der 3,5"-Diskette.
    EN: Draw the floppy in the 64 grid: top-left corner (x, y), width b.
    Top right the typical bevelled corner of the 3.5" floppy."""
    k = b / 36.0                     # DE: Massstab innerhalb der Diskette / EN: scale inside the floppy
    r = 2.6 * k
    schraege = 5.0 * k
    koerper = QPainterPath()
    koerper.moveTo((x + r) * s, y * s)
    koerper.lineTo((x + b - schraege) * s, y * s)
    koerper.lineTo((x + b) * s, (y + schraege) * s)
    koerper.lineTo((x + b) * s, (y + b - r) * s)
    koerper.quadTo((x + b) * s, (y + b) * s, (x + b - r) * s, (y + b) * s)
    koerper.lineTo((x + r) * s, (y + b) * s)
    koerper.quadTo(x * s, (y + b) * s, x * s, (y + b - r) * s)
    koerper.lineTo(x * s, (y + r) * s)
    koerper.quadTo(x * s, y * s, (x + r) * s, y * s)
    p.fillPath(koerper, BLAUGRAU)

    # DE: Metallschieber mit Fenster. EN: metal shutter with window.
    p.fillRect(QRectF((x + 8 * k) * s, y * s, 21 * k * s, 12.5 * k * s), FALZ)
    p.fillRect(QRectF((x + 21 * k) * s, (y + 2.2 * k) * s, 5 * k * s, 8.2 * k * s), BLAUGRAU_DUNKEL)

    # DE: Etikett. EN: label.
    etikett = QPainterPath()
    etikett.addRoundedRect(QRectF((x + 4.5 * k) * s, (y + 16 * k) * s, 27 * k * s, 20 * k * s),
                           1.4 * k * s, 1.4 * k * s)
    p.fillPath(etikett, PAPIER)

    # DE: Rotes Rettungskreuz (bei B tiefer, Platz fuer die Punktreihe).
    # EN: Red rescue cross (lower in B, room for the dot row).
    mx = x + 18 * k
    my = y + (28.5 if punkte_auf_etikett else 26) * k
    arm, dicke = (11.5 if punkte_auf_etikett else 15) * k, (4.2 if punkte_auf_etikett else 5.2) * k
    p.setPen(Qt.NoPen)
    p.setBrush(ROT)
    p.drawRect(QRectF((mx - dicke / 2) * s, (my - arm / 2) * s, dicke * s, arm * s))
    p.drawRect(QRectF((mx - arm / 2) * s, (my - dicke / 2) * s, arm * s, dicke * s))

    if punkte_auf_etikett:
        _punktreihe(p, s, mx, y + 19.6 * k, 2.6 * k, 4.6 * k)


def _punktreihe(p: QPainter, s: float, mitte_x: float, mitte_y: float, d: float, abstand: float) -> None:
    """DE: Punktreihe des Schriftzugs: 2 hohle Kreise + 3 rote Punkte,
    waagrecht um (mitte_x, mitte_y) zentriert.
    EN: Dot row of the lettering: 2 hollow circles + 3 red dots, centred
    horizontally on (mitte_x, mitte_y)."""
    x0 = mitte_x - 2 * abstand
    linie = max(d * 0.22 * s, 1.0)
    for i in range(5):
        c = QPointF((x0 + i * abstand) * s, mitte_y * s)
        if i < 2:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(BLAUGRAU, linie))
            rr = d / 2 * s - linie / 2
            p.drawEllipse(c, rr, rr)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(ROT)
            p.drawEllipse(c, d / 2 * s, d / 2 * s)


# DE: Hoerer im Raster 0..100 (y nach unten), Werte wie in
#     Gemeinsame-Grafik/gestaltung.py (nach dem Favicon nachgezeichnet).
#     Hier mit Qt nachgebaut, weil gestaltung.py Pillow braucht.
# EN: Handset in a 0..100 grid (y down), values as in
#     Gemeinsame-Grafik/gestaltung.py (traced from the favicon). Rebuilt
#     here with Qt, since gestaltung.py needs Pillow.
HOERER_KURVE = ((42.0, 13.0), (8.0, 14.0), (44.0, 106.0), (82.0, 72.0))
BREITE_MITTE = 11.0
BREITE_ENDE = 21.0
ENDE_ANTEIL = 0.16
LEISTE_DICKE = 4.6
LUECKE = 3.4


def _hoerer_teile(klein: bool, schritte: int = 96):
    """DE: Hoerer-Polygone (Koerper, Leiste oben, Leiste unten) im Raster
    0..100; klein=True (bis 32 px): Koerper x1,45, ohne Leisten.
    EN: Handset polygons (body, top bar, bottom bar) in the 0..100 grid;
    klein=True (up to 32 px): body x1.45, without bars."""
    faktor = 1.45 if klein else 1.0
    p0, p1, p2, p3 = HOERER_KURVE

    def punkt(t):
        u = 1 - t
        return tuple(u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t ** 3 * d
                     for a, b, c, d in zip(p0, p1, p2, p3))

    def richtung(t):
        a, b = punkt(max(0, t - 1e-3)), punkt(min(1, t + 1e-3))
        dx, dy = b[0] - a[0], b[1] - a[1]
        lang = math.hypot(dx, dy) or 1
        return (-dy / lang, dx / lang), (dx / lang, dy / lang)

    def breite(t):
        r = min(t, 1 - t) / ENDE_ANTEIL
        if r >= 1:
            return BREITE_MITTE * faktor
        return (BREITE_MITTE + (BREITE_ENDE - BREITE_MITTE) * (1 - r) ** 2) * faktor

    links, rechts = [], []
    for i in range(schritte + 1):
        t = i / schritte
        (nx, ny), _ = richtung(t)
        x, y = punkt(t)
        h = breite(t) / 2
        links.append((x + nx * h, y + ny * h))
        rechts.append((x - nx * h, y - ny * h))
    koerper = links + rechts[::-1]
    if klein:
        return (koerper,)

    def leiste(t, vor):
        (nx, ny), (tx, ty) = richtung(t)
        x, y = punkt(t)
        x += tx * vor * LUECKE
        y += ty * vor * LUECKE
        h = BREITE_ENDE / 2
        d = LEISTE_DICKE * vor
        a = (x + nx * h, y + ny * h)
        b = (x - nx * h, y - ny * h)
        return [a, b, (b[0] + tx * d, b[1] + ty * d), (a[0] + tx * d, a[1] + ty * d)]

    return koerper, leiste(0.0, -1), leiste(1.0, 1)


def _hoerer(p: QPainter, px: float, kasten, klein: bool) -> None:
    """DE: Hoerer in den Kasten (x0, y0, x1, y1, Raster 1024) zeichnen; px =
    Pixel je Rastereinheit. EN: Draw the handset into the box (x0, y0, x1,
    y1, 1024 grid); px = pixels per grid unit."""
    x0, y0, x1, y1 = kasten
    sx, sy = (x1 - x0) / 100, (y1 - y0) / 100
    p.setPen(Qt.NoPen)
    p.setBrush(BLAUGRAU)
    for teil in _hoerer_teile(klein):
        p.drawPolygon(QPolygonF([QPointF((x0 + x * sx) * px, (y0 + y * sy) * px) for x, y in teil]))


def _rahmen_flaeche(p: QPainter, px: float, n: int) -> None:
    """DE: Abgerundetes Quadrat wie Favicon / PDF-Werkzeug Entwurf B (Raster
    1024: 100..924, Radius 180, Rand 40, mind. 1 px).
    EN: Rounded square like the favicon / PDF tool draft B (1024 grid:
    100..924, radius 180, border 40, at least 1 px)."""
    rand = 100 if n >= 64 else 30
    linie = max(40 * px, 1.0)
    innen = linie / 2
    pfad = QPainterPath()
    pfad.addRoundedRect(QRectF(rand * px + innen, rand * px + innen,
                               (1024 - 2 * rand) * px - linie, (1024 - 2 * rand) * px - linie),
                        180 * px, 180 * px)
    p.fillPath(pfad, PAPIER)
    p.strokePath(pfad, QPen(BLAUGRAU, linie))


def _entwurf_c_d(p: QPainter, n: int, entwurf: str) -> None:
    """DE: Kombination C+B des PDF-Werkzeugs, Diskette statt PDF-Blatt:
      C = Punktreihe oben links, Hoerer darunter, Diskette rechts unten.
      D = Hoerer gross links (wie im Favicon), Punktreihe oben rechts,
          Diskette rechts unten.
    Ab 64 px mit Punktreihe, bis 32 px kraeftiger Hoerer ohne Leisten,
    bei 16 px (nur D) nur Rahmen und Diskette.
    EN: Combination C+B of the PDF tool, floppy instead of the PDF sheet:
      C = dot row top left, handset below, floppy bottom right.
      D = large handset left (as in the favicon), dot row top right,
          floppy bottom right.
    Dot row from 64 px, up to 32 px a stronger handset without bars,
    at 16 px (D only) just frame and floppy."""
    px = n / 1024.0
    s = n / 64.0
    klein = n <= 32
    _rahmen_flaeche(p, px, n)
    if entwurf == "C":
        if n >= 64:
            _punktreihe(p, s, 400 / 16, 225 / 16, 52 / 16, 78 / 16)
            _hoerer(p, px, (170, 270, 600, 700), klein)
        else:
            _hoerer(p, px, (130, 150, 620, 640), klein)
        dx, dy, db = 490, 490, 360
    elif n <= 16:
        # DE: 16 px: nur die Grundform (Rahmen + Diskette), der Hoerer waere
        #     hier nur ein unverstaendlicher Haken (GESTALTUNG.md).
        # EN: 16 px: basic shape only (frame + floppy); the handset would be
        #     just an unreadable hook here (GESTALTUNG.md).
        dx, dy, db = 250, 250, 524
        _diskette(p, s, dx / 16, dy / 16, db / 16, False)
        return
    else:
        _hoerer(p, px, (150, 150, 640, 640) if n >= 64 else (110, 110, 620, 620), klein)
        if n >= 64:
            _punktreihe(p, s, 650 / 16, 225 / 16, 52 / 16, 78 / 16)
        dx, dy, db = 460, 450, 390
    if n < 64:
        dx, dy, db = dx - 50, dy - 50, db + 90
    # DE: Heller Saum um die Diskette, damit sie sich vom Hoerer abhebt.
    # EN: Light seam around the floppy so it stands out from the handset.
    saum = QPainterPath()
    saum.addRoundedRect(QRectF((dx - 22) * px, (dy - 22) * px, (db + 44) * px, (db + 44) * px),
                        50 * px, 50 * px)
    p.fillPath(saum, PAPIER)
    _diskette(p, s, dx / 16, dy / 16, db / 16, False)


def zeichnen(n: int, entwurf: str = None) -> QImage:
    """DE: Symbol in n x n Pixeln zeichnen (Raster 64 Einheiten).
    EN: Draw the icon at n x n pixels (grid of 64 units)."""
    entwurf = (entwurf or ENTWURF).upper()
    img = QImage(n, n, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = n / 64.0
    if entwurf in ("C", "D"):
        _entwurf_c_d(p, n, entwurf)
    elif entwurf == "A":
        # DE: Abgerundetes Quadrat wie das PDF-Werkzeug (macOS-Raster:
        #     824/1024 Flaeche, Rand 100/1024); bei kleinen Groessen weniger
        #     Rand, damit die Diskette erkennbar bleibt.
        # EN: Rounded square like the PDF tool (macOS grid: 824/1024 tile,
        #     100/1024 margin); smaller margin at small sizes so the floppy
        #     stays recognisable.
        rand = 6.25 if n >= 64 else 1.5
        rahmen = max(2.2 * s, 1.0)
        flaeche = QPainterPath()
        innen = rahmen / 2 / s
        seite = 64 - 2 * rand - 2 * innen
        flaeche.addRoundedRect(QRectF((rand + innen) * s, (rand + innen) * s, seite * s, seite * s),
                               seite * 0.2 * s, seite * 0.2 * s)
        p.fillPath(flaeche, PAPIER)
        p.strokePath(flaeche, QPen(BLAUGRAU, rahmen))
        if n >= 64:
            # DE: Diskette etwas nach oben, darunter die Punktreihe.
            # EN: Floppy slightly up, dot row below.
            _diskette(p, s, 16.5, 13.5, 31, False)
            _punktreihe(p, s, 32, 50.5, 3.3, 5.6)
        else:
            # DE: Klein: Punktreihe waere nur Matsch -> Diskette groesser.
            # EN: Small: dot row would be mush -> bigger floppy.
            _diskette(p, s, 12.5, 12.5, 39, False)
    else:
        # DE: macOS-Rand ab 64 px, darunter fast randlos; Punktreihe erst ab
        #     64 px (kleiner nur Matsch).
        # EN: macOS margin from 64 px, almost borderless below; dot row only
        #     from 64 px (smaller it is just mush).
        rand = 6.25 if n >= 64 else 1.0
        _diskette(p, s, rand, rand, 64 - 2 * rand, n >= 64)
    p.end()
    return img


def _png_bytes(img: QImage) -> bytes:
    """DE: QImage als PNG-Bytes. EN: QImage as PNG bytes."""
    puffer = QByteArray()
    io = QBuffer(puffer)
    io.open(QIODevice.WriteOnly)
    img.save(io, "PNG")
    io.close()
    return bytes(puffer)


def ico_schreiben(pfad: str, groessen=(16, 24, 32, 48, 64, 128, 256), entwurf: str = None) -> None:
    """DE: Mehrstufige .ico-Datei selbst schreiben (PNG-Eintraege, ab Vista
    gueltig), da Qt nur eine Groesse schreibt und Pillow fehlt.
    EN: Write a multi-size .ico ourselves (PNG entries, valid since Vista),
    since Qt writes only one size and Pillow is missing."""
    daten = [_png_bytes(zeichnen(g, entwurf)) for g in groessen]
    kopf = struct.pack("<HHH", 0, 1, len(groessen))
    versatz = 6 + 16 * len(groessen)
    eintraege = b""
    for g, d in zip(groessen, daten):
        # DE: 256 wird als 0 eingetragen. EN: 256 is stored as 0.
        eintraege += struct.pack("<BBBBHHII", g % 256, g % 256, 0, 0, 1, 32, len(d), versatz)
        versatz += len(d)
    with open(pfad, "wb") as f:
        f.write(kopf + eintraege + b"".join(daten))


def main() -> None:
    global ENTWURF
    if len(sys.argv) > 1 and sys.argv[1].upper() in ("A", "B", "C", "D"):
        ENTWURF = sys.argv[1].upper()
    QGuiApplication(sys.argv[:1])
    os.makedirs(ZIEL, exist_ok=True)
    zeichnen(256).save(os.path.join(ZIEL, "symbol.png"))
    if sys.platform == "darwin" and shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            iconset = os.path.join(tmp, "symbol.iconset")
            os.makedirs(iconset)
            for g in (16, 32, 128, 256, 512):
                zeichnen(g).save(os.path.join(iconset, f"icon_{g}x{g}.png"))
                zeichnen(g * 2).save(os.path.join(iconset, f"icon_{g}x{g}@2x.png"))
            subprocess.run(["iconutil", "-c", "icns", iconset, "-o", os.path.join(ZIEL, "symbol.icns")], check=True)
    # DE: Windows-.ico, mehrere Groessen. EN: Windows .ico, several sizes.
    ico_schreiben(os.path.join(ZIEL, "symbol.ico"))
    print(f"Entwurf {ENTWURF} geschrieben nach {ZIEL}")


if __name__ == "__main__":
    main()
