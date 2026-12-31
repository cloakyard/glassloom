"""Regrade the icon and text on Glassloom buttons while foreground sampling is delayed."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import runpy

import numpy as np
from PIL import Image

contrast = runpy.run_path(str(Path(__file__).with_name("verify-luminance-split.py")))["contrast"]
ROOT = Path(__file__).resolve().parents[1] / "evidence/verification/luminance-split/photos"
PHOTOS = ("coffee", "camera", "rocket", "chelsea")
MATERIALS = ("Clear", "Regular", "Frosted")
STEMS = ["webgpu-light", "webgpu-dark", "webgl2-light", "webgl2-dark"]
# Each 384 x 160 cell is centered on a 2x button with a 16 CSS px
# magnifier, a 6 px gap and the label. Keep an extra margin on all sides.
WIDTH, HEIGHT = 152, 48


def pack(before, after, folder, *, stable=False):
    atlas = {}

    def crop(path):
        with Image.open(path) as frame:
            assert frame.size == (1152, 160)
            pixels = np.asarray(frame.convert("RGB"))
        cells = pixels.reshape(160, 3, 384, 3).transpose(1, 0, 2, 3)
        return [atlas.setdefault(cell[56:104, 116:268].tobytes(), len(atlas)) for cell in cells]

    records = {}
    for name, source in (("before", before), ("after", after)):
        record = json.loads((source / "capture.json").read_text())
        records[name] = record
        for run in record["runs"]:
            stem = run["stem"]
            run["mask"] = crop(source / f"{stem}-mask.png")
            run["reverse"] = crop(source / f"{stem}-reverse.png")
            for pose in run["poses"]:
                for stage in ("preview", "settled"):
                    for suffix in ("", "-under"):
                        filename = f'{stem}-{pose["id"]}-{stage}{suffix}.png'
                        path = source / filename
                        if name == "after" and (stable or stage == "settled"):
                            assert path.read_bytes() == (before / filename).read_bytes(), filename
                        pose[stage + suffix + "-pixels"] = crop(path)
    folder.mkdir(exist_ok=True, parents=True)
    Image.frombytes("RGB", (WIDTH, HEIGHT * len(atlas)), b"".join(atlas)).save(folder / "pixels.png")
    (folder / "captures.json").write_text(json.dumps(records, separators=(",", ":"))+"\n")


def grade(folder, *, stable=False):
    records = json.loads((folder / "captures.json").read_text())
    with Image.open(folder / "pixels.png") as im:
        assert im.width == WIDTH and im.height % HEIGHT == 0
        cells = np.asarray(im).reshape(-1, HEIGHT, WIDTH, 3)
    rows = defaultdict(list)
    for name in ("before", "after"):
        record = records[name]
        assert [run["stem"] for run in record["runs"]] == STEMS
        for j, run in enumerate(record["runs"]):
            original = records["before"]["runs"][j]
            assert "SwiftShader" in run["adapter"]
            assert run["stem"] == run["backend"].lower().replace(" ", "") + "-" + run["theme"]
            assert run["mask"] == original["mask"] and run["reverse"] == original["reverse"]
            core = (cells[run["mask"]] == 255).all(axis=3) & (cells[run["reverse"]] == 0).all(axis=3)
            assert len(run["poses"]) == len(PHOTOS) * 6
            for p, pose in enumerate(run["poses"]):
                prior = original["poses"][p]
                assert (pose["id"], pose["photo"], pose["step"]) == (p, PHOTOS[p//6], p % 6)
                if stable:
                    assert pose == prior, (run["stem"], p)
                else:
                    for key in ("settled", "settled-pixels", "settled-under-pixels"):
                        assert pose[key] == prior[key], (run["stem"], p, key)
                for stage in ("preview", "settled"):
                    if stage == "settled" and name == "before":
                        continue
                    state = name if stage == "preview" else "settled"
                    for i, (material, label) in enumerate(zip(MATERIALS, pose[stage], strict=True)):
                        assert label["live"] and label["tone"] == prior["settled"][i]["tone"]
                        assert label["bounds"] == prior["settled"][i]["bounds"]
                        x, y, w, h = label["bounds"]
                        assert abs(x+w/2-(192*i+96)) < 1 and y == 31 and h == 18
                        # Split through the middle of the six-point gap.
                        cut = round((x-192*i+16+3)*2)-116
                        mask = core[i]
                        assert not mask[:, cut-2:cut+2].any()
                        ink = cells[pose[stage+"-pixels"][i]]
                        under = cells[pose[stage+"-under-pixels"][i]]
                        unpainted = (cells[run["mask"][i]] == 0).all(axis=2)
                        assert np.array_equal(ink[unpainted], under[unpainted])
                        row = dict(backed=int(bool(label["backing"])),
                                   temporary=int(bool(label["backing"]) and not pose["settled"][i]["backing"]))
                        for kind, part in (("icon", slice(None, cut)), ("text", slice(cut, None))):
                            keep = mask[:, part]
                            assert keep.sum() > 100
                            values = contrast(ink[:, part][keep], under[:, part][keep], label)
                            row[kind] = values
                        rows[state, material].append(row)
    result = {}
    for (stage, material), samples in rows.items():
        item = {"labels": len(samples), "backed": sum(s["backed"] for s in samples),
                "temporary": sum(s["temporary"] for s in samples)}
        for kind in ("icon", "text"):
            values = np.concatenate([s[kind] for s in samples])
            if stable or stage != "before":
                assert values.min() >= 4.5, (stage, material, kind, values.min())
            item[kind] = dict(core=values.size, below=int((values < 4.5).sum()),
                              minimum=round(float(values.min()), 4))
        result.setdefault(stage, {})[material] = item
    if not stable:
        assert result["before"]["Clear"]["text"]["below"] > 0
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--check-recorded", action="store_true")
    source.add_argument("--compare", type=Path, nargs=2, metavar=("BEFORE", "AFTER"))
    parser.add_argument("--stable", action="store_true",
                        help="require two passing builds with identical preview and settled pixels")
    parser.add_argument("--folder", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.compare:
        if args.folder.resolve() == ROOT.resolve():
            parser.error("Write new captures to a separate --folder")
        pack(*args.compare, args.folder, stable=args.stable)
    result = grade(args.folder, stable=args.stable)
    path = args.folder / "results.json"
    if args.check_recorded:
        assert result == json.loads(path.read_text())
    else:
        path.write_text(json.dumps(result, indent=2)+"\n")
    print(result)
