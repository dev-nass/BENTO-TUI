"""Module entry point for `python -m bentotui`."""

from __future__ import annotations

import sys
from bentotui.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
