#!/usr/bin/env python3
"""Check review artwork and text, focus, exact clipboard reads and destination outcomes."""
import numpy as np

from studio_capture import ROOT, ClientFrames, changes_at, read_rows, run, step_list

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


def artwork_area(tile, name, scale, *, archived=False):
    # The sample includes the original 68 pt tile, starting at (24, 333).
    palette = [(250, 144, 108), (255, 178, 125), (255, 243, 192), (196, 123, 112),
               (57, 105, 133), (18, 56, 81), (18, 84, 99), (23, 147, 152), (57, 181, 179)]
    mask = np.logical_or.reduce([abs(tile-color).max(2) < 9 for color in palette])
    area = float(mask.sum()) / scale**2
    if name in ("text", "url"):
        assert area <= 15, (name, area)
    elif archived:
        low, high = {"image": (3400, 4700), "icon": (1120, 1660)}[name]
        assert low <= area <= high, (name, area)
    else:
        assert 3200 <= area <= 64**2, (name, area)
        y, x = np.where(mask)
        bounds = (x.min(), y.min(), x.max()+1, y.max()+1)
        assert all(abs(pos/scale-goal) <= 1 for pos, goal in zip(bounds, (0, 2, 64, 66))), (name, bounds)
        # At (28, 387) the square icon includes the dark left shoreline.
        # A centered crop of the wide image shows open water here. Both
        # have the same footprint, so area alone misses a priority reversal.
        water = tile[54*scale:58*scale, 4*scale:8*scale]
        color = {"image": (23, 147, 152), "icon": (18, 84, 99)}[name]
        assert (abs(water-color).max(2) < 9).mean() >= 0.9, (name, water.mean((0, 1)))
    return area


def replay(folder, host, scale, *, archived=False):
    rows, conditions = read_rows(folder, host, STEPS)
    captures = ClientFrames(folder, host, scale, conditions=conditions)
    scale = captures.scale
    print(host, scale, flush=True)
    lines = (folder/"actions.tsv").read_text(encoding="utf-8").splitlines()
    assert [line.rstrip("\t") for line in lines] == [f"{mode}\t{outcome}\t{value}".rstrip("\t") for mode, outcome, value in ACTIONS.values()], lines
    frames, focus = {}, {}
    for row in rows:
        step = row["state"]
        panel = step.startswith("panel-")
        assert row["title"] == "Postcard" and row["windows"] == 1
        if host == "windows":
            assert row["size"] == [640, 480] and row["dpi"] == 96
        elif host != "mac":
            focus[step] = check_access(row, panel)
        frame = captures.read(step, 640, 480)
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
    artwork = {name: artwork_area(region("panel-"+name, 24, 333, 92, 401), name, scale, archived=archived)
               for name in ("image", "icon", "text", "url")}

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
    # Only the checked-in recording predates the 64 pt share tile. Never
    # reinterpret a failed current capture as an older run based on its pixels.
    archived = folder.resolve() == (ARCHIVE / host).resolve()
    if host == "linux":
        return {f"{name}/{scale}": replay(folder/name/str(scale), name, scale, archived=archived)
                for name in ("x11", "wayland") for scale in (1, 2)}
    return replay(folder, host, None if host == "mac" else 1, archived=archived)


if __name__ == "__main__":
    run(ARCHIVE, verify)
