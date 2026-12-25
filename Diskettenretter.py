"""
DE: Startskript (auch Einstieg für PyInstaller). EN: Launcher (also PyInstaller entry).
"""
import sys

from diskettenretter.main import main

if __name__ == "__main__":
    sys.exit(main())
