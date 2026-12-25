# Changelog

[Deutsch](CHANGELOG.md) | **English**

All notable changes to this project are recorded here.

## [0.9.1] – 2026-12-25

### New

- **Windows: complete file details.** Under Properties > Details,
  `Diskettenretter.exe` now shows description, product name, file and
  product version, company, copyright, original file name and language
  (German). The details are generated automatically from the program
  version on every build (`werkzeuge/versionsdatei_erzeugen.py`).
- **Check for the contact address** (`werkzeuge/adresse_pruefen.py` and a
  test): searches the project and generated PDFs to make sure the address
  does not appear as text or link.

### Changed

- **Contact address protected from harvesters:** the source no longer
  contains it in one piece or as a mailto link; the program assembles it at
  run time. It stays visible and clickable in the About window.
- **PDF manuals and short descriptions:** the address looks like the
  surrounding text but is neither text nor link (vector outlines), so it
  cannot be extracted or copied.
- **Program icon:** the 16 px version now shows only the frame and the
  floppy, which makes it easier to recognise at small size.

## [0.9.0] – 2026-12-25 – first preview release

### New

- **Copy and rescue floppy disks**, damaged ones included, on macOS, Windows
  and Linux. The result is a single ZIP.
- **ZIP layout:** a folder bearing exactly the name the system recognises
  when reading (volume label) holds only the floppy's files with directory
  structure and original dates. Next to it are the 1:1 sector image
  (`<ZIP name>.img`), the inspection report (`Report.txt` or
  `Pruefbericht.txt`), `uncertain_bytes.csv` listing every unsure byte, the
  confidence map `konfidenz.bin`, the session file `.drsitzung` and
  optionally `Deleted/` and `Extras/`.
- **Freely chosen ZIP name** (field “ZIP name”, suggestion: floppy name or
  serial number/date).
- **Extras:** put any files of your own (e.g. a photo of the label) into the
  ZIP by drag and drop or “Add …”; they are listed in the report.
- **Update check** (Help > Check for updates …, optionally at startup; off by
  default): a single request to GitHub, no other data.
- **Open image** (File > Open image …, Cmd-Shift-O): raw images
  `.img`/`.ima`/`.dsk`/`.vfd`/`.flp`, sessions `.drsitzung` and Floppy
  Rescue ZIPs; a `.drsitzung` of the same name next to the image is
  preferred. View files by double-click, copy them with original dates into
  a folder with “Extract files …” (existing files are never overwritten) and
  create a ZIP from it.
- **Multiple reads with voting:** a sector only counts as good after several
  (default 3) byte-identical reads – USB UFI drives often report no error
  for weak sectors but return different data on every read. Otherwise a
  bitwise majority vote with per-byte confidence.
- **Read strategy:** fast track-by-track passes (sector by sector if a track
  fails), then targeted retries of weak sectors with head repositioning;
  confirmed tracks are skipped.
- **Two drives at the same time:** guidance for moving the floppy to drive B,
  automatic continuation when it is inserted, boot sector check against a
  wrong floppy.
- **Only one drive connected:** option “Then offer a drive swap (replug)” –
  after reading, unplug the drive, plug in another one (the same port is
  fine) and insert the floppy; the new drive is detected and reading
  continues. Drives are identified by vendor ID, product ID and serial
  number, not by port. Reads are recorded per drive.
- **Another pass:** read again later with the same drive via a session.
- **Spare the USB bus:** every read with its own time limit (default 20 s),
  cancel works immediately; read pause after every read and after errors;
  optional sector-by-sector reading; note that two drives on the same USB
  hub can disturb each other.
- **Sessions** are saved automatically (also every 30 s while reading) and
  can be resumed later; check that the same floppy is inserted. Session
  format without pickle.
- **Sector map** with colours (good/unsure/unreadable/unread), highlight of
  the sector being read and per-sector details on hover.
- **Own FAT12 parser** (FAT16 as a bonus): default values for an unusable
  boot sector, second FAT copy per entry, long file names, optionally
  deleted files; list of affected files with block numbers.
- **Safety:** read-only access, size check against known floppy formats up
  to 2.88 MB, OS cache bypassed (F_NOCACHE/O_DIRECT/NO_BUFFERING), no
  unmounting.
- **Permissions:** on macOS an administrator prompt via Apple's authopen (the
  app never runs as root), on Windows administrator rights via manifest, on
  Linux group disk/floppy.
- **Command-line mode** (`--cli`) and simulated drives (`--sim`) for scripts
  and tests.
- **Program icon:** floppy with telephone handset and a row of dots in a
  rounded square (design in the style of telefonanleitungen.de).
- **About dialog** with version, copyright, license note and contact
  address; provided free of charge by Telefonanleitungen.de.
- User interface and report in German and English.
