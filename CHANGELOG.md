# Änderungsprotokoll

**Deutsch** | [English](CHANGELOG.en.md)

Alle nennenswerten Änderungen an diesem Projekt werden hier festgehalten.

## [0.9.1] – 2026-12-25

### Neu

- **Windows: vollständige Dateiangaben.** Unter Eigenschaften > Details
  zeigt `Diskettenretter.exe` jetzt Beschreibung, Produktname, Datei- und
  Produktversion, Firma, Copyright, Originaldateiname und Sprache (Deutsch).
  Die Angaben werden bei jedem Bau automatisch aus der Programmversion
  erzeugt (`werkzeuge/versionsdatei_erzeugen.py`).
- **Prüfung auf die Kontaktadresse** (`werkzeuge/adresse_pruefen.py` und
  Test): durchsucht Projekt und erzeugte PDFs danach, daß die Adresse nicht
  als Text oder Link auftaucht.

### Geändert

- **Kontaktadresse vor Adresssammlern geschützt:** Im Quelltext steht sie
  nicht mehr am Stück und nicht als mailto-Link; das Programm setzt sie erst
  zur Laufzeit zusammen. Im Über-Fenster bleibt sie sichtbar und anklickbar.
- **PDF-Anleitungen und Kurzbeschreibungen:** Die Adresse sieht aus wie der
  umgebende Text, ist aber weder Text noch Link (Vektor-Umrisse) und läßt
  sich deshalb weder auslesen noch kopieren.
- **Programmsymbol:** Die 16-px-Fassung zeigt nur noch Rahmen und Diskette
  und ist dadurch klein besser zu erkennen.

## [0.9.0] – 2026-12-25 – erste Vorabversion

### Neu

- **Disketten kopieren und retten**, auch beschädigte, für macOS, Windows
  und Linux. Ergebnis ist ein einziges ZIP.
- **Aufbau des ZIPs:** Ein Ordner mit genau dem Namen, den das System beim
  Lesen erkennt (Volume-Label), enthält nur die Dateien der Diskette mit
  Ordnerstruktur und Originaldatum. Daneben liegen das 1:1-Sektorabbild
  (`<ZIP-Name>.img`), der Prüfbericht (`Pruefbericht.txt` bzw. `Report.txt`),
  `unsichere_bytes.csv` mit jedem unsicheren Byte, die Konfidenzkarte
  `konfidenz.bin`, die Sitzungsdatei `.drsitzung` sowie wahlweise
  `Geloescht/` und `Beigaben/`.
- **ZIP-Name frei wählbar** (Feld „ZIP-Name“, Vorschlag: Diskettenname bzw.
  Seriennummer/Datum).
- **Beigaben:** beliebige eigene Dateien (z. B. ein Foto der Beschriftung)
  per Ziehen und Ablegen oder „Hinzufügen …“ mit ins ZIP legen; sie werden im
  Prüfbericht aufgeführt.
- **Updateprüfung** (Hilfe > Nach Updates suchen …, wahlweise beim Start;
  Vorgabe aus): eine einzige Anfrage an GitHub, keine weiteren Daten.
- **Abbild öffnen** (Ablage > Abbild öffnen …, Befehl-Umschalt-O): Rohabbilder
  `.img`/`.ima`/`.dsk`/`.vfd`/`.flp`, Sitzungen `.drsitzung` und
  Diskettenretter-ZIPs; eine gleichnamige `.drsitzung` neben dem Abbild wird
  bevorzugt. Dateien per Doppelklick ansehen, mit „Dateien herausholen …“
  samt Originaldatum in einen Ordner kopieren (vorhandene Dateien werden nie
  überschrieben) und daraus ein ZIP erzeugen.
- **Mehrfachlesungen mit Abstimmung:** Ein Sektor gilt erst nach mehreren
  (Vorgabe 3) byte-gleichen Lesungen als gut – USB-UFI-Laufwerke liefern bei
  schwachen Sektoren oft keinen Fehler, sondern jedesmal andere Daten.
  Sonst bitweiser Mehrheitsentscheid mit Konfidenz je Byte.
- **Lesestrategie:** schnelle spurweise Durchgänge (bei Spurfehler Sektor für
  Sektor), danach gezielte Wiederholungen schwacher Sektoren mit
  Neupositionieren des Kopfes; bestätigte Spuren werden übersprungen.
- **Zwei Laufwerke gleichzeitig:** Führung beim Umstecken der Diskette in
  Laufwerk B, automatisches Weiterlesen beim Einlegen, Prüfung des
  Bootsektors gegen eine falsche Diskette.
- **Nur ein Laufwerk angeschlossen:** Option „Danach Laufwerkswechsel
  anbieten (Umstecken)“ – nach dem Lesen das Laufwerk abziehen, ein anderes
  (gern am selben Anschluß) anstecken und die Diskette einlegen; das neue
  Laufwerk wird erkannt, und es wird weitergelesen. Laufwerke werden an
  Hersteller-, Produktkennung und Seriennummer erkannt, nicht am Anschluß.
  Die Lesungen werden je Laufwerk vermerkt.
- **Weiterer Durchgang:** dasselbe Laufwerk später erneut über eine Sitzung
  lesen lassen.
- **USB-Bus schonen:** jede Lesung mit eigenem Zeitlimit (Vorgabe 20 s),
  Abbrechen wirkt sofort; Lesepause nach jeder Lesung und nach Fehlern;
  wahlweise sektorweises Lesen; Hinweis, daß sich zwei Laufwerke am selben
  USB-Hub gegenseitig stören können.
- **Sitzungen** werden automatisch gespeichert (auch alle 30 s während des
  Lesens) und lassen sich später fortsetzen; Prüfung, ob dieselbe Diskette
  eingelegt ist. Sitzungsformat ohne pickle.
- **Sektorkarte** mit Farben (gut/unsicher/unlesbar/ungelesen), Markierung
  des gerade gelesenen Sektors und Einzelheiten je Sektor beim
  Darüberfahren.
- **Eigener FAT12-Leser** (FAT16 nebenbei): Standardwerte bei unbrauchbarem
  Bootsektor, zweite FAT-Kopie je Eintrag, lange Dateinamen, wahlweise
  gelöschte Dateien; Liste der betroffenen Dateien mit Blocknummern.
- **Sicherheit:** nur lesender Zugriff, Größenprüfung auf bekannte
  Diskettenformate bis 2,88 MB, Umgehung des Systempuffers
  (F_NOCACHE/O_DIRECT/NO_BUFFERING), kein Aushängen.
- **Rechte:** unter macOS Administrator-Abfrage über Apples authopen (die App
  läuft nie als root), unter Windows Administratorrechte per Manifest, unter
  Linux Gruppe disk/floppy.
- **Befehlszeilenbetrieb** (`--cli`) und simulierte Laufwerke (`--sim`) für
  Skripte und Tests.
- **Programmsymbol:** Diskette mit Telefonhörer und Punktreihe im abgerundeten
  Quadrat (Gestaltung wie telefonanleitungen.de).
- **Über-Dialog** mit Programmversion, Copyright, Lizenzhinweis und
  Kontaktadresse; kostenlos bereitgestellt von Telefonanleitungen.de.
- Oberfläche und Prüfbericht auf deutsch und englisch.
