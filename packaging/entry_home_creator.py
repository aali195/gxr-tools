"""PyInstaller entry point for gxr-home-creator.

Double-clicking the windowed build opens the creator UI. When arguments are
present they go to the CLI, so the same entry can power the console build.
"""

from __future__ import annotations

import sys

from gxr_tools.home_creator.cli.app import main

if __name__ == "__main__":
    main(sys.argv[1:] or ["ui"])
