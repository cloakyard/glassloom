#!/usr/bin/env python3
"""Compare settled paths, change callbacks, selected tabs and visible destination bounds."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

REFERENCE = Path(__file__).resolve().parents[1]/"evidence/interaction/navigation"
# Freeze the expected state independently of the shared input file and the captured log.
STATES = {
    "root": (0, "", 0, "all"),
    "disabled-back": (0, "", 0, "all"),
    "cancel": (0, "", 0, "all"),
    "album": (0, "1", 0, "all"),
    "photo": (0, "1/2", 0, "all"),
    "disabled-link": (0, "1/2", 0, "all"),
    "back": (0, "1", 0, "all"),
    "reopen": (0, "1/2", 0, "all"),
    "home": (0, "", 0, "all"),
    "restore": (0, "1/2", 0, "all"),
    "folders": (1, "1/2", 0, "all"),
    "favorites": (1, "1/2", 1, "all"),
    "collapsed": (1, "1/2", 1, "detail"),
    "expanded": (1, "1/2", 1, "all"),
    "reselect": (1, "1/2", 1, "all"),
    "library": (0, "1/2", 1, "all"),
    "retained": (1, "1/2", 1, "all"),
}


def check_trace(folder, expected_states=STATES):
    states, events = [], []
    previous = None
    for name, (tab, path, folder_id, split) in expected_states.items():
        status = f"tab={tab} path={path} folder={folder_id} split={split}"
        states.append(f"{name} {status}")
        if previous and previous != status:
            events.append(status)
        previous = status
    for file, expected in (("states", states), ("events", events)):
        actual = (folder/(file+".txt")).read_text().splitlines()
        assert actual == expected, (folder, file, actual)
    return events


def read(path, scale, metal=False):
    with Image.open(path) as im:
        y = 32*scale if metal else 0
        assert im.width == 620*scale and im.height-y in (400*scale, (400+int(metal))*scale), path
        return np.asarray(im.convert("RGB"), dtype=np.int16)[y:y+400*scale]


def bounds(mask, scale, left=0, top=0):
    y, x = np.where(mask)
    assert x.size, ("missing ink", left, top)
    return [float(x.min()/scale+left), float(y.min()/scale+top),
            float((x.max()+1)/scale+left), float((y.max()+1)/scale+top)]


def measure(image, scale, theme, name, state=None):
    tab, path, folder_id, split = STATES[name] if state is None else state
    # Sample inside the tabs clear of the text. Both appearances lighten the selected fill.
    levels = [int(np.median(image[7*scale:16*scale, x*scale:(x+3)*scale])) for x in (245, 317)]
    assert levels[tab]-levels[1-tab] >= 9, (name, levels)
    # The card area excludes the sidebar and the bottom controls. Ignore subpixel text fringes.
    r, g, b = image[85*scale:235*scale, 195*scale:].transpose(2, 0, 1)
    masks = [(g-r > 70) & (b-r > 70), (r-g > 85) & (r-b > 85), (b-r > 65) & (b-g > 85)]
    index = folder_id+1 if tab else len(path.split("/")) if path else 0
    mask = masks[index]
    # A scanline through either rounded end spans at least 68 pt. Colored
    # subpixel fringes on a Linux heading span only a few pixels per row.
    mask[mask.sum(axis=1) < 60*scale] = False
    assert 6450 <= mask.sum()/scale**2 <= 6700, (name, mask.sum()/scale**2)
    card = bounds(mask, scale, 195, 85)
    x = 398 if tab and split == "all" else 310
    y = 160 if tab else 106
    assert error(card, [x-50, y, x+50, y+68]) <= 1, (name, card)
    text = image[(y+78)*scale:(y+106)*scale, (x-100)*scale:(x+100)*scale]
    ink = text.max(axis=2) < 142 if theme == "light" else text.min(axis=2) > 130
    heading = bounds(ink, scale, x-100, y+78)
    # Read both sidebar button labels independently of the destination and the event log.
    sidebar = []
    for cy in (192, 232):
        strip = image[(cy-7)*scale:(cy+7)*scale, 65*scale:117*scale].mean(axis=2)
        contrast = np.percentile(strip, 95)-np.percentile(strip, 5)
        sidebar.append(round(float(contrast), 1))
    if tab and split == "all":
        assert sidebar[1-folder_id] > sidebar[folder_id]+35 and min(sidebar) > 12, (name, sidebar)
    else:
        assert max(sidebar) < 5, (name, sidebar)
    return dict(card_pt=card, heading_pt=heading, tab_levels=levels, sidebar_contrast=sidebar)


def inspect(folder, scale, theme, metal=False):
    events = check_trace(folder)
    frames = {}
    for name in STATES:
        image = read(folder/(name+".png"), scale, metal)
        frames[name] = measure(image, scale, theme, name)
    shift = frames["favorites"]["card_pt"][0]-frames["collapsed"]["card_pt"][0]
    assert shift == 88
    for original, restored in [("root", "cancel"), ("photo", "restore"), ("restore", "library"),
                               ("favorites", "expanded"), ("expanded", "retained")]:
        assert frames[original] == frames[restored], (folder, original, restored)
    return dict(events=events, frames=frames, shift_pt=shift)


def error(left, right):
    return max(abs(a-b) for a, b in zip(left, right, strict=True))


def compare(native, trial):
    assert native["events"] == trial["events"]
    def maximum(field):
        return max(error(native["frames"][name][field], trial["frames"][name][field]) for name in STATES)
    card, tab, heading = map(maximum, ("card_pt", "tab_levels", "heading_pt"))
    assert card <= 1 and tab <= 5 and heading <= 12, (card, tab, heading)
    return dict(matched_events=len(trial["events"]), states=len(STATES), shift_pt=trial["shift_pt"],
                max_card_edge_error_pt=card, max_tab_sample_error=tab, max_heading_edge_error_pt=heading)


def mac(root, theme):
    folder = root/theme
    conditions = json.loads((folder/"swiftui/conditions.json").read_text())
    assert conditions["scale"] == 2 and conditions["keyWindow"]
    assert conditions["appearance"] == ("NSAppearanceNameDarkAqua" if theme == "dark" else "NSAppearanceNameAqua")
    assert not any(conditions[k] for k in ("increaseContrast", "reduceTransparency", "reduceMotion"))
    windows = json.loads((folder/"gpui/conditions.json").read_text())
    for state in STATES:
        window = windows[state+".png"]
        assert window["applicationActive"] and window["mainWindow"]
        assert all(window[k] == v for k, v in conditions.items())
    native = inspect(folder/"swiftui", 2, theme)
    gpui = inspect(folder/"gpui", 2, theme, True)
    return dict(os=conditions["os"], swiftui=native, gpui=gpui, score=compare(native, gpui))


def linux(root, theme, reference=REFERENCE):
    native = mac(reference, theme)["swiftui"]
    report = {}
    for backend in ("x11", "wayland"):
        for scale in (1, 2):
            folder = root/f"{backend}-{scale}"
            run = inspect(folder, scale, theme)
            device = next(line.split("=", 1)[1].strip() for line in (folder/"vulkan.txt").read_text().splitlines()
                          if "deviceName" in line)
            report[folder.name] = dict(adapter=device, score=compare(native, run), **run)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--linux", choices=("light", "dark"))
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    report = linux(args.root, args.linux) if args.linux else {t: mac(args.root, t) for t in ("light", "dark")}
    path = args.root/"results.json"
    if args.check_recorded:
        assert report == json.loads(path.read_text()), path
    else:
        path.write_text(json.dumps(report, indent=2)+"\n")
    for label, row in report.items():
        print("Navigation", label, row["score"])
