"""Run offscreen Qt UI tests with periodic stack dumps for stuck GUI calls."""
import faulthandler
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
faulthandler.dump_traceback_later(45, repeat=True)

suite = unittest.defaultTestLoader.discover(
    str(ROOT / "tests"),
    pattern="test_ui.py",
    top_level_dir=str(ROOT),
)
result = unittest.TextTestRunner(verbosity=2).run(suite)
faulthandler.cancel_dump_traceback_later()
raise SystemExit(0 if result.wasSuccessful() else 1)
