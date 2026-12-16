"""Backward compatible entry point for `uv run main.py` (e.g. used in shell aliases). Prefer `uv run temps`."""

import sys

from temps.cli import main

if __name__ == "__main__":
    sys.exit(main())
