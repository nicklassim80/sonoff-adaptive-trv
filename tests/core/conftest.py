"""Make the pure core importable as top-level package `core` without loading Home Assistant."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "custom_components" / "trv_crack_point"))
