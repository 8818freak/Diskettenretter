# Third-party licenses / Drittanbieter-Lizenzen

**DE:** Diese Anwendung bündelt in ihren fertigen App-/exe-Builds (PyInstaller)
den Python-Interpreter und die folgenden Bibliotheken mit und verteilt sie unter
deren jeweiliger Lizenz. Die wichtigsten Punkte stehen darunter.

**EN:** This application bundles the Python interpreter and the following
libraries in its ready-made app/exe builds (PyInstaller) and redistributes them
under their respective licenses. The key points follow below.

| Component | Version | License | Project |
|---|---|---|---|
| PySide6 / Essentials / Addons | 6.11.2 | **LGPL-3.0-only** (or GPL/commercial) | https://doc.qt.io/qtforpython/ |
| shiboken6 | 6.11.2 | **LGPL-3.0-only** | https://doc.qt.io/qtforpython/ |
| Qt (bundled with PySide6) | 6.11 | **LGPL-3.0-only** (or GPL/commercial) | https://www.qt.io/ |
| Python | 3.11–3.13 | PSF License Agreement | https://www.python.org/ |
| certifi | 2026.7.22 | MPL-2.0 (Zertifikatsbündel für die Updateprüfung / CA bundle for the update check) | https://github.com/certifi/python-certifi |

Build tool (not bundled into the app): PyInstaller 6.22.2 — GPL-2.0-or-later
with a bootloader exception that permits shipping the produced binaries under
any license.

No other third-party libraries are used; everything else is the Python
standard library.

## PySide6 / shiboken6 / Qt – LGPL-3.0

**DE:** Qt for Python (PySide6), shiboken6 und die mitgelieferten
Qt-Bibliotheken stehen unter der **LGPL-3.0**. Die LGPL verlangt, daß Nutzer
die Bibliothek durch eine eigene, veränderte Fassung ersetzen können. In den
fertigen Builds liegen PySide6/Qt als eigenständige, austauschbare Shared
Libraries im App-Paket bzw. Programmordner; zusätzlich ist der komplette
Quelltext dieser Anwendung verfügbar, so daß sie sich mit einer anderen
PySide6-Fassung neu bauen läßt. Damit ist die LGPL-Pflicht erfüllt.

**EN:** Qt for Python (PySide6), shiboken6 and the bundled Qt libraries are
licensed under the **LGPL-3.0**. The LGPL requires that users be able to
replace the library with their own modified version. In the ready-made builds,
PySide6/Qt ship as separate, replaceable shared libraries inside the app bundle
or program folder; additionally the full source of this application is
available, so it can be rebuilt against a different PySide6 version. This
satisfies the LGPL requirement.

## Python – PSF License

**DE:** Der mitgelieferte Python-Interpreter samt Standardbibliothek steht
unter dem **PSF License Agreement** (Python Software Foundation). Diese Lizenz
ist mit der GPLv3 kombinierbar. Der Lizenztext liegt der Python-Installation
bzw. den gebündelten Builds bei.

**EN:** The bundled Python interpreter and standard library are licensed under
the **PSF License Agreement** (Python Software Foundation). This license is
compatible with the GPLv3. The license text is included with the Python
installation and in the bundled builds.

## PyInstaller – GPL with bootloader exception

**DE:** PyInstaller dient nur zum Bauen und wird nicht als Bibliothek in die
App übernommen; mitgeliefert wird lediglich sein Bootloader. PyInstaller steht
unter der GPL-2.0-or-later mit einer Ausnahme für den Bootloader, die das
Verteilen der erzeugten Programme unter beliebiger Lizenz erlaubt.

**EN:** PyInstaller is used only as a build tool and is not included in the
app as a library; only its bootloader is shipped. PyInstaller is licensed
under the GPL-2.0-or-later with a bootloader exception that permits
distributing the produced programs under any license.

---

**DE:** Dieses Programm selbst steht unter der **GPL-3.0** – siehe `LICENSE`.
**EN:** This program itself is licensed under the **GPL-3.0** – see `LICENSE`.
