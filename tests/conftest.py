import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in ("generator", "loader", "semantic", "ci"):
    sys.path.insert(0, str(ROOT / folder))
