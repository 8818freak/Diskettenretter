# Diskettenretter / Floppy Rescue

[English](README.md) | **Deutsch**

Ein Programm mit Oberfläche zum Kopieren und Retten von Disketten – auch
beschädigten – für macOS, Windows und Linux. Ergebnis ist ein einziges ZIP:
darin ein Ordner mit dem Namen der Diskette und ihren Dateien (Ordner,
Originaldatum), ein 1:1-Sektorabbild und ein Prüfbericht, der genau sagt,
welche Bytes sicher sind und welche nicht. Vorhandene Abbilder lassen sich
ebenfalls öffnen und auspacken.

Version 0.9.1 ist eine Vorabversion. Ein Programm von Mathias,
kostenlos bereitgestellt von [Telefonanleitungen.de](https://www.telefonanleitungen.de).

- **Programmseite:** <https://www.telefonanleitungen.de/diskettenretter>
- **Bedienungsanleitung** (Webseite und PDF, deutsch und englisch):
  <https://www.telefonanleitungen.de/diskettenretter-anleitung> – die
  Anleitungen gibt es nur auf der Webseite.
- **Download:** [GitHub-Releases](https://github.com/8818freak/Diskettenretter/releases)
  (`Diskettenretter Ver. 0.9.1 Mac.dmg`, `Diskettenretter.exe`) oder auf der
  Programmseite.

## Warum mehrfach lesen?

USB-Diskettenlaufwerke (Klasse UFI, also praktisch jedes heute erhältliche
USB-Diskettenlaufwerk) melden bei schwachen Sektoren oft **keinen** Fehler.
Statt dessen liefern sie bei jedem Lesen *andere* Daten. Eine einzelne
fehlerfreie Lesung beweist daher nichts – ein gewöhnliches Kopierprogramm
schreibt dann unbemerkt Datenmüll ins Abbild.

Der Diskettenretter liest jeden Sektor mehrfach:

- Ein Sektor gilt erst als **gut**, wenn mindestens *N* Lesungen
  (Vorgabe 3) byte-genau denselben Inhalt geliefert haben **und** dieser
  Inhalt der häufigste ist.
- Gibt es Daten, aber keine ausreichende Übereinstimmung, ist der Sektor
  **unsicher**. Im Abbild steht dann ein **bitweiser Mehrheitsentscheid**
  über alle Lesungen (nach Häufigkeit gewichtet; bei Gleichstand gewinnt das
  Bit der häufigsten Variante), dazu eine **Konfidenz je Byte** (Anteil der
  Lesungen, die genau dieses Byte geliefert haben).
- Ein Sektor, der nur Lesefehler brachte, ist **unlesbar**; ein nie
  versuchter Sektor ist **ungelesen**.

## Was man bekommt

Das ZIP (Vorgabe-Zielordner: Downloads; ist der Name schon vergeben, wird
` (2)`, ` (3)` … angehängt) enthält einen Ordner, der **genau den Namen
trägt, den das System beim Lesen der Diskette erkennt** (Volume-Label), und
**nur die Dateien der Diskette** enthält – mit Ordnerstruktur und
Originaldatum. Alles andere liegt daneben:

| Eintrag | Inhalt |
|---|---|
| `<Label>/…` | Nur die Dateien der Diskette, mit Ordnern und originalem FAT-Datum samt Uhrzeit. |
| `<ZIP-Name>.img` | Sektorabbild 1:1 (bester Schätzwert). Unlesbare/ungelesene Sektoren sind mit dem Text `<<UNLESBAR/UNREADABLE LBA nnnn>>` bzw. `<<UNGELESEN/UNREAD LBA nnnn>>` aufgefüllt – im Hex-Editor sofort zu erkennen. |
| `Geloescht/…` (`Deleted/…`) | Nur wenn eingeschaltet: gerettete gelöschte Dateien (Inhalt geschätzt). |
| `Pruefbericht.txt` (`Report.txt`) | Prüfbericht, siehe unten. |
| `unsichere_bytes.csv` (`uncertain_bytes.csv`) | Jedes Byte ohne volle Konfidenz: LBA, Spur, Seite, Sektor, Versatz im Sektor und im Abbild, Wert, Konfidenz in Prozent, Bereich. |
| `konfidenz.bin` | Konfidenzkarte, ein Byte je Abbild-Byte: 255 = alle Lesungen gleich, 0 = keine Daten. |
| `<ZIP-Name>.drsitzung` | Alle Rohlesungen, um die Rettung später fortzusetzen. |
| `Beigaben/…` (`Extras/…`) | Selbst hinzugefügte Dateien, z. B. ein Foto der Diskettenbeschriftung. |

CSV und `konfidenz.bin` werden nur geschrieben, wenn mindestens ein Sektor
nicht gut ist. Ordner-, Bericht- und CSV-Namen richten sich nach der
Sprache der Oberfläche (englische Namen in Klammern).

Der **ZIP-Name ist frei wählbar** (Feld „ZIP-Name“). Vorgeschlagen wird das
Volume-Label; ohne Label Seriennummer und Datum
(`Diskette_1234-5678_2026-12-25`), sonst nur `Diskette_<Datum>`.

**Beigaben:** Beliebige eigene Dateien oder Ordner – etwa ein Foto der
Beschriftung oder wichtige Hinweise – lassen sich per Ziehen und Ablegen
oder „Hinzufügen …“ in die Liste „Beigaben fürs ZIP“ legen. Sie landen in
`Beigaben/` und werden im Prüfbericht aufgeführt.

Der **Prüfbericht** enthält Format und Geometrie, Dateisystem (FAT12/FAT16,
Label, Seriennummer, OEM, Clusteraufteilung, Warnungen), die benutzten
Laufwerke, jeden Lesedurchgang mit Dauer, die Ergebniszählung, die SHA-256
des Abbilds, eine Tabelle aller unsicheren/unlesbaren Sektoren (LBA,
Spur/Seite/Sektor, Byte-Versatz, Anzahl Lesungen, Varianten, Häufigkeit der
häufigsten Variante, Fehler, unsichere Bytes, Bereich wie Bootsektor, FAT1,
Stammverzeichnis oder Cluster samt Dateiname), die betroffenen Dateien mit
Blocknummern, die vollständige Dateiliste mit Größe, Datum, Status und
SHA-256 sowie eine Sektorkarte als Text.

## Lesestrategie

1. **Schnelle Durchgänge:** spurweise lesen (eine Leseanforderung je
   Spurseite). Schlägt eine Spur fehl, werden ihre Sektoren einzeln
   gelesen. Es werden so viele Durchgänge gemacht, wie Bestätigungen nötig
   sind. Spuren, deren Sektoren schon alle bestätigt sind, werden
   übersprungen – wichtig beim Fortsetzen und beim zweiten Laufwerk.
2. **Wiederholungen:** Jeder noch nicht bestätigte Sektor wird einzeln bis
   zu *Max. Versuche* mal (Vorgabe 50) gelesen, bis genug Lesungen
   übereinstimmen. Zwischendurch wird neu positioniert (Vorgabe: vor jedem
   Wiederholungsversuch): Gelesen wird eine zufällige Nachbarspur 1–5
   Spuren entfernt, jedes 10. Mal Spur 0. So fährt der Kopf neu an, und
   kein Laufwerkspuffer wiederholt dieselben Daten. Die Lesung beim
   Neupositionieren zählt zusätzlich als Lesung des getroffenen Sektors.

Der Zwischenspeicher des Betriebssystems wird bei allen Lesungen umgangen
(siehe Sicherheit), sonst kämen Wiederholungen aus dem Speicher statt von
der Diskette.

## Zwei Laufwerke, Umstecken, weiterer Durchgang

Verschiedene Laufwerke lesen oft verschiedene schwache Sektoren. Alle
Lesungen landen in derselben Sitzung und werden **je Laufwerk vermerkt**.
Laufwerke werden an Hersteller-/Produktkennung und Seriennummer erkannt,
nicht am USB-Anschluß.

**Zwei Laufwerke gleichzeitig angeschlossen:** Mit der
Option **„Zweites Laufwerk B:“** führt das Programm nach dem Lesen in
Laufwerk A weiter: Sind noch Sektoren unsicher oder unlesbar, bittet eine
Hinweisleiste, die Diskette in Laufwerk B umzustecken. Die Laufwerke werden
alle 3 Sekunden abgefragt; sobald die Diskette in B erkannt ist, geht es
von selbst weiter, und die Lesungen beider Laufwerke werden zusammengeführt
(der Bericht zeigt, welches Laufwerk beigetragen hat). Steckt in B schon
eine Diskette, wartet das Programm, bis sie herausgenommen ist.
„Überspringen“ beendet die Führung. Danach wird das ZIP automatisch
erstellt. (Am selben USB-Hub stören sich die Laufwerke, siehe unten.)

**Nur ein Laufwerk angeschlossen – Umstecken:** Mit **„Danach
Laufwerkswechsel anbieten (Umstecken)“** (Vorgabe: an) bietet das Programm
nach dem Lesen an, mit einem anderen Laufwerk weiterzumachen, solange noch
Sektoren offen sind: Diskette herausnehmen, Laufwerk abziehen, ein anderes
Laufwerk – gern am selben Anschluß – anstecken und die Diskette einlegen.
Das Programm erkennt das neue Laufwerk und liest von selbst weiter; das
geht mit beliebig vielen Laufwerken nacheinander. „Überspringen“ erstellt
gleich das ZIP.

**Weiterer Durchgang:** fügt der Sitzung weitere Lesungen mit dem gewählten
Laufwerk hinzu – so liest dasselbe Laufwerk später erneut (z. B. nach dem
Reinigen des Kopfes), auch Tage später über „Sitzung öffnen“.

## USB-Bus: Laufwerke können sich gegenseitig stören

Beobachtung aus der Praxis (25.12.2026): Zwei USB-Diskettenlaufwerke am
**selben USB-Hub** stören sich gegenseitig. Liest das eine eine beschädigte
Diskette (der Treiber wiederholt einen schlechten Sektor sehr lange), kann das
andere so lange ausfallen. Deshalb gilt:

- Jedes Laufwerk möglichst an einen eigenen USB-Anschluß hängen und das andere
  Laufwerk während des Lesens nicht benutzen.
- Jede Gerätelesung läuft in einem eigenen Hintergrund-Thread mit **eigenem
  Zeitlimit je Lesung** (Vorgabe 20 s). Hängt eine Lesung länger, zählt sie
  als Fehler, und **Abbrechen wirkt immer sofort**. Eine im Kern noch hängende
  Lesung darf zu Ende laufen, bevor das Gerät geschlossen wird.
- **Lesepause** nach jeder Lesung (Vorgabe 20 ms), nach jedem Lesefehler
  zusätzlich 1,5 s, damit der Bus Luft bekommt.
- Wahlweise lesen auch die schnellen Durchgänge **sektorweise** statt
  spurweise (langsamer, aber schonender bei sehr schlechten Disketten).
- Die Sitzung wird alle 30 s gesichert. Strg-C bzw. SIGTERM bricht im
  Befehlszeilenmodus sauber ab und schreibt trotzdem das Teil-ZIP.

## Sitzungen

Alles bisher Gelesene ist eine *Sitzung*. Sie wird automatisch gespeichert
(nach jedem Lauf, beim Abbrechen und beim Beenden), und zwar im
Programmdatenordner, Unterordner `Sitzungen` (unter macOS
`~/Library/Application Support/Telefonanleitungen.de/Diskettenretter/Sitzungen`),
und liegt außerdem jedem ZIP als `.drsitzung` bei.

- **Ablage > Sitzung öffnen …** (Befehl/Strg-O) lädt eine Sitzung;
  **„Weiterer Durchgang“** fügt weitere Lesungen hinzu – später, nach dem
  Reinigen des Laufwerks oder mit einem anderen Laufwerk.
- Beim Fortsetzen vergleicht das Programm den bestätigten Bootsektor mit der
  eingelegten Diskette und verweigert, wenn es offensichtlich eine andere
  Diskette ist oder das Format nicht paßt.
- Dateiformat: gzip-komprimiertes JSON mit Sektorinhalten in base64 –
  bewußt kein pickle, damit eine fremde Sitzungsdatei keinen Code ausführen
  kann.

## Abbild öffnen und Dateien herausholen

**Ablage > Abbild öffnen …** (Befehl/Strg-Umschalt-O) öffnet Rohabbilder
(`.img`, `.ima`, `.dsk`, `.vfd`, `.flp`; die Größe muß einem
Diskettenformat entsprechen), Sitzungen (`.drsitzung`) und
Diskettenretter-ZIPs (dort wird die beiliegende Sitzung benutzt, sonst das
Abbild). Liegt neben einem Abbild eine gleichnamige `.drsitzung`, wird sie
bevorzugt – dann mit echter Sektorkarte.

- **Doppelklick** auf eine Datei öffnet sie (aus einer vorübergehenden Kopie).
- **Dateien herausholen …** kopiert die markierten (oder alle) Dateien mit
  Originaldatum und Ordnerstruktur in einen Unterordner mit dem
  Diskettennamen; vorhandene Dateien werden nie überschrieben.
- **ZIP erstellen** macht daraus ein vollständiges Diskettenretter-ZIP.

## Sektorkarte

Das Fenster zeigt ein Raster aller Sektoren: Spalten = Spuren, Zeilen =
Seite × Sektor.

- **grün** gut – **gelb** unsicher – **rot** unlesbar – **grau** ungelesen
- Der gerade gelesene Sektor ist blau umrandet.
- Beim Darüberfahren erscheinen Spur/Seite/Sektor, LBA, Zustand, Anzahl
  Lesungen, Varianten, Fehler, unsichere Bytes und der Bereich (z. B.
  welche Datei); ein Klick schreibt diese Angaben in die Statuszeile.

Die Dateiliste daneben zeigt jede Datei mit Größe, Datum und Status
(ok / betroffen / Fehler / gelöscht); bei betroffenen Dateien nennt der
Tooltip die betroffenen Blöcke.

## FAT12-Leser

Ein eigenständiger FAT12-Leser (FAT16 nebenbei) ohne externe Werkzeuge,
damit auch aus teilbeschädigten Abbildern noch Dateien geholt werden
können:

- **Bootsektor unbrauchbar** → es werden die Standardwerte des erkannten
  Formats benutzt (nur anerkannt, wenn wenigstens eine FAT-Kopie mit der
  üblichen Kennung beginnt).
- **Zweite FAT-Kopie:** Für jeden FAT-Eintrag wird die Kopie benutzt, deren
  Sektor im besseren Zustand ist; sind beide Kopien gut, weichen aber
  voneinander ab, warnt der Bericht.
- **Lange Dateinamen** (VFAT/LFN) werden zusammengesetzt (mit Prüfsummen-
  kontrolle).
- **Gelöschte Dateien** (wahlweise): Mit 0xE5 markierte Einträge werden
  nach der klassischen Undelete-Methode gerettet (zusammenhängende freie
  Cluster ab dem Startcluster); das erste Zeichen des Namens wird zu `_`.
- Die Clusterkette jeder Datei wird in Sektornummern übersetzt, so daß der
  Bericht sagen kann, welche Dateien – und welche 512-Byte-Blöcke darin –
  von unsicheren/unlesbaren Sektoren betroffen sind. Defekte Ketten,
  Schleifen und Ordnerschleifen werden erkannt und gemeldet.
- Dateinamen werden für ZIP und Dateisystem entschärft; Datumsangaben vor
  1980 werden auf den 1.1.1980 gesetzt.

Wird kein FAT-Dateisystem gefunden, entstehen trotzdem Abbild, Bericht, CSV
und Konfidenzkarte.

## Sicherheit

- Geräte werden **ausschließlich lesend** geöffnet (`O_RDONLY` bzw.
  `GENERIC_READ`). Im ganzen Programm gibt es keinen Schreibpfad.
- Vor dem Lesen muß das Gerät wirklich eine Diskette sein: Die
  Mediengröße muß einem **bekannten Diskettenformat** entsprechen
  (höchstens 2,88 MB). Die Prüfung wird am geöffneten Gerät selbst
  wiederholt. Nur erwartete Gerätepfade werden angenommen (`/dev/rdiskN`,
  `/dev/fdN`/`/dev/sdX`, `\\.\X:`). Eine Festplatte oder ein USB-Stick kann
  so nie versehentlich angefaßt werden.
- Der Zwischenspeicher des Betriebssystems wird umgangen: macOS
  `F_NOCACHE`, Linux `O_DIRECT`, Windows `FILE_FLAG_NO_BUFFERING`.
- Gemountete Disketten werden **nicht** ausgehängt – rohes Lesen geht auch
  so.

## Rechte je System

- **macOS:** `/dev/rdiskN` gehört `root:operator`. Das Programm versucht
  zuerst, das Gerät normal zu öffnen; ist das nicht erlaubt, benutzt es
  Apples `/usr/libexec/authopen`, das die Administrator-Abfrage des Systems
  zeigt und das Gerät **nur lesend** öffnet. Der Dateideskriptor wird an
  das Programm übergeben – die App selbst läuft **nie als root**.
- **Windows:** Rohzugriff auf `\\.\A:` braucht Administratorrechte. Das
  Programm als Administrator starten; die gebaute `.exe` fordert das über
  ihr Manifest selbst an.
- **Linux:** Lesezugriff auf `/dev/fd0` bzw. `/dev/sdX` braucht die
  Mitgliedschaft in der Gruppe `disk` oder `floppy` (oder root).

Laufwerkserkennung: unter macOS über den USB-Gerätebaum (UFI-Schnittstelle
oder wechselbares Medium in Diskettengröße); das Laufwerk wird an
Hersteller-/Produktkennung und Seriennummer erkannt, nicht am Anschluß –
so wird es auch nach dem Umstecken wiedererkannt. Zwei gleiche Modelle ohne
Seriennummer werden zusätzlich am Anschluß unterschieden. Unter Linux über `/sys/block` (`fd*`, sowie `sd*`, wenn
wechselbar und in Diskettengröße). Unter Windows über wechselbare
Laufwerksbuchstaben mit Disketten-Medientyp oder Diskettengröße (A: und B:
erscheinen auch leer). Der Windows-Zweig ist im Quelltext vorbereitet; Bau
und Test erfolgen in einer Windows-Umgebung.

## Unterstützte Formate

Die Formate werden allein an der Mediengröße erkannt, die das Laufwerk
meldet.

| Format | Spuren | Seiten | Sektoren/Spur | Größe |
|---|---|---|---|---|
| 160 KB (5,25" SS) | 40 | 1 | 8 | 163.840 Byte |
| 180 KB (5,25" SS) | 40 | 1 | 9 | 184.320 Byte |
| 320 KB (5,25" DS) | 40 | 2 | 8 | 327.680 Byte |
| 360 KB (5,25" DD) | 40 | 2 | 9 | 368.640 Byte |
| 720 KB (3,5" DD) | 80 | 2 | 9 | 737.280 Byte |
| 1,2 MB (5,25" HD) | 80 | 2 | 15 | 1.228.800 Byte |
| 1,44 MB (3,5" HD) | 80 | 2 | 18 | 1.474.560 Byte |
| 1,68 MB (DMF) | 80 | 2 | 21 | 1.720.320 Byte |
| 2,88 MB (3,5" ED) | 80 | 2 | 36 | 2.949.120 Byte |

Die Sektorgröße ist immer 512 Byte. Ob ein Format tatsächlich gelesen
werden kann, hängt vom Laufwerk ab (die meisten USB-Laufwerke können nur
720 KB und 1,44 MB).

## Bedienung

1. Diskette einlegen und unter **Laufwerk A:** auswählen (bei Bedarf „Neu
   suchen“). Wahlweise **Zweites Laufwerk B:** ankreuzen und das zweite
   Laufwerk wählen, oder – mit nur einem Laufwerk – **Danach
   Laufwerkswechsel anbieten (Umstecken)** eingeschaltet lassen.
2. Bei Bedarf die Einstellungen anpassen: **Bestätigungen** (2–10,
   Vorgabe 3), **Max. Versuche je schwachem Sektor** (1–500, Vorgabe 50),
   **Neu positionieren alle** (0–50 Versuche, 0 = nie, Vorgabe 1),
   **Gelöschte Dateien mitretten**, **Spurweise lesen**, **Lesepause**
   (Vorgabe 20 ms), **Zeitlimit je Lesung** (Vorgabe 20 s), ZIP-Name und
   Zielordner fürs ZIP; wahlweise Beigaben hinzufügen.
3. **Neue Diskette lesen.** Der Fortschritt zeigt Phase, Spur/Sektor und
   eine geschätzte Restzeit. **Abbrechen** hält jederzeit an; die Sitzung
   bleibt erhalten.
4. Am Ende wird das ZIP automatisch erstellt; **ZIP erstellen**
   (Befehl/Strg-E) erzeugt es erneut, etwa mit anderem Namen oder nach
   einem weiteren Durchgang.

Die Oberfläche gibt es auf deutsch und englisch (Menü „Sprache /
Language“); der Bericht wird in der gewählten Sprache geschrieben.

## Fehlerbehebung (Auswahl)

- **Zwei Laufwerke am selben USB-Hub:** das andere Laufwerk fällt während
  des Lesens aus – getrennte Anschlüsse benutzen oder umstecken.
- **macOS mit VMware Fusion** (Prozeß `vmware-usbarbitrator`): Fusion kann
  den Medienwechsel bei USB-Diskettenlaufwerken stören (Medium scheinbar
  weg, ständiges Ein- und Aushängen), besonders wenn die Diskette erst nach
  dem Anstecken eingelegt wird. Abhilfe: erst die Diskette einlegen, dann
  das Laufwerk anstecken und bei der Frage „Mac oder virtuelle Maschine“
  „Mac“ wählen; oder das Laufwerk in Fusion dauerhaft dem Mac zuweisen bzw.
  Fusion beenden. Die App zeigt dann eine Hinweiszeile unter den Laufwerken.
- **„Keine Berechtigung“:** unter macOS wurde die Administrator-Abfrage
  abgelehnt, unter Windows fehlen Administratorrechte.
- **Gatekeeper (macOS):** Die App ist selbst signiert, aber nicht
  notarisiert – beim ersten Start unter Systemeinstellungen > Datenschutz &
  Sicherheit „Dennoch öffnen“ wählen.

Mehr in der [Bedienungsanleitung](https://www.telefonanleitungen.de/diskettenretter-anleitung).

## Befehlszeile

Ohne Argumente startet die Oberfläche. Zusätzliche Optionen:

| Option | Bedeutung |
|---|---|
| `--cli` | Ohne Oberfläche lesen (für Skripte/Tests) |
| `--laufwerk X` | Laufwerk: Schlüssel (`usb:…`, `linux:fd0`, `win:A`), Gerät (`disk3`) oder `auto` (Vorgabe: erstes Laufwerk mit Diskette) |
| `--ziel ORDNER` | Zielordner fürs ZIP (Vorgabe: `~/Downloads`) |
| `--versuche N` | Max. Versuche je schwachem Sektor (Vorgabe 50) |
| `--bestaetigung N` | Nötige identische Lesungen (Vorgabe 3) |
| `--sitzung DATEI` | Vorhandene Sitzung (`.drsitzung`) fortsetzen |
| `--name NAME` | ZIP-Name (sonst aus dem Label) |
| `--sprache de\|en` | Sprache des Berichts (Vorgabe `de`) |
| `--geloeschte` | Gelöschte Dateien mitretten |
| `--sim ABBILD` | Simulierte Laufwerke „Simulation A“ und „Simulation B“ aus einer Abbilddatei (geht auch mit der Oberfläche) |
| `--sim-schwach 1,2` | LBAs, die bei jedem Lesen Zufallsdaten liefern (nur Laufwerk A) |
| `--sim-hart 3` | LBAs, die immer einen E/A-Fehler liefern (beide simulierten Laufwerke) |
| `--sim-verzoegerung S` | Simulierte Verzögerung in Sekunden je Sektor |
| `--pause MS` | Pause nach jeder Lesung (Vorgabe 20 ms) |
| `--zeitlimit S` | Eigenes Zeitlimit je Lesung (Vorgabe 20 s) |
| `--sektorweise` | Schnelle Durchgänge sektorweise statt spurweise |

Beispiel:

```sh
.venv/bin/python Diskettenretter.py --cli --laufwerk auto --ziel ~/Desktop
```

Im Befehlszeilenbetrieb wird fest vor jedem Wiederholungsversuch neu
positioniert, und es gibt keine Führung für zwei Laufwerke (statt dessen
mit `--sitzung` und dem anderen Laufwerk erneut aufrufen). Rückgabewert 2
heißt: kein passendes Laufwerk mit Diskette gefunden; die erkannten
Laufwerke werden dann aufgelistet.

## Aus dem Quelltext starten

Benötigt Python 3.11–3.13.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python Diskettenretter.py
```

## Bauen

Alle Bauskripte legen eine virtuelle Umgebung an bzw. benutzen sie,
installieren die Abhängigkeiten samt PyInstaller 6.22.2, erzeugen das
Programmsymbol (`werkzeuge/symbol_erzeugen.py`) und bauen eine
eigenständige App.

- **macOS:** `./build_mac.sh` → `dist/Diskettenretter.app` und
  `dist/Diskettenretter Ver. 0.9.1 Mac.dmg`
. Signiert wird in genau einem
  `codesign`-Aufruf am Ende, mit der Identität aus der Umgebungsvariablen
  `DISKETTENRETTER_CODESIGN_IDENTITAET` (Vorgabe `8818freak Codesign`).
  Ist diese Identität nicht im Schlüsselbund, oder mit `OHNE_SIGNATUR=1`,
  bleibt die App ad-hoc signiert. Tip: bei der ersten
  Schlüsselbund-Abfrage „Immer erlauben“ wählen.
- **Windows:** `build_windows.bat` (Umgebung `.venv_win`) →
  `dist\Diskettenretter.exe` (eine einzige Datei), die per Manifest
  Administratorrechte anfordert (`--uac-admin`). Die Angaben unter
  Eigenschaften > Details (Beschreibung, Version, Copyright …) erzeugt
  `werkzeuge/versionsdatei_erzeugen.py` bei jedem Bau aus
  `diskettenretter/info.py`.
- **Linux:** `./build_linux.sh` → `dist/Diskettenretter/`.

Starttest für einen Build: Mit der Umgebungsvariablen
`DISKETTENRETTER_SELBSTTEST=1` öffnet sich das Fenster, und das Programm
beendet sich nach 3 Sekunden.

## Tests

Die Tests brauchen keine Hardware: simulierte Laufwerke mit schwachen,
bitkippenden und harten Fehlersektoren auf einem synthetisch erzeugten
FAT12-Abbild, dazu ein Oberflächendurchlauf ohne Bildschirm (Qt
`offscreen`).

```sh
.venv/bin/python -m pytest -q tests
```

## Technik

- [PySide6](https://pypi.org/project/PySide6/) (Qt for Python) – Oberfläche
- Alles übrige ist Python-Standardbibliothek (`ctypes` für Windows,
  `ioctl`/`fcntl` für macOS, eigener FAT12-Leser) – keine externen
  Werkzeuge.

## Updates

Hilfe → „Nach Updates suchen …“ fragt einmalig die neueste Version bei GitHub
ab; „Beim Start nach Updates suchen“ (Vorgabe aus) tut das bei jedem Start.
Es wird nur diese eine Anfrage gestellt, es werden keine Daten gesendet.
Scheitert sie (kein Netz, Repo noch nicht vorhanden), passiert einfach nichts.

## Lizenz

[GNU General Public License v3.0](LICENSE)

© 2026 Mathias Herbers (8818freak), [Telefonanleitungen.de](https://www.telefonanleitungen.de)

PySide6/Qt stehen unter der LGPL-3.0; Einzelheiten in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). Alle Änderungen je
Version stehen im [Änderungsprotokoll](CHANGELOG.md)
([English](CHANGELOG.en.md)).
