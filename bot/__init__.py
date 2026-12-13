"""Telegram bot that builds Maven 3D v2 story shorts."""
from pathlib import Path as _Path


def _read_version():
    for candidate in (_Path(__file__).resolve().parent.parent / "VERSION",
                      _Path(__file__).resolve().parent / "VERSION"):
        try:
            return candidate.read_text(encoding="utf-8").strip()
        except Exception:
            continue
    return "unknown"


__version__ = _read_version()
