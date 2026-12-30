"""Regrade interrupted commands, import outcomes and scanner selection."""
import argparse
import json
import math
import re
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
MAC = HERE.parents[1] / "status-mac"
ENGINES = ["chromium", "firefox", "webkit"]
SIZES = {"desktop": (740, 520, 2), "phone": (402, 874, 3), "tablet": (820, 1180, 2)}
COMMON = ["active", "context", "enabled"]
OPEN = COMMON + ["label", "enabled-switch", "enabled-destroy", "toggle-veto",
                 "toggle-close", "toggle-switch", "toggle-destroy"]
TITLES = {"Scanner": "Field record", "Tablet": "Contour study", "Camera": "Delta survey"}
RGB = {"Scanner": [56, 168, 80], "Tablet": [52, 104, 208], "Camera": [200, 32, 48]}
BLUE = (0, 122, 255)
READABLE = (0, 113, 237)
WHITE = (255, 255, 255)


def read(path):
    return json.loads(path.read_text())


def swiftui():
    menu = {r["step"]: r for r in read(MAC / "menu.json")}
    skip = menu["skip"]
    assert skip["commands"] == ["Take Photo", "Scan Document", "Add Sketch"]
    assert skip["enabled"] == [False, True, False] and skip["selected"] == ["Scan Document"]
    assert skip["menu"][2:] == [129, 82] and not menu["menu"]["selected"]
    native = MAC / "motion/swiftui-menu"
    events = {e["action"]: e for e in read(native / "events.json")["events"]}
    assert events["held"]["commands"] == skip["commands"]
    assert events["skip"]["selected"] == skip["selected"] and not events["closed"]["visible"]
    # Raw ScreenCaptureKit RGB. This reference has no embedded color profile.
    shot = Image.open(native / "skip.png").convert("RGB")
    assert shot.size == (336, 200)
    assert max(shot.crop((25, 34, 144, 58)).getcolors(5000))[1] == (52, 120, 246)
    return skip


def interruptions(rows, before):
    paths = ["shortcut", "invoke", "enabled", "open"]
    assert [(r["path"], r["stage"]) for r in rows] == [
        (p, s) for p in paths for s in (OPEN if p == "open" else COMMON)]
    for row in rows:
        path, stage = row["path"], row["stage"]
        failed = before and path in ("shortcut", "invoke")
        actions = [("replacement" if stage == "active" else "original")] if failed else []
        assert row["actions"] == actions, row
        returned = path in ("invoke", "enabled")
        assert row["result"] is (before if returned else None), row
        errors = before and (stage.endswith("destroy") or stage == "toggle-switch")
        assert row["errors"] == (["InvalidStateError"] if errors else []), row
        shown, expanded, items = None, [], []
        if stage.endswith("switch"):
            shown, expanded, items = "Edit", ["Edit"], ["Copy"]
            if before and stage == "enabled-switch":
                items.append("Scan Document")
        elif before and path == "open" and stage != "toggle-destroy":
            if stage in ("active", "context", "toggle-veto"):
                expanded = ["Capture"]
            if stage not in ("toggle-veto", "enabled-destroy"):
                shown = "Capture"
            if stage != "toggle-close":
                items = ["Scan Document"]
        assert (row["visible"], row["expanded"], row["rows"]) == (shown, expanded, items), row
        if stage.endswith("destroy"):
            assert "fresh" not in row
            continue
        if path != "enabled":
            actions.append("original" if stage == "toggle-veto" else "replacement")
        assert row["fresh"] == dict(result=True if returned else None, actions=actions,
                                    visible=None, expanded=[], rows=[]), row


def outcomes(row):
    sources = ["Scanner", "Tablet", "Camera", "Tablet"]
    assert row["commits"] == [
        dict(source=s, title=TITLES[s], file=TITLES[s] + ".png", width=48, height=32)
        for s in sources]
    states = row["checkpoints"]
    cases = {"Scanner": (1, None), "Tablet": (2, None), "offline": (2, None), "Offline": (2, None),
             "Camera": (3, None), "malformed": (3, "Invalid image"), "delayed": (3, "Loading"),
             "reconnected": (3, "Cancelled"), "replacement": (4, None), "late": (4, None)}
    assert states.keys() == cases.keys()
    for name, (count, status) in cases.items():
        source = sources[count - 1]
        late = int(name == "late")
        assert states[name] == dict(
            focus="menu" if name == "offline" else "Capture", open=name == "offline",
            status=status or TITLES[source], count=count, late=late, disposed=count + late,
            held=name in ("delayed", "reconnected", "replacement"),
            pixels=[RGB[source] + [255], [254, 254, 254, 255]]), (name, states[name])


def transfer(row, ref):
    labels = ref["commands"]
    modes = {"Scanner": ref["enabled"], "Tablet": [True, False, True],
             "Offline": [False] * 3, "Camera": [True, False, False]}
    assert row["devices"].keys() == modes.keys()
    width, height, _ = SIZES[row["model"]]
    for mode, flags in modes.items():
        device = row["devices"][mode]
        items = list(zip(labels, flags))
        assert device["items"] == [[name, on, 40 if row["model"] == "desktop" else 44]
                                   for name, on in items], device
        assert device["tree"] == '- menu "Capture":' + "".join(
            f'\n  - menuitem "{name}"' + ("" if on else " [disabled]") for name, on in items)
        assert device["focus"] == ["menu"] + ([s for s, on in items if on] or ["menu"])
        box = device["bounds"]
        assert 0 <= box["x"] < box["x"] + box["width"] <= width
        assert 0 <= box["y"] < box["y"] + box["height"] <= height
        assert box["height"] >= sum(item[2] for item in device["items"])
    times, values = zip(*row["motion"]["trace"])
    animated = row["model"] == "phone"
    assert row["motion"]["duration"] == ([400] if animated else [])
    assert all(math.isfinite(t) and t >= 0 for t in times) and sorted(times) == list(times)
    assert values[0] == (0 if animated else 1) and values[-1] == 1
    assert sorted(values) == list(values)
    assert all(0 <= v <= 1 for v in values) and any(0 < v < 1 for v in values) == animated
    if "clock" in row["motion"]:
        assert animated and row["motion"]["clock"] == "animation"
        assert times == tuple(range(0, 401, 25)), times
    if animated:
        def crossing(opacity):
            i = next(i for i, value in enumerate(values) if value >= opacity)
            fraction = (opacity - values[i-1]) / (values[i] - values[i-1])
            return times[i-1] + fraction * (times[i] - times[i-1])

        clock = row["motion"].get("clock", "live")
        print(f"{row['engine']} {clock} Scan Document opacity 10–90% in {crossing(.9)-crossing(.1):.1f} ms")
    outcomes(row)


def contrast(fill, ink=WHITE):
    def linear(value):
        x = value / 255
        return x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4

    def luminance(rgb):
        return .05 + sum(w * linear(v) for w, v in zip((.2126, .7152, .0722), rgb))

    a, b = luminance(fill), luminance(ink)
    return max(a, b) / min(a, b)


def colors(row, before, shots, blue):
    model, styles = row["model"], row["colors"]
    dark = model == "desktop"

    def pair(background, ink=WHITE):
        return dict(backgroundColor=f"rgb{background}", color=f"rgb{ink}")

    if not before:
        assert styles["standard"] == pair(blue), styles
    if row["engine"] != "chromium":
        return
    if not before:
        higher = (0, 82, 210) if dark else (0, 100, 225)
        assert styles["more"] == pair(higher) and contrast(higher) > 4.5
        assert styles["custom"] == pair((254, 220, 186), (18, 52, 86))
        assert styles["forced"] == styles["system"] and styles["forced"] != styles["custom"]
    if not shots:
        return
    image = Image.open(shots / f"{model}-skip.png").convert("RGB")
    w, h = image.size
    bounds, scale = row["devices"]["Scanner"]["bounds"], SIZES[model][2]
    assert abs(w - bounds["width"] * scale) <= scale and abs(h - bounds["height"] * scale) <= scale
    box = (w // 4, 3 * h // 7, 3 * w // 4, 4 * h // 7)
    area = image.crop(box)
    counts = {v: n for n, v in area.getcolors(w * h)}
    fill = ((54, 83, 115) if dark else (173, 213, 254)) if before else blue
    assert counts[fill] > .5 * area.width * area.height and counts[WHITE] > 100
    if not before:
        opened = Image.open(shots / f"{model}-open.png").convert("RGB")
        assert opened.size == image.size
        assert all(pixel != blue for _, pixel in opened.crop(box).getcolors(w * h))
    print(f"{model} on {fill}, white contrast {contrast(fill):.2f}:1")


def navigation(data, shots, previous=False):
    fill = BLUE if previous else READABLE
    hint = (204, 228, 255) if previous else WHITE
    assert (contrast(fill) >= 4.5) != previous and (contrast(fill, hint) >= 4.5) != previous
    assert [item["engine"] for item in data["navigation"]] == ENGINES

    def style(bg, fg=WHITE):
        return dict(backgroundColor=f"rgb{bg}", color=f"rgb{fg}", hint=f"rgb{fg}", opacity=.8 if previous else 1)

    for item in data["navigation"]:
        assert item["version"] and item["hint"] == "Ctrl+⇧S" and item["binding"] == "Control+Shift+S"
        assert item["focus"] == [63, 0, 62, 0, 62, 0, 1, 1, -1] and item["actions"] == [1], item
        work = item["work"]
        assert work == (dict(keys=128, queries=128, checks=8192, directions=128) if previous else
                        dict(keys=128, queries=0, checks=256, directions=0)), work
        for scheme in ("light", "dark"):
            values = item["colors"][scheme]
            assert values["hover"] == values["focus"] == style(fill), values
            if item["engine"] != "chromium":
                continue
            higher = (0, 82, 210) if scheme == "dark" else (0, 100, 225)
            assert values["more"] == style(higher) and contrast(higher) > 4.5
            assert values["custom"] == style((254, 220, 186), (18, 52, 86))
            forced = values["forced"]
            assert forced["hint"] == forced["color"] and forced["opacity"] == values["focus"]["opacity"]
            assert forced != values["custom"]
            if not previous:
                model = "desktop" if scheme == "dark" else "phone"
                system = next(r["colors"]["system"] for r in data["transfers"]
                              if r["engine"] == "chromium" and r["model"] == model)
                assert forced == dict(**system, hint=system["color"], opacity=1)
            if shots:
                image = Image.open(shots / f"hint-{scheme}.png").convert("RGB")
                w, h = image.size
                for left, right, ink in ((20, w // 2, WHITE), (2 * w // 3, w - 20, hint)):
                    area = image.crop((left, 10, right, h - 10))
                    pixels = {rgb: count for count, rgb in area.getcolors(w * h)}
                    assert pixels[fill] > area.width * area.height / 2 and pixels[ink] > 100
    print(f"Selection contrast {contrast(fill):.2f}:1, shortcut {contrast(fill, hint):.2f}:1. "
          f"{work['checks']} row checks over 128 keys per engine.")


def grade(data, ref, shots=None, *, revision="selection"):
    assert revision in ("original", "cancellation", "selection")
    before = revision == "original"
    assert re.fullmatch("glassloom-[a-f0-9]{16}", data["module"])
    assert [r["engine"] for r in data["races"]] == ENGINES
    versions = []
    for browser in data["races"]:
        assert browser["version"]
        versions.append(browser["version"])
        interruptions(browser["rows"], before)
    assert [(r["engine"], r["model"]) for r in data["transfers"]] == [
        (e, m) for e in ENGINES for m in SIZES]
    for row in data["transfers"]:
        transfer(row, ref)
        colors(row, before, shots, BLUE if revision == "cancellation" else READABLE)
    if revision == "selection":
        assert versions == [r["version"] for r in data["navigation"]]
        navigation(data, shots)
    return versions


def camera(data, module):
    expected = read(HERE.parent / "reconnect/camera.json")
    assert data["package"] == module and data["browser"]
    assert len(data["cases"]) == 17
    for key in ("cases", "video", "importedPixels"):
        assert data[key] == expected[key], key


def dispatch(before, current):
    counts = [json.loads(line) for line in (HERE / "dispatch.jsonl").read_text().splitlines()]
    assert [r["engine"] for r in counts] == ENGINES
    for row in counts:
        assert row["modules"] == {"before": before, "after": current}
        for side in ("before", "after"):
            for path in ("toolbar", "shortcut"):
                assert row["result"][side][path] == dict(reads=1000, checks=1000, runs=1000)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, help="Also grade a fresh test-device-commands.mjs report")
    parser.add_argument("--shots", type=Path, help="Fresh Chromium crops for --web")
    parser.add_argument("--camera", type=Path, help="Full Chromium test-device-import.mjs report for --web")
    args = parser.parse_args()
    if (args.shots or args.camera) and not args.web:
        parser.error("Supply the matching --web run for fresh crops or camera results")
    reference = swiftui()
    before, cancellation = read(HERE / "before.json"), read(HERE / "results.json")
    assert before["platform"] == cancellation["platform"] == "darwin"
    versions = grade(before, reference, HERE / "before", revision="original")
    assert grade(cancellation, reference, HERE / "results", revision="cancellation") == versions
    dispatch(before["module"], cancellation["module"])
    camera(read(HERE / "camera.json"), cancellation["module"])
    prior, selection = read(HERE / "hints-old.json"), read(HERE / "selection.json")
    assert prior["module"] == cancellation["module"]
    assert len({before["module"], cancellation["module"], selection["module"]}) == 3
    assert prior["platform"] == selection["platform"] == "darwin"
    navigation(prior, HERE / "hints-old", previous=True)
    assert grade(selection, reference, HERE / "selection") == [item["version"] for item in prior["navigation"]]
    print("57 interruptions, 51 retries, 36 PNG imports and 17 camera states verified.")
    if args.web:
        fresh = read(args.web)
        grade(fresh, reference, args.shots)
        if args.camera:
            camera(read(args.camera), fresh["module"])
        print(f"Fresh import replay passed in {fresh['module']}.")
