"""Check a pair of disposable simulator builds and compare the recovery frames."""
import argparse
import contextlib
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

from PIL import Image, ImageChops, ImageOps


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def requested(attempt):
    # Nominal RGBA8 texels requested at each mip level. The drawing buffer,
    # implementation padding, transient uploads and driver storage are unknown.
    assert all(t["rgba8"] for t in attempt["textures"])
    return sum(4 * max(1, t["width"] >> level) * max(1, t["height"] >> level)
               for t in attempt["textures"] for level in range(t["levels"]))


def still(file, reference, status, finish):
    first, second = [ImageOps.exif_transpose(Image.open(path)) for path in (reference, file)]
    assert first.mode == second.mode == "RGB" and first.size == second.size
    for key in ("srgb", "icc_profile"):
        assert first.info.get(key) == second.info.get(key)
    assert (first.width > first.height) == (finish == "Clear")
    bounds = ImageChops.difference(first, second).getbbox()
    if bounds:
        assert bounds[2] <= first.width // 2 and bounds[3] <= status, (file, bounds)
    return dict(size=first.size, sha256=digest(file), changedBounds=bounds)


def inspect(previous, current, verify, phone_loss=None):
    device = json.loads((previous / "device.json").read_bytes())
    assert device == json.loads((current / "device.json").read_bytes())
    runs = {}
    for name in ("Baseline", "Memory", "RejectedCopy", "LostContext"):
        baseline = name == "Baseline"
        fault = "Memory" if baseline else name
        folder = previous if baseline else current
        if name == "LostContext" and phone_loss and "iPhone" in device["type"]:
            # A repeated launch cannot silently replace a failed result.
            failed = current / "lostcontext.json"
            trace = json.loads(failed.read_bytes())
            try:
                with contextlib.redirect_stdout(sys.stderr):
                    verify(trace, fault)
            except AssertionError as error:
                assert "No live Frosted glass" in str(error)
            else:
                raise AssertionError("Use the original capture when it passed")
            assert not trace["pixels"] and not any(f["live"] for f in trace["frames"])
            runs["FirstLostContextFailure"] = dict(traceSha256=digest(failed), domFrames=len(trace["frames"]),
                                                   graphics=trace["graphics"], memory=trace["memory"],
                                                   pixels=trace["pixels"], sizes=trace["sizes"],
                                                   finalFrame=trace["frames"][-1])
            folder = phone_loss
            assert device == json.loads((folder / "device.json").read_bytes())
        file = folder / (fault.lower() + ".json")
        trace = json.loads(file.read_bytes())
        with contextlib.redirect_stdout(sys.stderr):
            verify(trace, fault, baseline=baseline)
        first, retry = trace["memory"]
        scale = trace["displayScale"]
        if baseline:
            settings = (trace["agent"], scale, retry["viewport"])
        assert settings == (trace["agent"], scale, retry["viewport"])
        frames = trace["frames"]
        landscape = next(s for s in trace["sizes"] if s["width"] > s["height"]
                         and [s["width"], s["height"]] == [s["artWidth"], s["artHeight"]] == s["viewport"])
        live = [f for f in frames if f["live"] and f["renderer"] == "WebGL 2"]
        runs[name] = dict(traceSha256=digest(file), scale=scale, domFrames=len(frames),
                          liveSeekFrames=sum(f["thumbLive"] for f in live),
                          liveTabFrames=sum(f["tabLive"] for f in live),
                          landscape=landscape["viewport"], finalSeek=frames[-1]["value"],
                          renderer=frames[-1]["renderer"], first=first, retry=retry,
                          requestedRetryBytes=requested(retry), graphics=trace["graphics"],
                          pixels=trace["pixels"])
        if folder == phone_loss:
            runs[name]["isolatedReplay"] = True
        for finish in ("Frosted", "Clear"):
            status = 24 if "iPad" in device["type"] else (47 if finish == "Frosted" else 0)
            runs[name][finish] = still(folder / f"{fault}{finish}.png",
                                       previous / f"Memory{finish}.png", status * scale, finish)
    width, height = settings[2]
    saved = runs["Baseline"]["requestedRetryBytes"] - runs["Memory"]["requestedRetryBytes"]
    assert saved == 4 * width * height
    return dict(**device, savedRetryBytes=saved, runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--phone-loss", type=Path, help="also report an isolated iPhone --loss replay after an opaque first result")
    args = parser.parse_args()
    previous, current = args.previous, args.current
    path = Path(__file__).resolve().parents[5] / "reference/Orbit/WebKit/replay.py"
    verify = runpy.run_path(str(path))["verify_recovery"]
    assert digest(previous / "memory.js") == digest(current / "memory.js")
    result = dict(baselineHtml=digest(previous / "Orbit.html"), candidateHtml=digest(current / "Orbit.html"),
                  probe=digest(current / "memory.js"), devices=[])
    for family in ("iPhone", "iPad"):
        folder = Path("memory-captures") / family
        result["devices"].append(inspect(previous / folder, current / folder, verify, args.phone_loss))
    print(json.dumps(result, indent=2))
