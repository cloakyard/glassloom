"""Recheck Orbit's three WKWebView launches from the archive or raw CI captures."""
import contextlib
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4] / "reference/Orbit/WebKit"))
from replay import verify, verify_pair


def check(folder):
    with contextlib.redirect_stdout(sys.stderr):
        verify_pair(folder, single_scale=True)
    counts = []
    for name in ("contact", "panel", "single"):
        trace = json.loads((folder / f"{name}.json").read_bytes())
        # A solid accessibility fallback or reduced motion is valid for
        # the player but cannot verify a moving lens in this comparison.
        for key in ("reducedMotion", "reducedTransparency", "contrast", "graphics"):
            assert not trace[key], (folder.name, name, key, trace[key])
        counts.append(len(trace["frames"]))
    print(folder.name, "passed. DOM frames with artwork, panel only and 1×", *counts)


def archived():
    results = json.loads((HERE / "results.json").read_bytes())
    with TemporaryDirectory() as temp:
        for family in ("iPhone", "iPad"):
            device, = [d for d in results["devices"] if d["type"].split(".")[-1].startswith(family)]
            folder = Path(temp) / family
            folder.mkdir()
            for name in ("contact", "panel", "single"):
                raw = gzip.decompress((HERE / family / f"{name}.json.gz").read_bytes())
                assert sha256(raw).hexdigest() == device[name]["sha256"], (family, name)
                (folder / f"{name}.json").write_bytes(raw)
            check(folder)
    # Keep the long wait independent of the two complete suites. It has
    # only the original artwork-read launch and cannot replace a trio.
    delayed = json.loads(gzip.decompress((HERE / "delayed.json.gz").read_bytes()))
    assert not any(delayed[k] for k in ("graphics", "reducedMotion", "reducedTransparency", "contrast"))
    with contextlib.redirect_stdout(sys.stderr):
        verify(delayed)
    print("Earlier iPad launch passed with SpringBoard delays.", len(delayed["frames"]), "DOM frames")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O to enable the replay assertions.")
    if len(sys.argv) == 1:
        archived()
    else:
        for folder in sys.argv[1:]:
            check(Path(folder))
