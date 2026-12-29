#!/usr/bin/env python3
"""Check the public Settings link against the same SwiftUI owner and edit sequence."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/verification/settings-link"
windows_row = runpy.run_path(str(ROOT / "scripts/verify-library-settings-fast-close.py"))["windows_row"]
STATES = ("filtered", "linked", "edited", "owner", "reused", "returned", "guard", "reopened", "closed")
PANEL = {"linked", "edited", "reused", "reopened"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def measure(report, folder, host, appearance):
    mac = host in ("swiftui", "gpui")
    scale = 2 if mac else 1
    rows = report["states"]
    if host == "windows":
        require(report["input"] == "UI Automation, SendKeys" and report["build"], "Windows host")
        first = rows[0]
        require(first["state"] == "initial" and first["window"] == rows[1]["window"]
                and first["windows"] == 1 and windows_row(first)["entry"] == "", "initial owner")
        rows = [windows_row(row) for row in rows[1:]]
    elif mac:
        require(report["os"].startswith("Version 27.") and report["keyboardUIMode"] == 0
                and report["appearance"] == appearance, "SwiftUI host conditions")
    else:
        platform = read(folder / "host.json")
        require(report["backend"] == platform["backend"] == "x11" and report["appearance"] == appearance
                and platform["display"] == "Xvfb" and platform["input"] == "xdotool and AT-SPI"
                and platform["scale"] == scale and "lvp_icd" in platform["driver"], "Linux host")
    require([r["state"] for r in rows] == list(STATES), "checkpoint order")
    owner, panel = rows[0]["window"], rows[1]["window"]
    require(owner and panel and owner != panel, "Settings replaced the library")
    images, hashes, links = {}, {}, []
    for row in rows:
        step = row["state"]
        settings = step in PANEL
        if step == "reopened":
            # A dismissed SwiftUI scene may keep its NSWindow. The user-visible
            # requirement is that the profile survives and only one panel opens.
            require(row["window"] and row["window"] != owner, "reopened owner")
        else:
            require(row["window"] == (panel if settings else owner), step + " window identity")
        require(row["windows"] == (2 if settings or step == "owner" else 1), step + " window count")
        if settings:
            require(row["title"].endswith(" Settings") and "Glass strength" in row["labels"], step + " panel")
        else:
            require(row["title"] == "Place Library" and row["labels"].count("Open Settings") == 1
                    and "1 place" in row["labels"] and "Pine" in row["labels"], step + " library")
            if host == "windows":
                link, = [c for c in row["automation"]["controls"] if c["name"] == "Open Settings"]
            else:
                link = row["link"]
            # AT-SPI reports the same PUSH_BUTTON role as “button” on
            # current Ubuntu and “push button” on earlier runtimes.
            roles = {"AXButton"} if mac else {"Button"} if host == "windows" else {"button", "push button"}
            require(link["role"] in roles and link["enabled"] is True, step + " unavailable link")
            if host == "linux":
                require(link["sensitive"] and "click" in link["actions"], step + " missing click")
            links.append(link["rect"])
        profile = "Home" if step in ("filtered", "linked") else "atlas"
        require(row["entry"] == (profile if settings else "p"), step + " text value")
        require(profile + " · Previews on · Medium · 50%" in row["labels"], step + " summary")
        focus = row["focusedRole"]
        if mac:
            focus = {"AXWindow": "frame", "AXTextField": "entry"}.get(focus)
        require(focus == ("entry" if settings or step == "filtered" else "frame"), step + " focus")
        width, height = (440, 218) if settings else (680, 400)
        if mac:
            height += 32 * settings + (host == "gpui")
        require(row["size"] == [width, height] and row["scale"] == scale, step + " window bounds")
        path = folder / (step + ".png")
        with Image.open(path) as frame:
            require(frame.format == "PNG" and frame.size == (width * scale, height * scale), step + " pixels")
            images[step] = frame.convert("RGB")
        if not settings:
            x, y, w, h = links[-1]
            require(0 <= x < x+w <= width and 0 <= y < y+h <= height, step + " clipped link")
            box = tuple(round(v*scale) for v in (x+6, y+3, x+w-6, y+h-3))
            tones = images[step].crop(box).convert("L").histogram()
            require(min(sum(tones[:96]), sum(tones[150:])) >= 30 * scale**2, step + " missing label ink")
        hashes[step] = hashlib.sha256(path.read_bytes()).hexdigest()

    require(all(rect == links[0] for rect in links), "link shifted after editing")
    require(ImageChops.difference(images["returned"], images["guard"]).getbbox() is None,
            "Typing z changed the resigned library")

    def summary(step):
        image = images[step]
        return image.crop((15*scale, image.height-40*scale, image.width-15*scale, image.height-10*scale))

    # A hidden GPU surface can leave the accessible text ahead of the pixels.
    # Check the rendered summary independently of the editable field and caret.
    delta = ImageChops.difference(summary("linked"), summary("edited"))
    require(max(high for _, high in delta.getextrema()) > 40, "stale profile pixels")
    for step in ("reused", "reopened"):
        delta = ImageChops.difference(summary("edited"), summary(step))
        require(max(high for _, high in delta.getextrema()) <= 2, step + " lost profile pixels")
    return dict(link=links[0], panel_reused_after_close=rows[-2]["window"] == panel, frames=hashes)


def compare(folder, host, theme, reference):
    observed = measure(read(folder / "observations.json"), folder, host, theme)
    diff = [round(abs(a - b), 3) for a, b in zip(observed["link"], reference["link"], strict=True)]
    # Use the measured label width on each system font. The origin and
    # regular-size face height are common to all three desktop platforms.
    require(len(diff) == 4 and max(diff[0], diff[1], diff[3]) <= 1
            and diff[2] <= (1 if host == "gpui" else 16), f"{host} link bounds {diff}")
    return dict(observed, difference_pt=diff)


def row_error(native, peer, theme):
    # Include the whole old button width and both the old and new heights.
    # Compare the same 2x region below the summary with the caret inactive.
    box = (420, 328, 1320, 400)
    before = ARCHIVE / "before" / theme
    def crop(directory):
        with Image.open(directory / "guard.png") as image:
            return image.crop(box).convert("RGB")

    target = crop(native)
    def error(directory):
        return round(sum(ImageStat.Stat(ImageChops.difference(target, crop(directory))).mean) / 3, 3)

    errors = dict(before=error(before), after=error(peer))
    require(errors["after"] < errors["before"], f"{theme} link row regressed {errors}")
    return errors


def grade(folder, host, check_recorded):
    results = {}
    if host == "mac":
        for theme in ("light", "dark"):
            native = folder / theme / "swiftui"
            peer = folder / theme / "gpui"
            raw = read(native / "observations.json")
            require(raw["os"] == read(peer / "observations.json")["os"], "Mac version mismatch")
            ref = measure(raw, native, "swiftui", theme)
            results[theme] = dict(swiftui=ref, gpui=compare(peer, "gpui", theme, ref),
                                  row_rgb_error=row_error(native, peer, theme))
    else:
        native = ARCHIVE / "mac/light/swiftui"
        ref = measure(read(native / "observations.json"), native, "swiftui", "light")
        results = compare(folder, host, "light", ref)
    if check_recorded:
        require(read(folder / "results.json") == results, f"{host} recording changed")
    else:
        (folder / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(f"{host} · 9 checkpoints per run, active Settings reuse, link bounds, edits and both returns passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--host", choices=("mac", "windows", "linux"), default="mac")
    parser.add_argument("--check-recorded", action="store_true")
    args = parser.parse_args()
    if args.folder:
        grade(args.folder, args.host, args.check_recorded)
    elif args.check_recorded:
        for host in ("mac", "windows", "linux"):
            grade(ARCHIVE / host, host, True)
    else:
        parser.error("provide a fresh recording directory or use --check-recorded")
