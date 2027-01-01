"""SONiC edge tests use documentation fixtures, not a live switch."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "deploy" / "sonic-edge"))
FIXTURES = Path(__file__).parent / "fixtures"
