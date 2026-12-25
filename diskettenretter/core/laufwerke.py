"""
DE: Laufwerkserkennung und reiner Lesezugriff auf Disketten (macOS, Windows,
    Linux) sowie ein simuliertes Laufwerk für Tests.

    Sicherheitsregeln (gelten für alle Systeme):
    * Geräte werden AUSSCHLIESSLICH lesend geöffnet (O_RDONLY bzw.
      GENERIC_READ). Es gibt im ganzen Programm keinen Schreibpfad.
    * Vor dem Lesen wird geprüft, daß das Gerät wirklich eine Diskette ist:
      Mediengröße muß einem bekannten Diskettenformat entsprechen (höchstens
      2,88 MB). So kann nie versehentlich eine Festplatte angefaßt werden.
    * Gemountete Disketten werden nicht ausgehängt -- rohes Lesen geht auch
      so.
    * Der Puffer des Betriebssystems wird umgangen (macOS F_NOCACHE,
      Windows FILE_FLAG_NO_BUFFERING, Linux O_DIRECT), sonst kämen
      Wiederholungen aus dem Zwischenspeicher statt von der Diskette.

EN: Drive detection and read-only access to floppies (macOS, Windows,
    Linux), plus a simulated drive for tests.

    Safety rules (all systems):
    * Devices are opened EXCLUSIVELY read-only (O_RDONLY or GENERIC_READ).
      There is no write path anywhere in the program.
    * Before reading, the device is verified to really be a floppy: the
      media size must match a known floppy format (at most 2.88 MB). So a
      hard disk can never be touched by accident.
    * Mounted floppies are not unmounted -- raw reading works anyway.
    * The OS cache is bypassed (macOS F_NOCACHE, Windows
      FILE_FLAG_NO_BUFFERING, Linux O_DIRECT), otherwise retries would come
      from the cache instead of the floppy.
"""

from __future__ import annotations

import os
import random
import re
import subprocess
import sys
from dataclasses import dataclass

from .geometrie import FORMATE, MAX_DISKETTENGROESSE, SEKTORGROESSE, format_fuer_groesse


class KeinDiskettenlaufwerk(Exception):
    """DE: Gerät ist (vermutlich) keine Diskette -- Zugriff verweigert.
    EN: Device is (probably) not a floppy -- access refused."""


class KeineBerechtigung(Exception):
    """DE: Rohzugriff nicht erlaubt bzw. Admin-Abfrage abgelehnt.
    EN: Raw access not permitted or admin prompt declined."""


@dataclass
class Laufwerk:
    """DE: Ein erkanntes Diskettenlaufwerk. EN: A detected floppy drive."""

    schluessel: str            # DE: stabile Kennung (z. B. USB-Port) / EN: stable id
    name: str                  # DE: Anzeigename / EN: display name
    geraet: str | None = None  # DE: Gerätepfad, wenn Medium da / EN: device path if media present
    groesse: int = 0           # DE: Mediengröße / EN: media size
    ufi: bool = True           # DE: als USB-UFI-Diskettenlaufwerk erkannt / EN: detected as UFI
    einhaengepunkt: str = ""   # DE: gemountet unter / EN: mounted at
    volumename: str = ""

    @property
    def hat_medium(self) -> bool:
        return bool(self.geraet) and format_fuer_groesse(self.groesse) is not None

    def anzeige(self) -> str:
        if self.hat_medium:
            fmt = format_fuer_groesse(self.groesse)
            return f"{self.name} – {self.geraet} ({fmt.name if fmt else self.groesse})"
        if self.geraet:
            return f"{self.name} – {self.geraet} (?? {self.groesse} B)"
        return f"{self.name} – (leer / empty)"


class Zugriff:
    """DE: Basisklasse für den Lesezugriff. EN: Base class for read access."""

    groesse: int = 0

    def lesen(self, versatz: int, laenge: int) -> bytes:  # pragma: no cover
        raise NotImplementedError

    def schliessen(self) -> None:  # pragma: no cover
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.schliessen()


def groesse_pruefen(groesse: int) -> None:
    """DE: Wirft KeinDiskettenlaufwerk, wenn die Größe keine Diskette ist.
    EN: Raises KeinDiskettenlaufwerk if the size is not a floppy."""
    if groesse > MAX_DISKETTENGROESSE or groesse not in FORMATE:
        raise KeinDiskettenlaufwerk(
            f"Mediengröße {groesse} Byte ist kein bekanntes Diskettenformat – "
            f"Zugriff aus Sicherheitsgründen verweigert. / Media size {groesse} bytes is "
            f"not a known floppy format – access refused for safety.")


# =====================================================================
# DE: Simuliertes Laufwerk (Tests, Vorführung)
# EN: Simulated drive (tests, demo)
# =====================================================================

class SimZugriff(Zugriff):
    """
    DE: Simuliertes Laufwerk auf Basis eines Abbilds.
        * ``hart``: Sektoren, die immer einen E/A-Fehler liefern.
        * ``schwach``: Sektoren, die bei JEDEM Lesen zufällige Daten liefern
          (wie das beobachtete UFI-Laufwerk).
        * ``kippend``: Sektor -> Wahrscheinlichkeit je Bit zu kippen
          (Originaldaten mit zufälligen Bitfehlern; Mehrheitsentscheid kann
          sie zurückgewinnen).
        * ``manchmal``: Sektor -> Wahrscheinlichkeit, korrekt gelesen zu
          werden (sonst Zufallsdaten).
    EN: Simulated drive based on an image.
        * ``hart``: sectors that always raise an I/O error.
        * ``schwach``: sectors returning random data on EVERY read (like the
          observed UFI drive).
        * ``kippend``: sector -> per-bit flip probability (original data with
          random bit errors; majority voting can recover them).
        * ``manchmal``: sector -> probability of a correct read (else random).
    """

    def __init__(self, abbild: bytes, hart=(), schwach=(), kippend=None,
                 manchmal=None, seed: int | None = 1, verzoegerung: float = 0.0,
                 haengen=None):
        groesse_pruefen(len(abbild))
        self.abbild = abbild
        self.groesse = len(abbild)
        self.hart = set(hart)
        self.schwach = set(schwach)
        self.kippend = dict(kippend or {})
        self.manchmal = dict(manchmal or {})
        self.zufall = random.Random(seed)
        self.verzoegerung = verzoegerung
        self.lesezugriffe = 0
        # DE: Sektor -> Sekunden, die eine Lesung hängt, bevor sie mit E/A-
        #     Fehler endet (wie Treiber-Wiederholungen). EN: hang seconds.
        self.haengen = dict(haengen or {})

    def _sektor(self, lba: int) -> bytes:
        echt = self.abbild[lba * SEKTORGROESSE:(lba + 1) * SEKTORGROESSE]
        z = self.zufall
        if lba in self.schwach:
            return z.randbytes(SEKTORGROESSE)
        if lba in self.manchmal and z.random() >= self.manchmal[lba]:
            return z.randbytes(SEKTORGROESSE)
        if lba in self.kippend:
            p = self.kippend[lba]
            b = bytearray(echt)
            for i in range(len(b)):
                for bit in range(8):
                    if z.random() < p:
                        b[i] ^= 1 << bit
            return bytes(b)
        return echt

    def lesen(self, versatz: int, laenge: int) -> bytes:
        if versatz % SEKTORGROESSE or laenge % SEKTORGROESSE or versatz + laenge > self.groesse:
            raise OSError(22, "Ungültiger Zugriff / invalid access")
        self.lesezugriffe += 1
        if self.verzoegerung:
            import time
            time.sleep(self.verzoegerung * laenge / SEKTORGROESSE)
        erster = versatz // SEKTORGROESSE
        anzahl = laenge // SEKTORGROESSE
        haengt = max((self.haengen.get(l, 0) for l in range(erster, erster + anzahl)), default=0)
        if haengt:
            import time
            time.sleep(haengt)
            raise OSError(5, "Input/output error nach Hängen (simuliert / simulated hang)")
        if any(l in self.hart for l in range(erster, erster + anzahl)):
            raise OSError(5, "Input/output error (simuliert / simulated)")
        return b"".join(self._sektor(l) for l in range(erster, erster + anzahl))


class SimLaufwerk(Laufwerk):
    """DE: Laufwerk-Eintrag für die Simulation. EN: Drive entry for simulation."""

    def __init__(self, zugriff: SimZugriff, schluessel="sim:A", name="Simulation A"):
        super().__init__(schluessel, name, "sim", zugriff.groesse, True, "", "")
        self.zugriff = zugriff


# =====================================================================
# DE: macOS
# EN: macOS
# =====================================================================

# DE: ioctl-Nummern aus <sys/disk.h>. EN: ioctl numbers from <sys/disk.h>.
_DKIOCGETBLOCKSIZE = 0x40046418   # _IOR('d', 24, uint32_t)
_DKIOCGETBLOCKCOUNT = 0x40086419  # _IOR('d', 25, uint64_t)
_F_NOCACHE = 48


def _mac_ioreg_baum() -> list:
    import plistlib
    roh = subprocess.run(["/usr/sbin/ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-l"],
                         capture_output=True, timeout=20).stdout
    if not roh.strip():
        return []
    d = plistlib.loads(roh)
    return d if isinstance(d, list) else [d]


def _mac_kinder(knoten, eigene: bool = False):
    """DE: Alle Nachfahren; mit ``eigene`` nicht in untergeordnete USB-Geräte
        (Hubs!) hinabsteigen.
    EN: All descendants; with ``eigene`` do not descend into nested USB
        devices (hubs!)."""
    for k in knoten.get("IORegistryEntryChildren", []) or []:
        if eigene and k.get("IOObjectClass") == "IOUSBHostDevice":
            continue
        yield k
        yield from _mac_kinder(k, eigene)


def _mac_diskutil_info(bsd: str) -> dict:
    import plistlib
    try:
        roh = subprocess.run(["/usr/sbin/diskutil", "info", "-plist", bsd],
                             capture_output=True, timeout=20).stdout
        return plistlib.loads(roh) if roh.strip() else {}
    except Exception:
        return {}


def _mac_entdecken() -> list[Laufwerk]:
    ergebnis: list[Laufwerk] = []
    for geraet in _mac_ioreg_baum():
        for dev in [geraet, *_mac_kinder(geraet)]:
            if dev.get("IOObjectClass") != "IOUSBHostDevice":
                continue
            unter = list(_mac_kinder(dev, eigene=True))
            ufi = any(k.get("bInterfaceClass") == 8 and k.get("bInterfaceSubClass") == 4
                      for k in unter if k.get("IOObjectClass") == "IOUSBHostInterface")
            medien = [k for k in unter if k.get("IOObjectClass") == "IOMedia"
                      and k.get("Whole") and k.get("BSD Name")]
            # DE: Nicht-UFI-Geräte nur, wenn ein wechselbares Medium in
            #     Diskettengröße drinsteckt (manche Laufwerke melden SCSI).
            # EN: Non-UFI devices only if a removable floppy-sized medium is
            #     inserted (some drives report SCSI).
            if not ufi:
                medien = [m for m in medien if m.get("Removable") and int(m.get("Size", 0)) in FORMATE]
                if not medien:
                    continue
            ort = dev.get("locationID")
            hersteller = (dev.get("USB Vendor Name") or "").strip()
            produkt = (dev.get("USB Product Name") or dev.get("IORegistryEntryName") or "USB").strip()
            name = produkt if not hersteller or produkt.startswith(hersteller) else f"{hersteller} {produkt}"
            # DE: Kennung nach Gerät (Hersteller-/Produkt-ID, Seriennummer), NICHT
            #     nach Anschluß -- so wird beim Umstecken an denselben Port ein
            #     anderes Laufwerk als anderes erkannt und dasselbe Laufwerk an
            #     einem anderen Port als dasselbe. Zwei gleiche Modelle ohne
            #     Seriennummer gleichzeitig: Anschluß wird angehängt.
            # EN: Identify by device (vendor/product ID, serial), NOT by port --
            #     so swapping drives on the same port is recognised, and the
            #     same drive on another port stays the same. Two identical
            #     models without serial at once: the port is appended.
            vid, pid = dev.get("idVendor", 0) or 0, dev.get("idProduct", 0) or 0
            seriell = (dev.get("USB Serial Number") or dev.get("kUSBSerialNumberString") or "").strip()
            schluessel = f"usb:{vid:04x}:{pid:04x}" + (f":{seriell}" if seriell else "")
            if any(x.schluessel == schluessel for x in ergebnis) and isinstance(ort, int):
                schluessel += f"@{ort:08x}"
            lw = Laufwerk(schluessel, name, None, 0, ufi)
            if medien:
                m = medien[0]
                lw.geraet = "/dev/r" + m["BSD Name"]
                lw.groesse = int(m.get("Size", 0))
                info = _mac_diskutil_info(m["BSD Name"])
                lw.einhaengepunkt = info.get("MountPoint", "") or ""
                lw.volumename = info.get("VolumeName", "") or ""
            if not any(x.schluessel == lw.schluessel for x in ergebnis):
                ergebnis.append(lw)
    return ergebnis


class _FdZugriff(Zugriff):
    """DE: Zugriff über einen Dateideskriptor (macOS/Linux).
    EN: Access via a file descriptor (macOS/Linux)."""

    def __init__(self, fd: int, groesse: int, ausgerichtet: bool = False):
        self.fd = fd
        self.groesse = groesse
        self.ausgerichtet = ausgerichtet
        self._puffer = None

    def lesen(self, versatz: int, laenge: int) -> bytes:
        if versatz % SEKTORGROESSE or laenge % SEKTORGROESSE or versatz + laenge > self.groesse:
            raise OSError(22, "Ungültiger Zugriff / invalid access")
        if self.ausgerichtet:
            # DE: O_DIRECT braucht seitenausgerichteten Puffer (mmap).
            # EN: O_DIRECT needs a page-aligned buffer (mmap).
            import mmap
            if self._puffer is None or len(self._puffer) < laenge:
                self._puffer = mmap.mmap(-1, max(laenge, mmap.PAGESIZE))
            n = os.preadv(self.fd, [memoryview(self._puffer)[:laenge]], versatz)
            daten = bytes(self._puffer[:n])
        else:
            daten = os.pread(self.fd, laenge, versatz)
        if len(daten) != laenge:
            raise OSError(5, f"Kurze Lesung / short read ({len(daten)}/{laenge})")
        return daten

    def schliessen(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


def _mac_authopen(pfad: str) -> int:
    """
    DE: Öffnet ein Gerät über Apples /usr/libexec/authopen (Admin-Abfrage des
        Systems) NUR LESEND und übernimmt den Dateideskriptor über einen
        Unix-Socket (SCM_RIGHTS). Das Programm selbst läuft nie als root.
    EN: Opens a device through Apple's /usr/libexec/authopen (system admin
        prompt) READ-ONLY and receives the file descriptor over a Unix
        socket (SCM_RIGHTS). The program itself never runs as root.
    """
    import socket
    eltern, kind = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        # DE: Ohne "-w"/"-o" öffnet authopen mit O_RDONLY.
        # EN: Without "-w"/"-o" authopen opens with O_RDONLY.
        proc = subprocess.Popen(["/usr/libexec/authopen", "-stdoutpipe", pfad],
                                stdout=kind.fileno(), stderr=subprocess.PIPE)
        kind.close()
        _, fds, _, _ = socket.recv_fds(eltern, 16, 1)
        _, fehler = proc.communicate(timeout=600)
        if not fds:
            raise KeineBerechtigung(
                "Admin-Abfrage abgelehnt oder fehlgeschlagen / admin prompt declined or failed"
                + (f": {fehler.decode(errors='replace').strip()}" if fehler else ""))
        for extra in fds[1:]:
            os.close(extra)
        return fds[0]
    finally:
        eltern.close()


def _mac_oeffnen(lw: Laufwerk) -> Zugriff:
    import fcntl
    import struct
    pfad = lw.geraet or ""
    # DE: Nur ganze Geräte /dev/rdiskN, die die Erkennung als Diskette
    #     gefunden hat. EN: Only whole devices /dev/rdiskN found by detection.
    if not re.fullmatch(r"/dev/rdisk\d+", pfad):
        raise KeinDiskettenlaufwerk(f"Unerwarteter Gerätepfad / unexpected device path: {pfad}")
    groesse_pruefen(lw.groesse)
    try:
        fd = os.open(pfad, os.O_RDONLY)
    except PermissionError:
        fd = _mac_authopen(pfad)
    try:
        bs = struct.unpack("I", fcntl.ioctl(fd, _DKIOCGETBLOCKSIZE, b"\0" * 4))[0]
        bc = struct.unpack("Q", fcntl.ioctl(fd, _DKIOCGETBLOCKCOUNT, b"\0" * 8))[0]
        # DE: Doppelte Prüfung am offenen Gerät selbst.
        # EN: Second check on the opened device itself.
        if bs != SEKTORGROESSE:
            raise KeinDiskettenlaufwerk(f"Blockgröße / block size {bs}")
        groesse_pruefen(bs * bc)
        fcntl.fcntl(fd, _F_NOCACHE, 1)
    except BaseException:
        os.close(fd)
        raise
    return _FdZugriff(fd, bs * bc)


# =====================================================================
# DE: Linux
# EN: Linux
# =====================================================================

def _linux_entdecken() -> list[Laufwerk]:
    ergebnis = []
    basis = "/sys/block"
    try:
        namen = sorted(os.listdir(basis))
    except OSError:
        return []
    for n in namen:
        if not (n.startswith("fd") or n.startswith("sd")):
            continue
        try:
            with open(f"{basis}/{n}/size") as f:
                groesse = int(f.read().strip()) * 512
            wechselbar = open(f"{basis}/{n}/removable").read().strip() == "1"
        except OSError:
            continue
        if n.startswith("sd") and (not wechselbar or groesse not in FORMATE):
            continue
        modell = ""
        for d in ("device/vendor", "device/model"):
            try:
                modell += open(f"{basis}/{n}/{d}").read().strip() + " "
            except OSError:
                pass
        lw = Laufwerk(f"linux:{n}", (modell.strip() or n), f"/dev/{n}", groesse, n.startswith("sd"))
        ergebnis.append(lw)
    return ergebnis


def _linux_oeffnen(lw: Laufwerk) -> Zugriff:
    pfad = lw.geraet or ""
    if not re.fullmatch(r"/dev/(fd\d+|sd[a-z]+)", pfad):
        raise KeinDiskettenlaufwerk(f"Unerwarteter Gerätepfad / unexpected device path: {pfad}")
    groesse_pruefen(lw.groesse)
    flags = os.O_RDONLY | getattr(os, "O_DIRECT", 0)
    try:
        fd = os.open(pfad, flags)
    except PermissionError as e:
        raise KeineBerechtigung(
            f"Keine Leserechte auf {pfad} (Gruppe 'disk'/'floppy' oder root nötig) / "
            f"no read permission on {pfad} (group 'disk'/'floppy' or root needed)") from e
    groesse = os.lseek(fd, 0, os.SEEK_END)
    try:
        groesse_pruefen(groesse)
    except BaseException:
        os.close(fd)
        raise
    return _FdZugriff(fd, groesse, ausgerichtet=bool(getattr(os, "O_DIRECT", 0)))


# =====================================================================
# DE: Windows (vorbereitet; Build und Test in einer Windows-Umgebung)
# EN: Windows (prepared; build and test in a Windows environment)
# =====================================================================

def _win_api():
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                    wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                    wintypes.LPVOID]
    k32.ReadFile.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                             ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    k32.SetFilePointerEx.argtypes = [wintypes.HANDLE, ctypes.c_longlong,
                                     ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD]
    k32.VirtualAlloc.restype = ctypes.c_void_p
    k32.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
    k32.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    return ctypes, wintypes, k32


_GENERIC_READ = 0x80000000
_FILE_SHARE_RW = 0x1 | 0x2
_OPEN_EXISTING = 3
_FILE_FLAG_NO_BUFFERING = 0x20000000
_IOCTL_DISK_GET_DRIVE_GEOMETRY = 0x00070000
_INVALID_HANDLE = -1 & (2 ** (8 * 8) - 1)


def _win_geometrie(buchstabe: str, zugriff: int = 0):
    ctypes, wintypes, k32 = _win_api()

    class DISK_GEOMETRY(ctypes.Structure):
        _fields_ = [("Cylinders", ctypes.c_longlong), ("MediaType", wintypes.DWORD),
                    ("TracksPerCylinder", wintypes.DWORD), ("SectorsPerTrack", wintypes.DWORD),
                    ("BytesPerSector", wintypes.DWORD)]

    h = k32.CreateFileW(f"\\\\.\\{buchstabe}:", zugriff, _FILE_SHARE_RW, None, _OPEN_EXISTING, 0, None)
    if h in (None, _INVALID_HANDLE) or h == wintypes.HANDLE(-1).value:
        return None
    try:
        g = DISK_GEOMETRY()
        n = wintypes.DWORD()
        if not k32.DeviceIoControl(h, _IOCTL_DISK_GET_DRIVE_GEOMETRY, None, 0, ctypes.byref(g),
                                   ctypes.sizeof(g), ctypes.byref(n), None):
            return None
        return (g.Cylinders * g.TracksPerCylinder * g.SectorsPerTrack * g.BytesPerSector,
                g.BytesPerSector, g.MediaType)
    finally:
        k32.CloseHandle(h)


def _win_entdecken() -> list[Laufwerk]:
    ctypes, wintypes, k32 = _win_api()
    ergebnis = []
    for b in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if k32.GetDriveTypeW(f"{b}:\\") != 2:   # DRIVE_REMOVABLE
            continue
        geo = _win_geometrie(b)
        # DE: Medientypen 1..25 = Diskettenformate (F5_*/F3_*), 0 = unbekannt.
        # EN: media types 1..25 = floppy formats (F5_*/F3_*), 0 = unknown.
        if geo is None:
            if b in "AB":
                ergebnis.append(Laufwerk(f"win:{b}", f"Laufwerk/Drive {b}:", None, 0, True))
            continue
        groesse, bps, medientyp = geo
        if not (1 <= medientyp <= 25 or groesse in FORMATE):
            continue
        ergebnis.append(Laufwerk(f"win:{b}", f"Laufwerk/Drive {b}:", f"\\\\.\\{b}:", groesse,
                                 1 <= medientyp <= 25, f"{b}:\\", ""))
    return ergebnis


class _WinZugriff(Zugriff):
    def __init__(self, pfad: str, groesse: int):
        ctypes, wintypes, k32 = _win_api()
        self._ct, self._wt, self._k = ctypes, wintypes, k32
        h = k32.CreateFileW(pfad, _GENERIC_READ, _FILE_SHARE_RW, None, _OPEN_EXISTING,
                            _FILE_FLAG_NO_BUFFERING, None)
        if h in (None, wintypes.HANDLE(-1).value):
            err = ctypes.get_last_error()
            if err == 5:
                raise KeineBerechtigung("Zugriff verweigert – als Administrator starten / "
                                        "access denied – run as administrator")
            raise OSError(err, f"CreateFile {pfad}")
        self.h = h
        self.groesse = groesse
        self._groesse_puffer = 64 * 1024
        self._puffer = k32.VirtualAlloc(None, self._groesse_puffer, 0x3000, 0x04)

    def lesen(self, versatz: int, laenge: int) -> bytes:
        ct, wt, k = self._ct, self._wt, self._k
        if versatz % SEKTORGROESSE or laenge % SEKTORGROESSE or versatz + laenge > self.groesse \
                or laenge > self._groesse_puffer:
            raise OSError(22, "Ungültiger Zugriff / invalid access")
        if not k.SetFilePointerEx(self.h, versatz, None, 0):
            raise OSError(ct.get_last_error(), "SetFilePointerEx")
        n = wt.DWORD()
        if not k.ReadFile(self.h, self._puffer, laenge, ct.byref(n), None):
            raise OSError(ct.get_last_error(), "ReadFile")
        if n.value != laenge:
            raise OSError(5, f"Kurze Lesung / short read ({n.value}/{laenge})")
        return ct.string_at(self._puffer, laenge)

    def schliessen(self) -> None:
        if getattr(self, "h", None):
            self._k.CloseHandle(self.h)
            self._k.VirtualFree(self._puffer, 0, 0x8000)
            self.h = None


def _win_oeffnen(lw: Laufwerk) -> Zugriff:
    pfad = lw.geraet or ""
    m = re.fullmatch(r"\\\\\.\\([A-Z]):", pfad)
    if not m:
        raise KeinDiskettenlaufwerk(f"Unerwarteter Gerätepfad / unexpected device path: {pfad}")
    geo = _win_geometrie(m.group(1))
    if geo is None:
        raise KeinDiskettenlaufwerk("Keine Geometrie / no geometry")
    groesse_pruefen(geo[0])
    return _WinZugriff(pfad, geo[0])


# =====================================================================
# DE: Öffentliche Schnittstelle
# EN: Public interface
# =====================================================================

def vmware_usb_aktiv() -> bool:
    """
    DE: Läuft VMware Fusions USB-Arbitrator? Er kann den Medienwechsel bei
        USB-Diskettenlaufwerken stören (Praxis 25.12.2026: Diskette NACH dem
        Anstecken eingelegt -> Laufwerk hängt ständig ein/aus). Abhilfe:
        Diskette zuerst einlegen, dann anstecken und in Fusion „Mac“ wählen.
    EN: Is VMware Fusion's USB arbitrator running? It can disturb media
        changes on USB floppy drives (field test 2026-12-25: floppy inserted
        AFTER plugging in -> drive keeps mounting/unmounting). Remedy: insert
        the floppy first, then plug in and choose "Mac" in Fusion.
    """
    if sys.platform != "darwin":
        return False
    try:
        r = subprocess.run(["/usr/bin/pgrep", "-x", "vmware-usbarbitrator"],
                           capture_output=True, timeout=5)
        return r.returncode == 0
    except Exception:
        return False


def entdecken() -> list[Laufwerk]:
    """DE: Alle Diskettenlaufwerke (mit und ohne Medium).
    EN: All floppy drives (with and without media)."""
    try:
        if sys.platform == "darwin":
            return _mac_entdecken()
        if sys.platform.startswith("linux"):
            return _linux_entdecken()
        if sys.platform == "win32":
            return _win_entdecken()
    except Exception:
        return []
    return []


def oeffnen(lw: Laufwerk) -> Zugriff:
    """DE: Diskette nur lesend öffnen (mit allen Sicherheitsprüfungen).
    EN: Open the floppy read-only (with all safety checks)."""
    if isinstance(lw, SimLaufwerk):
        return lw.zugriff
    if sys.platform == "darwin":
        return _mac_oeffnen(lw)
    if sys.platform.startswith("linux"):
        return _linux_oeffnen(lw)
    if sys.platform == "win32":
        return _win_oeffnen(lw)
    raise KeinDiskettenlaufwerk("Nicht unterstütztes System / unsupported OS")
