"""Check lens pressure, its derivative, plate and tab geometry before timing."""
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
REVISIONS = {"before": "12deefad1", "after": "a3e29eed8"}

if __name__ == "__main__":
    driver = runpy.run_path(str(HERE.parent / "slots/measure.py"))
    driver["compare"](HERE, REVISIONS)
