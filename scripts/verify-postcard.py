#!/usr/bin/env python3
"""Check review artwork and text, focus, exact clipboard reads and destination outcomes."""
import numpy as np

from studio_capture import ROOT, changes_at, read_rows, rgb, run, step_list

ARCHIVE = ROOT / "evidence/interaction/postcard"
STEPS = step_list("postcard")
TEXT = "Meet at the jetty at 7 • bring tea & a map."
URL = "https://example.org/trails?bay=west&stop=jetty#sunset"
# One completion for each explicit choice, Escape and backdrop dismissal.
ACTIONS = {
    "declined": (0, "Cancelled", ""),
    "escaped": (0, "Cancelled", ""),
    "failed": (1, "Failed", ""),
    "outside": (1, "Cancelled", ""),
    "copied": (2, "Copied", TEXT),
    "cancelled": (3, "Cancelled", ""),
    "urlcopy": (3, "Copied", URL),
    "accepted": (3, "HandedOff", ""),
}
STATUS = {"Cancelled": (114, 83, 44), "Copied": (5, 113, 95),
          "HandedOff": (37, 80, 174), "Failed": (175, 56, 39)}


def check_access(row, panel):
    step, nodes = row["state"], row["controls"]
    assert not row["assisted"]
    choice = changes_at(STEPS, step, ("start", "Photo"), ("icon", "Icon"), ("text", "Text"), ("link", "Link"))
    assert [n["name"] for n in nodes if n.get("checked")] == [choice], step
    target = {"panel-cancel": "Cancel", "panel-text-cancel": "Cancel",
              "panel-copy": "Copy", "panel-text-copy": "Copy", "panel-link-copy": "Copy",
              "panel-choose": "Choose…", "panel-reverse": "Choose…", "panel-link-last": "Choose…"}.get(step, "Share")
    role = "dialog" if panel and target == "Share" else "button"
    actual = [(n["role"], n["name"]) for n in nodes if n["focused"]]
    assert actual == [(role, target)], (step, actual)
    controls = [n["name"] for n in nodes if n["role"] in ("dialog", "button", "push button") and n["enabled"]]
    assert controls == (["Share", "Share", "Cancel", "Copy", "Choose…"] if panel else ["Share"]), (step, controls)
    return role + " · " + target


def replay(folder, host, scale):
    print(host, scale, flush=True)
    rows, conditions = read_rows(folder, host, STEPS)
    lines = (folder/"actions.tsv").read_text(encoding="utf-8").splitlines()
    assert [line.rstrip("\t") for line in lines] == [f"{mode}\t{outcome}\t{value}".rstrip("\t") for mode, outcome, value in ACTIONS.values()], lines
    frames, focus = {}, {}
    for row in rows:
        step = row["state"]
        panel = step.startswith("panel-")
        assert row["title"] == "Postcard" and row["windows"] == 1
        if host == "mac":
            info = conditions[step+".png"]
            assert info["applicationActive"] and info["keyWindow"] and info["scale"] == scale
        elif host == "windows":
            assert row["size"] == [640, 480] and row["dpi"] == 96
        else:
            focus[step] = check_access(row, panel)
        frame = rgb(folder/(step+".png"))[32 if host == "mac" else 0:]
        assert frame.shape == (480*scale, 640*scale, 3), (step, frame.shape)
        frames[step] = frame
        # Distinguish a modal from a status change in the host.
        corner = frame[12*scale:24*scale, :14*scale].mean()
        assert (140 < corner < 185 if panel else corner > 230), (step, corner)

    def region(name, x, y, right, bottom):
        return frames[name][y*scale:bottom*scale, x*scale:right*scale].astype(np.int16)

    for name, (_, outcome, _) in ACTIONS.items():
        status = region(name, 480, 350, 614, 401)
        area = (abs(status-STATUS[outcome]).max(2) < 9).sum()/scale**2
        assert area > 860, (name, area)
    artwork = {}
    # Count the original postcard palette, excluding subpixel glyph edges.
    palette = [(250, 144, 108), (255, 178, 125), (255, 243, 192), (196, 123, 112),
               (57, 105, 133), (18, 56, 81), (18, 84, 99), (23, 147, 152), (57, 181, 179)]
    for name, low, high in [("image", 3400, 4700), ("icon", 1120, 1660), ("text", 0, 15), ("url", 0, 15)]:
        tile = region("panel-"+name, 24, 333, 92, 401)
        area = float(np.logical_or.reduce([abs(tile-color).max(2) < 9 for color in palette]).sum())/scale**2
        assert low <= area <= high, (name, area)
        artwork[name] = area

    def changed(a, b, box):
        diff = abs(region(a, *box)-region(b, *box)).max(2)
        return float((diff > 20).sum())/scale**2

    # The title follows metadata. Underneath it each pair keeps the same
    # underlying value even when the fallback glyph replaces its artwork.
    for a, b in [("panel-icon", "panel-text"), ("panel-image", "panel-url")]:
        assert changed(a, b, (108, 339, 410, 365)) > 190, (a, b)
        assert changed(a, b, (108, 370, 470, 396)) < 12, (a, b)
    assert changed("panel-text", "panel-url", (28, 345, 88, 386)) > 85
    assert changed("panel-text", "panel-url", (108, 370, 470, 396)) > 550
    for a, b in [("panel-image", "panel-again"), ("panel-icon", "panel-retry"), ("panel-url", "panel-final")]:
        assert changed(a, b, (24, 333, 475, 401)) < 18, (a, b)
    return dict(frames=len(frames), scale=scale, artworkAreaPt2=artwork, focus=focus,
                outcomes={s: r for s, (_, r, _) in ACTIONS.items()}, clipboardReads=2)


def verify(folder, host):
    if host == "linux":
        return {f"{name}/{scale}": replay(folder/name/str(scale), name, scale)
                for name in ("x11", "wayland") for scale in (1, 2)}
    return replay(folder, host, 1)


if __name__ == "__main__":
    run(ARCHIVE, verify)
