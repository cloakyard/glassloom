"""Repeat the idle launch study using the current 24-lens snapshot size."""
from functools import partial
from pathlib import Path
from runpy import run_path

if __name__ == "__main__":
    study = run_path(str(Path(__file__).resolve().parents[1] / "idle-launch/check.py"))
    verify = partial(study["verify"], work=(24, 1, 552960))
    result = study["run_study"](__doc__, study["sequence"], study["capture"], verify)
    for row in result["summary"]:
        print(row)
