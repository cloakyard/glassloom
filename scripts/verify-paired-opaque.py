"""Grade app-local opacity against the recorded macOS Reduce Transparency study."""
import argparse
import json
from pathlib import Path

import numpy as np

from fixture import STRENGTHS, capsule_masks, center_y, read_rgb

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/macos/preferences/reduced"
ANCHORS = {"light": [79, 248, 243], "dark": [14, 52, 52]}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def contrast(tone, ink):
    def luminance(gray):
        v = gray/255
        return v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4
    a, b = luminance(tone), luminance(ink)
    return (max(a, b)+.05)/(min(a, b)+.05)


def measure(frame, interior, label, name):
    face = frame[interior]
    tone = int(face[0, 0])
    require(np.all(face == tone), f"{name} backdrop leak or non-neutral fill")
    text = frame[label]
    # Require substantial fully painted glyph cores, excluding antialiased edges.
    counts = {v: int(np.all(text == v, axis=2).sum()) for v in (0, 255)}
    ink = max(counts, key=counts.get)
    require(counts[ink] >= 1200 and counts[255-ink] == 0, f"{name} missing or mixed ink")
    ratio = contrast(tone, ink)
    require(ratio >= 4.5 and ratio >= contrast(tone, 255-ink), f"{name} low contrast")
    return dict(tone=tone, ink=ink, contrast=round(ratio, 3))


def grade(root):
    results = {}
    for theme, anchors in ANCHORS.items():
        directory, reference = root/theme, REFERENCE/theme
        metadata = {d: json.loads((d/"conditions.json").read_text()) for d in (directory, reference)}
        build = metadata[reference]["chart-swiftui-000.png"]["os"]

        def pixels(d, name):
            state = metadata[d][name+".png"]
            expected = dict(os=build, scale=2, applicationActive=True, mainWindow=True, keyWindow=True,
                            gpuiColorScheme=theme, increaseContrast=False, reduceMotion=False,
                            reduceTransparency=d == reference,
                            appearance="NSAppearanceName"+("DarkAqua" if theme == "dark" else "Aqua"))
            if "-swiftui-" in name:
                expected.update(swiftuiReduceTransparency=1, swiftuiContrast="standard")
            for field, value in expected.items():
                require(state.get(field) == value, f"{d}/{name} unexpected {field}")
            frame = read_rgb(d, name)
            require(frame.shape == (794, 1400, 3), f"{name} wrong window size")
            return frame

        report = {"os": build, "scenes": {}}
        for scene in ("chart", "steps"):
            bare = pixels(directory, scene+"-bare-000")
            live = pixels(directory, scene+"-live-000")
            cy = center_y(bare, live)
            require(cy == 365, f"{scene} shifted lens")
            _, masks = capsule_masks(bare, cy)
            inside = masks["interior"]
            label = np.s_[341:389, 594:806]
            # Ignore window chrome and footer controls that also react to the OS setting.
            area = np.s_[100:600, :]
            require(np.array_equal(bare[area], pixels(reference, scene+"-bare-000")[area]),
                    f"{theme} {scene} mismatched backdrop")
            for stage in ("unpaired", "restored"):
                require(np.array_equal(live, pixels(directory, f"{scene}-{stage}-000")),
                        f"{theme} {scene} changed live pixels at {stage}")
            samples, errors = [], {}
            for stop in STRENGTHS:
                name = f"{scene}-opaque-{stop:03}"
                frame = pixels(directory, name)
                sample = measure(frame, inside, label, name)
                samples.append(sample)
                require(abs(sample["tone"]-np.interp(stop, [0, 50, 100], anchors)) <= .501,
                        f"{name} incorrect opaque tone")
                if stop not in (0, 50, 100):
                    continue
                native = pixels(reference, f"{scene}-swiftui-{stop:03}")
                old = pixels(reference, f"{scene}-gpui-{stop:03}")
                if scene == "chart" and stop != 50:
                    require(np.median(native[inside]) == sample["tone"], f"{name} chart median changed")

                def scores(image):
                    return {k: round(float(np.abs(image[m]-native[m]).mean()), 3) for k, m in masks.items()}

                before, after = scores(old), scores(frame)
                require(after["interior"] <= before["interior"], f"{name} face error increased")
                require(after["rim"] < before["rim"], f"{name} rim did not improve")
                if stop == 0:
                    require(after["interior"] < before["interior"]*.2, f"{name} Clear did not improve")
                errors[str(stop)] = dict(before=before, paired=after)
            require("samples" not in report or report["samples"] == samples, "Backdrop affected opaque colors")
            report["samples"] = samples
            report["scenes"][scene] = errors
        results[theme] = report
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    results = grade(args.directory)
    path = args.directory/"results.json"
    if args.check_recorded:
        require(results == json.loads(path.read_text()), "Paired opacity results changed")
    else:
        path.write_text(json.dumps(results, indent=2)+"\n")
    for theme, row in results.items():
        print(theme, "Clear on steps", row["scenes"]["steps"]["0"],
              "minimum measured contrast", min(s["contrast"] for s in row["samples"]))
