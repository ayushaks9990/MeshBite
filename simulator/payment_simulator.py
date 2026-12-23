"""Exercise all three simulated gateway paths, including retries."""

import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).resolve().parents[1] / "tests" / "live.py"), run_name="__main__")
