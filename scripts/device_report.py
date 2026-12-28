"""Validate a Glassloom device replay, including the package identity when supplied."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

NO_ADAPTER = "WebGPU is present, but the browser offered no compatible graphics adapter."


def require(condition, message):
    if not condition:
        raise ValueError(message)


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def check_backend(name, data, dpr):
    prefix = f"{name} "
    require("error" not in data, prefix + str(data.get("error")))
    require(positive(data["devicePixelRatio"]) and data["devicePixelRatio"] == dpr, prefix + "scale differs from the viewport")
    cases = data["cases"]
    require(len(cases) == 6, prefix + "expected six order checks")
    for case, ratio in zip(cases, ("auto", 1, 1.25, 1.5, 2, "auto"), strict=True):
        scale = min(3, dpr) if ratio == "auto" else ratio
        # Match Math.round in the actual 168 x 96 CSS pixel reversal scene.
        w, h = (math.floor(length * scale + 0.5) for length in (168, 96))
        changed = case["changed"]
        require(case["ratio"] == ratio and not isinstance(case["ratio"], bool) and
                (case["width"], case["height"]) == (w, h), prefix + "wrong scale or dimensions")
        require(type(changed) is int and 100 <= changed <= w * (h // 2),
                prefix + "invalid count of changed pixels")
    require(data["resume"] is True and data["loss"] == "Restored", prefix + "recovery incomplete")
    require(type(data["idleDraws"]) is int and data["idleDraws"] == 0, prefix + "unexpected idle work")
    times = data["readbackMs"]
    require(len(times) == 30 and all(type(t) in (float, int) and math.isfinite(t) and t >= 0 for t in times),
            prefix + "expected 30 finite readback times")
    result = {"cases": len(cases), "readbackP95Ms": sorted(times)[28], "idleDraws": 0}
    if name == "WebGPU":
        # Some browsers omit adapterInfo or the fallback flag. Preserve
        # unknowns instead of treating a missing flag as hardware evidence.
        adapter = data.get("adapter", {})
        require(isinstance(adapter, dict), prefix + "invalid adapter")
        fallback = adapter.get("isFallbackAdapter")
        require(fallback is None or isinstance(fallback, bool), prefix + "invalid fallback flag")
        result["isFallbackAdapter"] = fallback
    else:
        result["renderer"] = data.get("renderer")
    return result


def check_report(report, *, simulator=False, package=None):
    version, digest = report["version"], report["checksumListSha256"]
    require(re.fullmatch(r"glassloom-[0-9a-f]{16}", version), "invalid module ID")
    require(re.fullmatch(r"[0-9a-f]{64}", digest), "invalid checksum list digest")
    if package:
        require((package / version).is_dir() and sha256((package / "SHA256SUMS").read_bytes()).hexdigest() == digest,
                "report does not match the supplied package")
    require(report["secure"] is True, "expected a secure context")
    width, height, dpr = report["viewport"]
    require(all(positive(v) for v in (width, height, dpr)), "invalid viewport")
    require(report["opaque"]["canvasHidden"] is True and report["opaque"]["inputChanged"] is True,
            "move the opaque slider before saving the report")
    result = {"version": version, "viewport": report["viewport"], "opaqueInput": True}
    for name in ("WebGL 2", "WebGPU"):
        data = report[name]
        if simulator and name == "WebGPU" and data == {"error": NO_ADAPTER}:
            result[name] = {"untested": "no compatible simulator adapter"}
        else:
            result[name] = check_backend(name, data, dpr)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+", help="JSON report or XCTest log")
    parser.add_argument("--simulator", action="store_true", help="report the simulator's missing WebGPU adapter separately")
    parser.add_argument("--package", type=Path, help="compare the module name and SHA256SUMS digest with an extracted ZIP")
    args = parser.parse_args()
    for file in args.reports:
        try:
            text = file.read_text()
            lines = [line.removeprefix("DeviceJSON ") for line in text.splitlines() if line.startswith("DeviceJSON ")]
            require(len(lines) <= 1, "expected one replay per log")
            report = json.loads(lines[0] if lines else text)
            print(json.dumps(check_report(report, simulator=args.simulator, package=args.package)))
        except (KeyError, OSError, TypeError, ValueError, OverflowError) as error:
            parser.error(f"{file} — {error}")


if __name__ == "__main__":
    main()
