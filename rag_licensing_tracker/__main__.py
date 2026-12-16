"""Module entrypoint for `python -m rag_licensing_tracker`."""

import sys

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
