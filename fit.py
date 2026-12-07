"""Build the reduced local sprite kit from art/."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from src.reduce import fit

if __name__ == "__main__":
    fit(Path(__file__).resolve().parent)
