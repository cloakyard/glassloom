"""Check the measured SwiftUI headers and consumer results without launching a share service."""
import argparse
import json
import re
from itertools import product
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1] / "evidence/verification/share-preview"
SCREENS = {"iPhone": (402, 874, 3), "iPad": (820, 1180, 2)}
THEMES = ("light", "dark")
CASES = {
    "image": ("Local preview", "Blue inlet", "image"),
    "icon": ("Icon preview", "West jetty", "icon"),
    "both": ("Combined preview", "Evening on the bay", "icon"),
    "text": ("Text fallback", None, "text"),
    "url": ("URL fallback", None, "url"),
}
EXTRA = {
    "brokenIcon": ("West jetty", "image"),
    "brokenBoth": (None, "text"),
    "brokenImage": (None, "url"),
    "missing": (None, "text"),
    "denied": (None, "text"),
    "retry": (None, "text"),
    "rtl": (None, "text"),
}


def extract(run, family):
    report = json.loads((run / "interactions.json").read_text())
    for theme in THEMES:
        result = report["modes"][theme]
        assert not result["status"] and result["matchingConditions"] and result["tests"]["testSharePreview"] == "Passed"
        conditions = result["conditions"]["testSharePreview"]
        assert conditions["appearance"] == theme
        width, height, scale = SCREENS[family]
        assert (conditions["width"], conditions["height"], conditions["scale"]) == (width, height, scale)
        log = (run / f"{theme}-tests.log").read_text()
        dest = ROOT / family / theme
        dest.mkdir(parents=True, exist_ok=True)
        session = {"device": report["device"], "input": report["input"], "conditions": conditions, "headers": {}}
        for key, (name, title, _) in CASES.items():
            bounds, = re.findall(rf"^Share bounds {name} \((.+)\)$", log, re.M)
            x, y, w, h = [round(float(n) * scale) for n in bounds.split(", ")]
            identifier, = re.findall(rf"^Share sheet {name} navigation label .*, identifier (.+)$", log, re.M)
            if title:
                assert identifier == title
            with Image.open(run / theme / f"testSharePreview {name}.png") as screen:
                assert screen.size == (width * scale, height * scale)
                assert 0 <= x < x + w <= screen.width and 0 <= y < y + h <= screen.height
                screen.crop((x, y, x+w, y+h)).save(dest / f"{key}.png")
            session["headers"][key] = {"boundsPx": [x,y,w,h], "identifier": identifier}
        (dest / "capture.json").write_text(json.dumps(session, indent=2) + "\n")


def measure(family, theme, root=ROOT):
    folder = root / family / theme
    capture = json.loads((folder / "capture.json").read_text())
    conditions = capture["conditions"]
    assert conditions["appearance"] == theme and conditions["os"].startswith("Version 27.")
    assert tuple(conditions[k] for k in ("width", "height", "scale")) == SCREENS[family]
    assert not any(conditions[k] for k in ("reduceMotion", "reduceTransparency", "increaseContrast"))
    scale = conditions["scale"]
    icons = {}
    for key, (_, title, expected) in CASES.items():
        header = capture["headers"][key]
        image = Image.open(folder / f"{key}.png").convert("RGB")
        assert list(image.size) == header["boundsPx"][2:]
        red, _, blue = image.split()
        def colored(a,b):
            return ImageChops.subtract(a,b).point(lambda n: 255 if n > 120 else 0)
        picture, icon = colored(blue,red), colored(red,blue)
        if title:
            assert header["identifier"] == title
            mask, absent = (picture,icon) if expected == "image" else (icon,picture)
            assert not absent.getbbox()
            x,y,right,bottom = mask.getbbox()
            assert abs((right-x)/scale-64) <= 1 and abs((bottom-y)/scale-64) <= 1
            assert mask.histogram()[255] > 0.9 * (64*scale)**2
        else:
            assert not picture.getbbox() and not icon.getbbox()
            tile = image.crop((36*scale, 28*scale, 80*scale, 82*scale)).convert("L")
            assert max(tile.getextrema()) - min(tile.getextrema()) > 72
            icons[key] = tile
            if theme == "dark":
                left, top, right, bottom = image.crop((0, 0, int(image.width*.255), image.height)).convert("L").point(
                    lambda n: 255 if n > 210 else 0).getbbox()
                side = 58 if key == "url" else 64
                assert abs((right-left)/scale-side) <= 1 and abs((bottom-top)/scale-side) <= 1
    assert sum(ImageChops.difference(icons["text"],icons["url"]).histogram()[72:]) > 100 * scale**2


def grade(source):
    profiles = set(product(("chromium","firefox","webkit"), SCREENS, THEMES, ("no-preference","reduce")))
    modules = set()
    for line in source.read_text().splitlines():
        row = json.loads(line)
        modules.add(row["module"])
        profiles.remove((row["engine"],row["family"],row["colorScheme"],row["reducedMotion"]))
        assert tuple(row[k] for k in ("width","height","deviceScaleFactor")) == SCREENS[row["family"]]
        checks = {k: (title, kind) for k, (_, title, kind) in CASES.items()}
        checks.update(EXTRA)
        assert [r["scenario"] for r in row["checks"]] == list(checks)
        for observed in row["checks"]:
            key = observed["scenario"]
            title, kind = checks[key]
            if kind == "url":
                title = "lagoon.invalid"
            outcome = {"url":"Copied", "rtl":"Copied", "denied":"Failed", "retry":"HandedOff"}.get(key,"Cancelled")
            assert observed == dict(scenario=key, title=title, kind=kind, result=outcome), observed
    assert not profiles and len(modules) == 1 and re.fullmatch("glassloom-[0-9a-f]{16}", modules.pop())


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", nargs=2, metavar=("FAMILY","RUN"))
    parser.add_argument("--web", type=Path, default=ROOT/"web.jsonl")
    args = parser.parse_args()
    if args.capture:
        family, path = args.capture
        extract(Path(path), family)
        for theme in THEMES:
            measure(family, theme)
        print(f"{family} · 10 share headers")
    else:
        for family, theme in product(SCREENS,THEMES):
            measure(family, theme)
        grade(args.web)
        print("20 SwiftUI share headers, 120 browser comparisons and 168 recovery checks passed")
