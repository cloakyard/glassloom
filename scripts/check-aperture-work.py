#!/usr/bin/env python3
"""Regrade paired WebGL command counts. No device, browser or video required."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "evidence/verification/scene-work"
scene = runpy.run_path(str(ROOT / "scripts/check-aperture-pair.py"))
MODELS = ["iPhone-17", "iPad-A16"]
ORDER = ["Previous", "Web", "Web", "Previous"]


def capture(folder):
    report = {}
    for key, name in [("before", "Previous"), ("after", "Aperture")]:
        report[key] = sha256((folder / f"{name}.html").read_bytes()).hexdigest()
    runs = report["runs"] = []
    for i, build in enumerate(ORDER):
        case = folder / f"{i}-{build}"
        runs.append(dict(ax=scene["axes"](case), contact=json.loads((case / "contact.json").read_bytes()),
                         page=json.loads((case / "scene.web").read_bytes())))
    return report


def check(ok, message):
    if not ok:
        raise ValueError(message)


def grade(report, model):
    pad = model == MODELS[1]
    check(report["before"] != report["after"] and all(re.fullmatch(r"[a-f0-9]{64}", report[k])
          for k in ["before", "after"]), "Expected distinct HTML builds")
    totals = {}
    # Archived pairs compare copy tile sizes or opaque vs overlay.
    # With two overlays, measure the photo upload separately from blits.
    first = report["runs"][0]["page"]["work"]
    overlay_pair = "overlay" in first
    repairs = first.get("overlay") is True
    for trial, build in zip(report["runs"], ORDER, strict=True):
        scene["contact_path"](trial, pad, True)
        page = trial["page"]
        scene["validate_web"](page, trial["ax"], pad)
        check(trial["ax"] == report["runs"][0]["ax"], "Accessible targets changed")
        work = page["work"]
        overlay = repairs or (overlay_pair and build == "Web")
        if overlay_pair:
            check(work["overlay"] is overlay, "Mismatched overlay modes")
        w, h, scale = page["viewport"]
        check(work["previous"] is (build == "Previous") and work["size"] == [w*scale,h*scale],
              "Wrong trial or render scale")
        frames = work["frames"]
        start, end = (page["events"][i][1] for i in [0,-1])
        check(start <= work["start"] < start+150 and 0 <= frames[0][0]-start < 200 and
              0 < frames[-1][0]-end < 750, "Wrong submission window")
        last = -1
        for row in frames:
            check(len(row) in ((7, 9) if overlay_pair else (6,)) and all(type(v) is int for v in row),
                  "Invalid counters")
            stamp, draws, copies, pixels, filters, uploads, blits = row[:7] if overlay_pair else [*row, 0]
            if repairs:
                area, calls = row[7:]
                check(0 < calls <= min(4, uploads) and 0 < area <= w*h*scale**2, "Invalid photo repair")
            if overlay:
                check(copies == 0 and 0 < blits <= pixels <= blits*w*h*scale**2, "Invalid blit area")
            else:
                side = 512 if overlay_pair or build == "Web" else 128
                check(blits == 0 and 0 < copies <= pixels <= copies*side**2, "Invalid copy area")
            check(stamp > last and 0 < filters <= draws-copies and 0 < uploads <= draws, "Invalid WebGL work")
            last = stamp
        sweep = [f for f in frames if start+325 <= f[0] < start+625]
        check(len(sweep) >= 3, "Missing sweep")
        counts = dict(steps=len(frames), sweep=len(sweep), events=len(page["events"]),
                      draws=median(f[1] for f in frames), copies=median(f[2] for f in frames),
                      pixels=round(mean(f[3] for f in frames)))
        if overlay_pair:
            counts["blits"] = median(f[6] for f in frames)
        if repairs:
            crossings = work["crossings"]
            check([c[0] for c in crossings] == [1,2,1], "Missing tab crossing or reversal")
            for slot, stamp, received, draw in crossings:
                x, _, width, _ = page["before"][0]["targets"][slot]
                check(start <= stamp <= received <= draw <= end and
                      any(e[0] == "pointermove" and e[1] == stamp and x <= e[2] < x+width for e in page["events"]),
                      "Unmatched crossing or first draw")
            counts.update(photoPixels=round(mean(f[7] for f in frames)),
                          uploads=median(f[8] for f in frames),
                          dispatchToDrawMs=[draw-received for _,_,received,draw in crossings])
        totals.setdefault(build, []).append(counts)
        print(model, build, counts)
    before, after = totals.values()
    for a,b in zip(before, reversed(after), strict=True):
        check(abs(b["pixels"]/a["pixels"]-1)<.05, "Different transfer area")
        if repairs:
            check(b["draws"] == a["draws"] and b["blits"] == a["blits"], "Different composition work")
            check(b["photoPixels"] <= a["photoPixels"]/2, "Photo repair exceeds half the old upload")
            continue
        check(b["copies"] <= a["copies"]/2 and b["draws"] < a["draws"], "Copy regression")
        if overlay_pair:
            check(b["blits"] < a["copies"], "Transfer count regression")
    return "repairs" if repairs else "overlay" if overlay_pair else "tiles"


def grade_tiles(path):
    data = json.loads(path.read_bytes())
    check(re.fullmatch(r"glassloom-[a-f0-9]{16}", data["build"]), "Invalid module")
    engines = data["engines"]
    for item, engine, device in zip(engines, ["chromium", "webkit", "chromium"],
                                    ["ANGLE Metal", "Apple GPU", "SwiftShader"], strict=True):
        check(item["engine"] == engine and device in item["renderer"], "Missing device")
    cases = [(alpha, width, height, side, phase)
             for alpha in [False, True] for width, height, side in [(1025,2051,512), (793,673,256), (259,131,128)]
             for phase in ["tiny","strip","wide","cached","resize","clipped","single","resume"]]
    total = before = after = 0
    for row, (alpha, width, height, side, phase) in zip(data["rows"], cases, strict=True):
        if phase in ["resize", "clipped", "single", "resume"]:
            width -= 1
        if phase in ["tiny", "strip"]:
            side = 128
        if phase == "single":
            side = 0
        check((row["alpha"],row["w"],row["h"],row["phase"],row["side"],row["matched"]) ==
              (alpha,width,height,phase,side,width*height), "Unexpected tile or frame")
        a,b,count = row["before"],row["after"],row["copied"]
        if phase in ["cached","single"]:
            check(a == b == count == 0, "Unexpected copy")
        else:
            check(0 < count <= width*height and 0 < b <= a and (b == a) == (side == 128),
                  "Unexpected transfer count")
        total += width*height
        before += a
        after += b
    check((before, after) == (694, 216), "Tile work changed")
    print(data["build"], len(cases), "frames per renderer,", total, "matched pixels,", before, "to", after, "copies")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT)
    args = parser.parse_args()
    files = {}
    comparisons = set()
    for model in MODELS:
        dest = args.output / f"{model}.json"
        data = capture(args.capture / model) if args.capture else json.loads(dest.read_bytes())
        comparisons.add(grade(data, model))
        files[dest] = data
    check(len({(d["before"],d["after"]) for d in files.values()}) == 1, "Mismatched build pair")
    check(len(comparisons) == 1, "Mismatched comparison modes")
    if not args.capture and comparisons == {"tiles"}:
        grade_tiles(args.output / "tiles.json")
    if args.capture:
        args.output.mkdir(parents=True,exist_ok=True)
        for dest, data in files.items():
            dest.write_text(json.dumps(data, separators=(",",":"))+"\n")


if __name__ == "__main__":
    main()
