"""Sépare les ressources embarquées des fichiers personnels modifiables."""
import os
from pathlib import Path
import sys

RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
APP_ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else RESOURCE_ROOT
DATA_ROOT = Path(os.environ.get("BOREAL_DATA_DIR", str(APP_ROOT)))
ASSETS = RESOURCE_ROOT / "assets"
