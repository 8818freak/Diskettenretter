# Diskettenretter / Floppy Rescue

**English** | [Deutsch](README.de.md)

A graphical tool for copying and rescuing floppy disks -- damaged ones
included -- for macOS, Windows and Linux. The result is a single ZIP: a
folder named after the floppy with its files (folders, original dates), a
1:1 sector image and an inspection report that says exactly which bytes are
reliable and which are not. Existing images can be opened and unpacked as
well.

Version 0.9.1 is a preview release. A program by Mathias, provided
free of charge by [Telefonanleitungen.de](https://www.telefonanleitungen.de).

- **Product page:** <https://www.telefonanleitungen.de/diskettenretter>
- **User manual** (web page and PDF, German and English):
  <https://www.telefonanleitungen.de/diskettenretter-anleitung> -- the
  manuals are only available on the website.
- **Download:** [GitHub releases](https://github.com/8818freak/Diskettenretter/releases)
  (`Diskettenretter Ver. 0.9.1 Mac.dmg`, `Diskettenretter.exe`) or on the
  product page.

## Why multiple reads?

USB floppy drives (UFI class, i.e. practically every USB floppy drive sold
today) often do **not** report an error for weak sectors. Instead, they
return *different* data on every read. A single error-free read therefore
proves nothing -- a plain copy tool happily writes garbage into the image
without noticing.

Diskettenretter reads every sector several times:

- A sector counts as **good** only once at least *N* reads (default 3)
  returned byte-for-byte identical content **and** that content is the most
  frequent one.
- If there is data but not enough agreement, the sector is **unsure**. The
  image then contains a **bitwise majority vote** over all reads (weighted
  by frequency; on a tie the bit of the most frequent variant wins), with a
  **confidence per byte** (share of reads that returned exactly this byte).
- A sector that only produced read errors is **unreadable**; a sector never
  tried is **unread**.

## What you get

The ZIP (default target folder: Downloads; an existing name gets a
` (2)`, ` (3)` … suffix) contains a folder that bears **exactly the name the
system recognises when reading the floppy** (volume label) and holds **only
the floppy's files** -- with directory structure and original dates.
Everything else lies next to it:

| Entry | Content |
|---|---|
| `<label>/…` | Only the floppy's files, with folders and original FAT date/time. |
| `<ZIP name>.img` | 1:1 sector image (best estimate). Unreadable/unread sectors are filled with the text `<<UNLESBAR/UNREADABLE LBA nnnn>>` resp. `<<UNGELESEN/UNREAD LBA nnnn>>`, instantly visible in a hex editor. |
| `Deleted/…` (`Geloescht/…`) | Only if enabled: recovered deleted files (content guessed). |
| `Report.txt` (`Pruefbericht.txt`) | Inspection report, see below. |
| `uncertain_bytes.csv` (`unsichere_bytes.csv`) | Every byte with less than full confidence: LBA, track, side, sector, offset in sector and image, value, confidence in percent, region. |
| `konfidenz.bin` | Confidence map, one byte per image byte: 255 = all reads agree, 0 = no data. |
| `<ZIP name>.drsitzung` | All raw reads, to resume the rescue later. |
| `Extras/…` (`Beigaben/…`) | Files added by yourself, e.g. a photo of the floppy label. |

The CSV and `konfidenz.bin` are only written if at least one sector is not
good. Folder, report and CSV names follow the user interface language
(German names in parentheses).

The **ZIP name can be chosen freely** (field "ZIP name"). The volume label is
suggested; without a label the serial number and date
(`Diskette_1234-5678_2026-12-25`), otherwise just `Diskette_<date>`.

**Extras:** any files or folders of your own -- e.g. a photo of the label or
important notes -- can be dropped onto the list "Extras for the ZIP" or
added with "Add …". They go into `Extras/` and are listed in the report.

The **inspection report** lists format and geometry, file system (FAT12/FAT16,
label, serial number, OEM, cluster layout, warnings), the drives used, every
read pass with duration, the result counts, the SHA-256 of the image, a
table of all unsure/unreadable sectors (LBA, track/side/sector, byte offset,
number of reads, variants, frequency of the top variant, errors, unsure
bytes, region such as boot sector, FAT1, root directory or cluster plus
file name), the affected files with block numbers, the complete file list
with size, date, status and SHA-256, and a text sector map.

## Read strategy

1. **Fast passes:** read track by track (one request per track side). If a
   track fails, its sectors are read one by one. As many passes are made as
   confirmations are needed. Tracks whose sectors are all confirmed already
   are skipped -- important when resuming or with the second drive.
2. **Retries:** every still unconfirmed sector is read individually up to
   *max. retries* times (default 50) until enough reads agree. In between
   the head is repositioned (default: before every retry): a random
   neighbouring track 1--5 tracks away is read, every 10th time track 0.
   This makes the head approach anew and prevents a drive buffer from
   repeating the same data. The repositioning read also counts as an
   additional read of the sector it hit.

The operating system's cache is bypassed for all reads (see Safety),
otherwise retries would come from memory instead of the floppy.

## Two drives, replugging, another pass

Different drives often read different weak sectors. All reads end up in the
same session and are **recorded per drive**. Drives are identified by vendor
ID, product ID and serial number, not by USB port.

**Two drives connected at the same time:** with the option
**"Second drive B"** the program guides you after the run in drive A: if
sectors are still unsure or unreadable, a banner asks you to move the floppy
to drive B. Drives are checked every 3 seconds; as soon as the floppy is
detected in B, reading continues by itself and the reads of both drives are
merged (the report shows which drive contributed). If B already holds a
floppy, it waits until that one is removed first. "Skip" ends the
guidance. Afterwards the ZIP is created automatically. (Drives on the same
USB hub disturb each other, see below.)

**Only one drive connected -- replugging:** with **"Then offer a drive swap
(replug)"** (default: on) the program offers, after reading and as long as
sectors are still open, to continue with another drive: take out the
floppy, unplug the drive, plug in another drive (the same port is fine) and
insert the floppy. The program detects the new drive and continues by
itself; this works with any number of drives one after another. "Skip"
creates the ZIP right away.

**Another pass:** adds more reads to the session with the selected drive --
so the same drive can read again later (e.g. after cleaning the head), even
days later via "Open session".

## USB bus: drives can disturb each other

Field observation (2026-12-25): two USB floppy drives on the **same USB hub**
disturb each other. While one drive reads a damaged floppy (the driver retries
a bad sector for a long time), the other drive may stop working until the
read finishes. Therefore:

- Connect each drive to its own USB port if possible, and do not use the other
  drive while reading.
- Every device read runs in its own background thread with an **own time limit
  per read** (default 20 s). A read that hangs longer counts as an error, and
  **Cancel always works immediately**. A read still hanging in the kernel is
  allowed to finish before the device is closed.
- **Read pause** after every read (default 20 ms), plus 1.5 s after every read
  error, to give the bus some air.
- Optionally the fast passes can read **sector by sector** instead of whole
  tracks (slower but gentler on very bad floppies).
- The session is saved every 30 s. Ctrl-C/SIGTERM in CLI mode cancels cleanly
  and still writes the partial ZIP.

## Sessions

Everything read so far is a *session*. It is saved automatically (after
every run, on cancel and on quit) into the app data folder, subfolder
`Sitzungen` (on macOS
`~/Library/Application Support/Telefonanleitungen.de/Diskettenretter/Sitzungen`),
and is also included in every ZIP as `.drsitzung`.

- **File > Open session** (Ctrl+O) loads a session; **"Another pass"** adds
  more reads -- later, after cleaning the drive, or with a different drive.
- When continuing, the program compares the confirmed boot sector with the
  inserted floppy and refuses if it is obviously a different floppy, or if
  the format does not match.
- File format: gzip-compressed JSON with base64 sector contents --
  deliberately no pickle, so a foreign session file cannot execute code.

## Opening images and extracting files

**File > Open image …** (Cmd/Ctrl-Shift-O) opens raw images (`.img`, `.ima`,
`.dsk`, `.vfd`, `.flp`; the size must match a floppy format), sessions
(`.drsitzung`) and Floppy Rescue ZIPs (the enclosed session is used,
otherwise the image). If a `.drsitzung` of the same name lies next to an
image, it is preferred -- then with the real sector map.

- **Double-click** a file to open it (from a temporary copy).
- **Extract files …** copies the selected (or all) files with original dates
  and directory structure into a subfolder named after the floppy; existing
  files are never overwritten.
- **Create ZIP** turns it into a complete Floppy Rescue ZIP.

## Sector map

The window shows a grid of all sectors: columns = tracks, rows = side ×
sector.

- **green** good -- **yellow** unsure -- **red** unreadable -- **grey** unread
- The sector currently being read is outlined in blue.
- Hovering shows track/side/sector, LBA, state, number of reads, variants,
  errors, unsure bytes and the region (e.g. which file); a click puts this
  information into the status bar.

The file list next to it shows every file with size, date and status
(ok / affected / error / deleted); for affected files the tooltip names the
affected blocks.

## FAT12 parser

A standalone FAT12 reader (FAT16 as a bonus) without external tools, so files
can still be extracted from partly damaged images:

- **Boot sector unusable** -> default values of the detected format are used
  (only accepted if at least one FAT copy starts with the usual signature).
- **Second FAT copy:** for every FAT entry the copy whose sector is in better
  state is used; if both copies are good but differ, the report warns.
- **Long file names** (VFAT/LFN) are assembled (checksum verified).
- **Deleted files** (optional): entries marked 0xE5 are recovered by the
  classic undelete method (contiguous free clusters from the start cluster);
  the first character of the name becomes `_`.
- Every file's cluster chain is translated into sector numbers, so the report
  can say which files -- and which 512-byte blocks within them -- are
  affected by unsure/unreadable sectors. Broken chains, loops and directory
  loops are detected and reported.
- File names are sanitised for ZIP and file system; dates before 1980 are
  set to 1980-01-01.

If no FAT file system is found, the image (plus report, CSV and confidence
map) is still produced.

## Safety

- Devices are opened **exclusively read-only** (`O_RDONLY` resp.
  `GENERIC_READ`). There is no write path anywhere in the program.
- Before reading, the device must really be a floppy: the media size must
  match a **known floppy format** (at most 2.88 MB). The check is repeated on
  the opened device itself. Only expected device paths are accepted
  (`/dev/rdiskN`, `/dev/fdN`/`/dev/sdX`, `\\.\X:`). A hard disk or USB stick
  can never be touched by accident.
- The OS cache is bypassed: macOS `F_NOCACHE`, Linux `O_DIRECT`, Windows
  `FILE_FLAG_NO_BUFFERING`.
- Mounted floppies are **not** unmounted -- raw reading works anyway.

## Permissions per system

- **macOS:** `/dev/rdiskN` belongs to `root:operator`. The program first tries
  to open the device normally; if that is not permitted, it uses Apple's
  `/usr/libexec/authopen`, which shows the system's administrator prompt and
  opens the device **read-only**. The file descriptor is handed over to the
  program -- the app itself **never runs as root**.
- **Windows:** raw access to `\\.\A:` needs administrator rights. Start the
  program as administrator; the built `.exe` requests this itself via its
  manifest.
- **Linux:** read access to `/dev/fd0` resp. `/dev/sdX` needs membership in
  the group `disk` or `floppy` (or root).

Drive detection: on macOS via the USB device tree (UFI interface, or a
removable medium of floppy size); the drive is identified by vendor ID,
product ID and serial number, not by port -- so it is recognised again after
replugging. Two identical models without a serial number are additionally
told apart by port. On Linux via
`/sys/block` (`fd*`, and `sd*` if removable and of floppy size). On Windows
via removable drive letters with a floppy media type or floppy size
(A: and B: are listed even when empty). The Windows code path is prepared in
the source; builds and tests happen in a Windows environment.

## Supported formats

Formats are recognised solely by the media size reported by the drive.

| Format | Tracks | Sides | Sectors/track | Size |
|---|---|---|---|---|
| 160 KB (5.25" SS) | 40 | 1 | 8 | 163,840 bytes |
| 180 KB (5.25" SS) | 40 | 1 | 9 | 184,320 bytes |
| 320 KB (5.25" DS) | 40 | 2 | 8 | 327,680 bytes |
| 360 KB (5.25" DD) | 40 | 2 | 9 | 368,640 bytes |
| 720 KB (3.5" DD) | 80 | 2 | 9 | 737,280 bytes |
| 1.2 MB (5.25" HD) | 80 | 2 | 15 | 1,228,800 bytes |
| 1.44 MB (3.5" HD) | 80 | 2 | 18 | 1,474,560 bytes |
| 1.68 MB (DMF) | 80 | 2 | 21 | 1,720,320 bytes |
| 2.88 MB (3.5" ED) | 80 | 2 | 36 | 2,949,120 bytes |

Sector size is always 512 bytes. Whether a format can actually be read
depends on the drive (most USB drives only handle 720 KB and 1.44 MB).

## Usage

1. Insert the floppy and select it under **Drive A** ("Rescan" if needed).
   Optionally tick **Second drive B** and select the second drive, or --
   with just one drive -- leave **Then offer a drive swap (replug)** on.
2. Adjust the settings if desired: **Confirmations** (2--10, default 3),
   **Max. retries per weak sector** (1--500, default 50), **Reposition
   every** (0--50 retries, 0 = never, default 1), **Also recover deleted
   files**, **Read track-wise**, **Read pause** (default 20 ms), **Time limit
   per read** (default 20 s), ZIP name and ZIP target folder; optionally add
   extras.
3. **Read new floppy.** Progress shows phase, track/sector and an estimate of
   the remaining time. **Cancel** stops at any time; the session is kept.
4. At the end the ZIP is created automatically; **Create ZIP** (Ctrl+E)
   creates it again, e.g. with a different name or after another pass.

The interface is available in German and English (menu
"Sprache / Language"); the report is written in the selected language.

## Troubleshooting (selection)

- **Two drives on the same USB hub:** the other drive fails while reading --
  use separate ports or replug.
- **macOS with VMware Fusion** (process `vmware-usbarbitrator`): Fusion can
  disturb media changes on USB floppy drives (medium seemingly gone,
  constant mounting/unmounting), especially when the floppy is inserted only
  after plugging in the drive. Remedy: insert the floppy first, then plug in
  the drive and choose "Mac" when asked "Mac or virtual machine"; or assign
  the drive permanently to the Mac in Fusion, or quit Fusion. The app then
  shows a note below the drives.
- **"No permission":** on macOS the administrator prompt was declined, on
  Windows administrator rights are missing.
- **Gatekeeper (macOS):** the app is self-signed but not notarised -- on
  first launch choose "Open Anyway" under System Settings > Privacy &
  Security.

More in the [user manual](https://www.telefonanleitungen.de/diskettenretter-anleitung).

## Command line

Without arguments the GUI starts. Additional options:

| Option | Meaning |
|---|---|
| `--cli` | Read without GUI (for scripts/tests) |
| `--laufwerk X` | Drive: key (`usb:…`, `linux:fd0`, `win:A`), device (`disk3`) or `auto` (default: first drive with a floppy) |
| `--ziel FOLDER` | Target folder for the ZIP (default: `~/Downloads`) |
| `--versuche N` | Max. retries per weak sector (default 50) |
| `--bestaetigung N` | Required identical reads (default 3) |
| `--sitzung FILE` | Continue an existing session (`.drsitzung`) |
| `--name NAME` | ZIP name (otherwise from the label) |
| `--sprache de\|en` | Report language (default `de`) |
| `--geloeschte` | Also recover deleted files |
| `--sim IMAGE` | Simulated drives "Simulation A" and "Simulation B" from an image file (also works with the GUI) |
| `--sim-schwach 1,2` | LBAs that return random data on every read (drive A only) |
| `--sim-hart 3` | LBAs that always return an I/O error (both simulated drives) |
| `--sim-verzoegerung S` | Simulated delay in seconds per sector |
| `--pause MS` | Pause after every read (default 20 ms) |
| `--zeitlimit S` | Own time limit per read (default 20 s) |
| `--sektorweise` | Fast passes read sector by sector instead of track-wise |

Example:

```sh
.venv/bin/python Diskettenretter.py --cli --laufwerk auto --ziel ~/Desktop --sprache en
```

In CLI mode repositioning is fixed at every retry and there is no
two-drive guidance (run again with `--sitzung` and the other drive
instead). Exit code 2 means no matching drive with a floppy was found;
the detected drives are then listed.

## Running from source

Requires Python 3.11--3.13.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python Diskettenretter.py
```

## Building

All build scripts create/use a virtual environment, install the
requirements plus PyInstaller 6.22.2, generate the icon
(`werkzeuge/symbol_erzeugen.py`) and build a standalone app.

- **macOS:** `./build_mac.sh` -> `dist/Diskettenretter.app` and
  `dist/Diskettenretter Ver. 0.9.1 Mac.dmg`
. Signing happens in exactly one
  `codesign` call at the end, with the identity from the environment
  variable `DISKETTENRETTER_CODESIGN_IDENTITAET` (default
  `8818freak Codesign`). If that identity is not in the keychain, or with
  `OHNE_SIGNATUR=1`, the app stays ad-hoc signed. Tip: on the first keychain
  prompt choose "Always Allow".
- **Windows:** `build_windows.bat` (venv `.venv_win`) ->
  `dist\Diskettenretter.exe` (single file), which requests administrator
  rights via its manifest (`--uac-admin`). The entries under
  Properties > Details (description, version, copyright …) are generated
  on every build by `werkzeuge/versionsdatei_erzeugen.py` from
  `diskettenretter/info.py`.
- **Linux:** `./build_linux.sh` -> `dist/Diskettenretter/`.

Start test for a build: with the environment variable
`DISKETTENRETTER_SELBSTTEST=1` the window opens and the program quits after
3 seconds.

## Tests

The tests need no hardware: simulated drives with weak, bit-flipping and
hard-error sectors on a synthesised FAT12 image, plus a headless GUI run
(Qt `offscreen`).

```sh
.venv/bin/python -m pytest -q tests
```

## Tech stack

- [PySide6](https://pypi.org/project/PySide6/) (Qt for Python) -- user interface
- Everything else is the Python standard library (`ctypes` for Windows,
  `ioctl`/`fcntl` for macOS, own FAT12 parser) -- no external tools.

## Updates

Help → "Check for updates …" asks GitHub once for the latest version; "Check
for updates at startup" (off by default) does so on every start. Only this one
request is made, no data is sent. If it fails (no network, repository not yet
available), nothing happens.

## License

[GNU General Public License v3.0](LICENSE)

© 2026 Mathias Herbers (8818freak), [Telefonanleitungen.de](https://www.telefonanleitungen.de)

PySide6/Qt are licensed under the LGPL-3.0; details in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). All changes per version are
listed in the [changelog](CHANGELOG.en.md) ([Deutsch](CHANGELOG.md)).
