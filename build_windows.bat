@echo off
REM DE: Baut Diskettenretter.exe (eine Datei, dist\Diskettenretter.exe) unter Windows.
REM     Rohzugriff auf \\.\A: braucht Administratorrechte -- die exe fordert sie
REM     per Manifest an (--uac-admin).
REM EN: Builds Diskettenretter.exe (single file, dist\Diskettenretter.exe) on Windows.
REM     Raw access to \\.\A: needs administrator rights -- the exe requests
REM     them via manifest (--uac-admin).
setlocal
cd /d "%~dp0"
if not exist .venv_win\Scripts\python.exe py -3 -m venv .venv_win
set PY=%~dp0.venv_win\Scripts\python.exe
"%PY%" -m pip install -q -r requirements.txt pyinstaller==6.22.2 || goto :fehler
"%PY%" werkzeuge\symbol_erzeugen.py || goto :fehler
REM DE: Versionsressource (Eigenschaften > Details) aus info.py erzeugen.
REM EN: Generate the version resource (Properties > Details) from info.py.
REM DE: --specpath build: die Spec landet in build\ und ueberschreibt nicht Diskettenretter.spec.
REM EN: --specpath build: the spec goes to build\ and does not overwrite Diskettenretter.spec.
"%PY%" werkzeuge\versionsdatei_erzeugen.py build\versionsinfo_windows.txt || goto :fehler
"%PY%" -m PyInstaller --noconfirm --onefile --windowed --uac-admin --name Diskettenretter --icon "%~dp0diskettenretter\bilder\symbol.ico" --version-file "%~dp0build\versionsinfo_windows.txt" --add-data "%~dp0diskettenretter\bilder;diskettenretter\bilder" --specpath build "%~dp0Diskettenretter.py" || goto :fehler
echo Fertig / done: dist\Diskettenretter.exe
goto :eof
:fehler
echo FEHLER / ERROR
exit /b 1
