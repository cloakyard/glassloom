#!/usr/bin/env python3
"""Check the Postcard header and return to the invoking control without sharing anything."""
import argparse
import json
from pathlib import Path
import runpy
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
DRIVER = runpy.run_path(str(HERE / "verify-document-scenes.py"))
artwork_area = runpy.run_path(str(HERE / "verify-postcard.py"))["artwork_area"]
ROOT = DRIVER["ROOT"] / "evidence/verification"
ARCHIVE = ROOT / "postcard-preview"
read = DRIVER["read"]
HOSTS = {"mac": ("light", "dark"), "windows": ("postcard",), "linux": ("postcard",)}
KINDS = ("image", "icon", "text", "url")


def dump(path, content):
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def archive(host, source, dest):
    dest.mkdir(parents=True)
    if host == "mac":
        (dest / "host.txt").write_text((source / "host.txt").read_text())
    else:
        dump(dest / "host.json", read(source / "host.json"))
    for theme in HOSTS[host]:
        folder, out = source / theme, dest / theme
        out.mkdir()
        rows = read(folder / "states.json")
        actions = (folder / "actions.tsv").read_text(encoding="utf-8-sig").splitlines()
        dump(out / "session.json", {"states": rows, "actions": [s.split("\t") for s in actions]})
        for kind in KINDS:
            frame = DRIVER["rgb"](folder / f"panel-{kind}.png")
            if host == "mac":
                assert frame.shape == (1026, 1280, 3)
                frame = frame[66:]
            Image.fromarray(frame).save(out / f"{kind}.png")
    return grade(host, dest)


def check_session(data, host, theme):
    rows = data["states"]
    assert [r["step"] for r in rows] == [k for k, _ in DRIVER["postcard_steps"]()]
    assert data["actions"] == [[str(i), "Cancelled", ""] for i in range(4)]
    window = rows[0]["status"]["window"]
    assert window
    choice = "Photo"
    for row in rows:
        step = row["step"]
        assert row["status"] == dict(title="Postcard", window=window, windows=1)
        if host == "mac":
            assert row["scale"] == 2 and row["appearance"].lower() == theme
            assert len(row["native"]) == 1 and row["native"][0]["key"]
        panel = step.startswith("panel-")
        choice = {"icon": "Icon", "text": "Text", "url": "Link"}.get(step, choice)
        if host != "mac":
            focused = [(n["role"], n["name"]) for n in row["peers"] if n["focused"]]
            focus_role = (("Pane" if panel else "Button") if host == "windows"
                          else ("dialog" if panel else "button"))
            assert focused == [(focus_role, "Share")], (step, focused)
            # UI Automation scopes a modal panel to its own subtree.
            if not panel or host == "linux":
                assert [n["name"] for n in row["peers"] if n["selected"]] == [choice], step
        buttons = {}
        for peer in row["peers"]:
            if peer["role"].lower() not in ("button", "axbutton"):
                continue
            label = peer.get("label", peer.get("name"))
            assert label not in buttons and peer["enabled"]
            x, y, w, h = peer.get("frame", peer.get("bounds"))
            assert w >= 44 and h >= 24 and 0 <= x <= 640-w and 0 <= y <= 480-h
            if label == "Share":
                assert x <= 580 < x+w and y <= 38 < y+h
            else:
                assert y > 400
            buttons[label] = peer
        required = {"Cancel", "Copy", "Choose…"} if panel else set()
        if not panel or host != "windows":
            required.add("Share")
        assert set(buttons) == required, (step, buttons)
        if not panel:
            assert buttons["Share"]["focused"], step


def reference(family, theme):
    folder = ROOT / "share-preview" / family / theme
    s = read(folder / "capture.json")["conditions"]["scale"]
    # Locate the native tile from the saturated image fixture. The tablet
    # and phone have different sheet insets, even at the same logical size.
    def pixels(key):
        return Image.open(folder / f"{key}.png").convert("RGB")
    def mask(key):
        img = np.asarray(pixels(key), dtype=int)
        red = img[:, :, 0] - img[:, :, 2]
        return (red if key == "both" else -red) > 120
    y, x = np.where(mask("image"))
    box = (x.min(), y.min(), x.max()+1, y.max()+1)
    assert all(abs(span/s - 64) <= 1 for span in (box[2]-box[0], box[3]-box[1]))
    # 'both' contains a red icon and a blue photo. Only the icon should show.
    assert np.logical_xor(mask("both"), mask("image")).sum() < 20*s*s
    return {kind: np.asarray(pixels(kind).crop(box).resize((64, 64))) for kind in ("text", "url")}


def compare(tiles, scale, refs):
    def ink(tile):
        return tile[10:54, 10:54].mean(axis=2) < 201
    scores = {}
    for kind in KINDS:
        sample = tiles[kind]
        assert sample.shape == (68*scale, 68*scale, 3)
        artwork_area(sample, kind, scale)
        tile = sample[2*scale:66*scale, :64*scale]
        if kind in ("image", "icon"):
            # A scaled but unmasked square would pass area and source tests.
            color = np.ptp(tile, axis=2) > 25
            assert 3750 <= color.sum()/scale**2 < 3970
            assert not color[::len(color)-1, ::len(color)-1].any()
            continue
        small = Image.fromarray(tile.astype("uint8")).resize((64, 64), Image.Resampling.BOX)
        actual = ink(np.asarray(small))
        for family, native in refs.items():
            expected = ink(native[kind])
            score = float(2 * (actual & expected).sum() / (actual.sum() + expected.sum()))
            scores[family + "-" + kind] = round(score, 3)
            assert score >= 0.84, (kind, family, score)
    return scores


def grade(host, dest):
    if host == "mac":
        assert "macOS" in (dest / "host.txt").read_text()
    elif host == "windows":
        assert read(dest / "host.json")["dpi"] == 96
    else:
        assert read(dest / "host.json")["backend"] == "x11"
    result = {}
    for theme in HOSTS[host]:
        folder = dest / theme
        check_session(read(folder / "session.json"), host, theme)
        scale = 2 if host == "mac" else 1
        frames = {}
        for kind in KINDS:
            frame = np.array(Image.open(folder / f"{kind}.png"), dtype=np.int16)
            assert frame.shape == (480*scale, 640*scale, 3)
            frames[kind] = frame
        # The title changes while the payload stays fixed across each pair.
        for custom, fallback in (("image", "url"), ("icon", "text")):
            diff = abs(frames[custom] - frames[fallback]).max(2) > 30
            assert diff[339*scale:365*scale, 108*scale:410*scale].sum() > 190*scale**2
            assert diff[370*scale:396*scale, 108*scale:470*scale].sum() < 12*scale**2
        refs = {f: reference(f, "dark" if theme == "dark" else "light") for f in ("iPhone", "iPad")}
        tiles = {k: f[333*scale:401*scale, 24*scale:92*scale] for k, f in frames.items()}
        result[theme] = compare(tiles, scale, refs)
    return result


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--captures", type=Path, default=ARCHIVE)
    group = args.add_mutually_exclusive_group()
    group.add_argument("--plan", type=Path)
    group.add_argument("--mac", type=Path)
    group.add_argument("--archive", nargs=2, metavar=("HOST", "SOURCE"))
    opts = args.parse_args()
    if opts.plan:
        dump(opts.plan, DRIVER["postcard_plan"]())
    elif opts.mac:
        DRIVER["capture"](opts.mac, postcard=True)
    elif opts.archive:
        host, folder = opts.archive
        assert host in HOSTS
        print(archive(host, Path(folder), opts.captures / host))
    else:
        for host in HOSTS:
            print(host, grade(host, opts.captures / host))
