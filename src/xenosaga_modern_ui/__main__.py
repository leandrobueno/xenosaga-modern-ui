"""Allow running the CLI via `python -m xenosaga_modern_ui`."""

import sys

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
