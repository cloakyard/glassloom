"""Locate panel rims, command ink and translucent parent rows in the 2× Mac tree."""
import argparse
import json
import lzma
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
TREE = runpy.run_path(str(HERE.parents[3] / "scripts/verify-menu-native-tree.py"))
STOPS = TREE["STOPS"]
# Logical point bounds on the 640 × 340 pt Quartz keyboard fixture.
PANELS = ((93, 105, 250, 270), (245, 153, 351, 246), (346, 212, 427, 294))
# Label, baseline, row start, top, and a blank strip between text and chevron.
PARENTS = (("Style", "first", 98, 158, 165, 180), ("Weight", "child", 250, 217, 304, 315))


def panel(frame, index, visible):
    """Require both horizontal rims at their exact scanlines and ink in the body."""
    left, top, right, bottom = (x * 2 for x in PANELS[index])
    crop = frame[top-1:bottom+1, left:right]
    # Positive steps going from outside to inside. Sample away from the
    # rounded ends. The bottom rim also gives an unobstructed center.
    edges = np.stack([crop[1] - crop[0], crop[-2] - crop[-1]]).mean(axis=2)
    rim = np.median(edges[:, 30:-30], axis=1)
    # Measure short, sharp horizontal transitions through command glyphs.
    # A shadow over the teal field cannot supply this stroke density.
    text = crop[19:-17, 28:78].mean(axis=2)
    ink = np.mean(abs(np.diff(text, axis=1)) > 35)
    if visible:
        assert (rim > 20).all() and ink > .03, ("panel", index, rim, ink)
        hits = np.flatnonzero(edges[1] > 18)
        assert len(hits) >= right - left - 48, ("span", index, len(hits))
        center = (hits.mean() + .5) / 2
        assert abs(center - (right-left)/4) <= .5, ("center", index, center)
    else:
        assert (rim < 5).all() and ink < .01, ("stale panel", index, rim, ink)
    return float(rim.min()), float(ink)


def parent(frame, baseline, theme, index, highlighted):
    """Recover the row's vertical span and leading edge against its own glass."""
    name, _, x, y, left, right = PARENTS[index]
    vertical = np.s_[2*y-8:2*y+56, 2*left:2*right]
    horizontal = np.s_[2*y+18:2*y+30, 2*x-8:2*x+16]
    v = np.median(frame[vertical] - baseline[vertical], axis=1)
    h = np.median(frame[horizontal] - baseline[horizontal], axis=0)
    for line, end in ((v, 56), (h, 24)):
        signed = line if theme == "dark" else -line
        # Locate both edges to one device pixel. Outside the tint allow
        # the small shadow from opening the adjacent child.
        inside = np.zeros(len(line), dtype=bool)
        inside[8:end] = highlighted
        assert (abs(line[~inside]) <= 4).all(), ("spill", name)
        assert ((signed[inside] > 8) & (signed[inside] < 30)).all(), ("tint", name)
    return np.median(v[8:56], axis=0)


# Center the contact sample on the highlighted row, clear of the curves.
# For each row the next stop retains the panel but moves the active selection.
CONTACTS = (("style", "child", 245, 170), ("weight", "grandchild", 346, 229))


def seam(frame, x, y):
    return frame[2*y-6:2*y+6, 2*x-4:2*x+4]


def transfer(active, inactive):
    # First pixel inside the panel must pick up blue when the row against
    # the outside edge is selected. A permanent stripe must fail.
    red, green, blue = np.median(active[:, 4] - inactive[:, 4], axis=0)
    assert red < -8 and green < 0 and blue > 2, ("contact", red, green, blue)


def contact(frames):
    for stage, adjacent, x, y in CONTACTS:
        active = seam(frames[stage], x, y)
        inactive = seam(frames[adjacent], x, y)
        transfer(active, inactive)
        reject(transfer, inactive, inactive)
        reject(transfer, active, active)


def compare_contacts(theme, current):
    with lzma.open(HERE / f"{theme}-before.rgb.xz") as stream:
        before = np.frombuffer(stream.read(), dtype=np.uint8).reshape(2, 2, 12, 8, 3).astype(np.int16)
    for i, (name, _, _, _) in enumerate(CONTACTS):
        def errors(pair):
            diff = abs(pair[0][i] - pair[1][i])
            return np.array([diff[:, :4].mean(), diff[:, 4:].mean(), diff.mean()])
        old, new = errors(before), errors(current)
        assert new[2] < old[2], (theme, name, old, new)
        print(name, "outside, inside, combined MAE", old.round(3), "→", new.round(3),
              "blue at first inside pixel", [float(np.median(app[i][:, 4, 2])) for app in current])


def reject(test, *args):
    try:
        test(*args)
    except AssertionError:
        return
    raise AssertionError(f"Accepted a corrupted {test.__name__} sample")


def challenge(frames, theme):
    """Reject displaced panels, bare outlines, orphan ink and displaced tints."""
    full = frames["grandchild"]
    for i, box in enumerate(PANELS):
        left, top, right, bottom = (x * 2 for x in box)
        reject(panel, frames["rest"], i, True)
        reject(panel, full, i, False)
        for axis, displacement in ((0, 1), (1, 4)):
            reject(panel, np.roll(full, displacement, axis=axis), i, True)
        for rows in (slice(top+6, bottom-6), slice(top-2, top+2)):
            damaged = full.copy()
            damaged[rows, left:right] = frames["rest"][rows, left:right]
            reject(panel, damaged, i, True)
    for i, (_, ref, x, y, _, right) in enumerate(PARENTS):
        baseline = frames[ref]
        reject(parent, baseline, baseline, theme, i, True)
        reject(parent, full, baseline, theme, i, False)
        region = np.s_[2*y-8:2*y+56, 2*x-8:2*right]
        for axis in (0, 1):
            moved = full.copy()
            moved[region] = np.roll(full[region], 1, axis=axis)
            reject(parent, moved, baseline, theme, i, True)
        solid = full.copy()
        solid[2*y:2*y+48, 2*x:2*right] = 75 if theme == "dark" else 215
        reject(parent, solid, baseline, theme, i, True)


def inspect(frames, theme):
    tints, panels = {}, []
    for name, frame in frames.items():
        count = TREE["PANELS"].get(name, 0)
        depth = TREE["DEPTH"].get(name, 0)
        for i in range(len(PANELS)):
            result = panel(frame, i, i < count)
            if i < count:
                panels.append(result)
        for i, (label, ref, _, y, _, _) in enumerate(PARENTS):
            if i >= count or (depth == i+1 and TREE["ACTIVE_Y"].get(name) == y):
                continue  # No panel, or the active blue row checked in the original report.
            highlighted = i+1 < depth
            rgb = parent(frame, frames[ref], theme, i, highlighted)
            if highlighted:
                tints[name, label] = rgb
    challenge(frames, theme)
    contact(frames)
    rim, ink = np.min(panels, axis=0)
    print(f"{len(panels)} visible, {len(STOPS)*3-len(panels)} absent, "
          f"{len(tints)} tints, minimum rim step {rim:.2f}, minimum ink {ink:.2%}")
    return tints


def verify(folder, save=None):
    # Recompute the unmodified strict comparison, including differences,
    # before testing the two complementary signals independently.
    strict = json.loads((folder / "results.json").read_text())
    for theme in ("light", "dark"):
        report = TREE["compare"](folder, theme)
        assert report == strict[theme], (theme, "strict report changed")
        assert report["typing"] == "quartz"
        print(theme, "original matching stops", report["matching_stops"], "/", len(STOPS))
        # Keep every strict difference, and fail on any selection geometry,
        # focus, command or active row mismatch.
        for stage, row in report["stages"].items():
            unexpected = set(row["differences"]) - {"ancestor highlight", "panel visibility"}
            assert not unexpected, (stage, row)
        current = []
        for app in ("swiftui", "gpui"):
            _, frames = TREE["load"](folder / theme / app, theme)
            print(app, end=" ")
            tints = inspect(frames, theme)
            current.append([seam(frames[name], x, y).copy() for name, _, x, y in CONTACTS])
            if app == "swiftui":
                reference = tints
            else:
                for key, rgb in tints.items():
                    assert max(abs(rgb - reference[key])) <= 3, (theme, key, rgb, reference[key])
                error = max(max(abs(rgb - reference[key])) for key, rgb in tints.items())
                print("largest parent change difference", error, "RGB codes")
            if save:
                # Keep every RGB pixel the strict comparison used.
                events = folder / theme / app / "events.json"
                (save / f"{theme}-{app}.json").write_bytes(events.read_bytes())
                with lzma.open(save / f"{theme}-{app}.rgb.xz", "wb", preset=3) as out:
                    for stage in STOPS:
                        out.write(frames[stage].astype("uint8").tobytes())
        compare_contacts(theme, current)
        if save:
            baseline = HERE / f"{theme}-before.rgb.xz"
            (save / baseline.name).write_bytes(baseline.read_bytes())
    if save:
        (save / "results.json").write_bytes((folder / "results.json").read_bytes())


def unpack(folder):
    for theme in ("light", "dark"):
        for app in ("swiftui", "gpui"):
            dest = folder / theme / app
            dest.mkdir(parents=True)
            events = HERE / f"{theme}-{app}.json"
            (dest / "events.json").write_bytes(events.read_bytes())
            retries = json.loads(events.read_text()).get("frameRetries", {})
            with lzma.open(HERE / f"{theme}-{app}.rgb.xz") as stream:
                for stage in STOPS:
                    pixels = stream.read(1280 * 680 * 3)
                    image = Image.frombytes("RGB", (1280, 680), pixels)
                    image.save(dest / f"{stage}.png", compress_level=1)
                    # TREE.load verified any original retry was byte for
                    # byte the previous still before allowing the archive.
                    for i in range(1, retries.get(stage, 0) + 1):
                        prior = dest / f"{STOPS[STOPS.index(stage)-1]}.png"
                        (dest / f"{stage}-unchanged-{i}.png").write_bytes(prior.read_bytes())
                assert not stream.read(1)
    (folder / "results.json").write_bytes((HERE / "results.json").read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--capture", type=Path, help="compare-menu --tree --keyboard-navigation output")
    source.add_argument("--unpack", type=Path, help="restore the saved RGB frames in a new directory")
    parser.add_argument("--save", type=Path, help="store a fresh lossless archive in an empty directory")
    args = parser.parse_args()
    if args.save:
        if not args.capture:
            parser.error("--save requires --capture")
        args.save.mkdir(parents=True)
    if args.capture:
        verify(args.capture, args.save)
    elif args.unpack:
        args.unpack.mkdir(parents=True)
        unpack(args.unpack)
        verify(args.unpack)
    else:
        with TemporaryDirectory() as tmp:
            unpack(Path(tmp))
            verify(Path(tmp))
