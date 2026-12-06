#!/usr/bin/env python3
"""Compare a moving confirmation over a stationary review sheet at 2×."""
import argparse
import json
from pathlib import Path

import numpy as np

from sheet_recording import frames, video

# Focus, reviews opened, child cancellations, child confirmations, parent cancellations.
EXPECTED = dict(parent=(2, 0, 0, 0, 0), review=(3, 0, 0, 0, 0), child=(2, 1, 0, 0, 0),
                back=(3, 1, 1, 0, 0), reopen=(2, 2, 1, 0, 0), apply=(3, 2, 1, 1, 0),
                close=(1, 2, 1, 1, 1))
MOVES = ("child", "back", "reopen", "apply")
ENTER = ("child", "reopen")
MS = np.arange(0, 401, 10)


class Run:
    def __init__(self, path, theme, reduced, pack=None, baseline=False):
        data = json.loads((path/"timeline.json").read_text())
        self.os = data["os"]
        assert data["scale"] == 2 and data["dark"] == (theme == "dark") and data["key"]
        assert data["reduceMotion"] == reduced and not (data["increaseContrast"] or data["reduceTransparency"])
        assert [e["name"] for e in data["events"]] == list(EXPECTED)
        self.events = {e["name"]: e for e in data["events"]}
        self.times = np.array(data["frames_ms"])
        assert np.all(np.diff(self.times) > 0)
        self.ids, self.pixels = frames(path, data, pack)
        self.measure_copy()
        self.focus = {}
        for name, e in self.events.items():
            receipt = tuple(e[k] for k in ("focus", "reviews", "declined", "applied", "cancelled"))
            assert receipt == EXPECTED[name] and e["opens"] == 1 and e["key"], (path, e)
            assert e["open"] == (name != "close") and e["reviewing"] == (name in ENTER)
            last = e["changes"][-1]
            assert last["focus"] == e["focus"]
            if path.name == "swiftui":
                assert last["depth"] == int(e["open"]) + int(e["reviewing"]), e
            if name not in MOVES:
                continue
            times = self.times-e["ms"]
            assert times[0] < -100 and times[-1] > 500
            ids = self.index(name, MS)
            backdrop = self.pixels[ids, 20, 320].astype(int)
            assert np.ptp(backdrop, axis=0).max() <= 2, (path, name, "double dimming")
            ink = self.ink[ids]
            hidden, shown = (ink[0], ink[-1]) if name in ENTER else (ink[-1], ink[0])
            assert hidden < .1 and shown > .85, (path, name, hidden, shown)
            travel = self.rise[ids][ink > .3]
            if reduced or baseline:
                assert np.abs(travel).max() <= 1, (path, name, travel)
            else:
                assert travel.max() > 20 and np.any((ink > .2) & (self.parent[ids] > .2)), (path, name)
            # Follow the top stroke of the destination ring. A moving blue
            # default action also crosses this line, but has a stronger blue.
            indices = np.flatnonzero((times >= 0) & (times <= 500))
            x = 354 if name in ENTER else 497
            colors = self.pixels[self.ids[indices], 341, x].astype(int)
            blue = colors[:, 2]-colors[:, 0]
            missing = np.flatnonzero((blue < 60) | (blue > 135))
            first = missing[-1]+1 if len(missing) else 0
            assert first < len(indices), (path, name, "missing destination ring")
            self.focus[name] = dict(ring_ms=round(float(times[indices[first]]), 1),
                                    observed_ms=round(last["ms"], 1))

    def index(self, name, ms):
        return self.ids[np.searchsorted(self.times, self.events[name]["ms"]+ms, side="right")-1]

    def measure_copy(self):
        # Both messages are visible during travel. Remove the stationary parent
        # from each candidate before matching the child's signed glyph edges.
        edges = np.diff(self.pixels[:, 158:257, 290:460:2, 1].astype(np.float32), axis=-1)
        parent = edges[self.index("review", 500)]
        child = edges[self.index("child", 500), 66:]
        norm = np.linalg.norm(parent)
        assert norm > 0 and np.linalg.norm(child) > 0
        unit = parent/norm
        weight = (edges*unit).sum((1, 2))
        residual = edges-weight[:, None, None]*unit
        windows = np.lib.stride_tricks.sliding_window_view
        cross = np.einsum("txk,kx->t", windows(unit, 33, axis=0), child)
        matches = np.einsum("ntxk,kx->nt", windows(residual, 33, axis=1), child)
        matches /= np.sum(child**2)-cross**2
        row = matches.argmax(axis=1)
        self.rise = (66-row)/2
        self.ink = matches.max(axis=1)
        self.parent = (weight-cross[row]*self.ink)/norm
        self.lower = self.pixels[:, 422:428, 120:220, :].mean(axis=(1, 2))


def compare(a, b, reduced, baseline=False):
    assert a.os == b.os
    stops = {}
    for name in MOVES:
        x, y = a.index(name, MS), b.index(name, MS)
        visible = (a.ink[x] > .3) & (b.ink[y] > .3)
        assert visible.any()
        def error(left, right):
            return round(float(np.abs(left-right).mean()), 3)
        stops[name] = dict(travel_mae_pt=error(a.rise[x][visible], b.rise[y][visible]),
                           child_ink_mae=error(a.ink[x], b.ink[y]), parent_ink_mae=error(a.parent[x], b.parent[y]),
                           edge_mae=error(a.lower[x], b.lower[y]),
                           ring_error_ms=round(abs(a.focus[name]["ring_ms"]-b.focus[name]["ring_ms"]), 1),
                           swiftui=a.focus[name], gpui=b.focus[name])
    result = {k: round(float(np.mean([s[k] for s in stops.values()])), 3)
              for k in ("travel_mae_pt", "child_ink_mae", "parent_ink_mae", "edge_mae", "ring_error_ms")}
    if not baseline:
        assert result["travel_mae_pt"] < (1 if reduced else 4), result
        assert max(result["child_ink_mae"], result["parent_ink_mae"]) < .18, result
        assert result["ring_error_ms"] < (80 if reduced else 50), result
    return dict(**result, stops=stops)


def verify(root, theme, reduced, pack):
    a, b = [Run(root/theme/app, theme, reduced, pack/theme/app if pack else None)
            for app in ("swiftui", "gpui")]
    result = dict(os=a.os, **compare(a, b, reduced))
    previous = root.parent/"baseline"/theme/"gpui"
    if not reduced and (previous/"timeline.json").exists():
        archive = pack.parent/"baseline"/theme/"gpui" if pack and root.name == "standard" else None
        old = Run(previous, theme, False, archive, baseline=True)
        result["previous"] = compare(a, old, False, True)
        for key in ("child_ink_mae", "parent_ink_mae", "ring_error_ms"):
            assert result[key] < result["previous"][key], (key, result)
    return result, (a, b)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--system-reduced", action="store_true")
    mode.add_argument("--paired", action="store_true")
    parser.add_argument("--pack", type=Path, help="Save raw frames as lossless atlases")
    parser.add_argument("--video", action="store_true", help="Rebuild half-speed clips with --paired")
    args = parser.parse_args()
    if args.video and not args.paired:
        parser.error("--video requires --paired")
    output = {}
    for theme in ("light", "dark"):
        if args.paired:
            output[theme] = {}
            pairs = []
            for name in ("standard", "reduced"):
                output[theme][name], pair = verify(args.root/name, theme, name == "reduced",
                                                  args.pack/name if args.pack else None)
                pairs.append(pair)
            if args.video:
                video((args.pack or args.root)/theme, pairs, (
                    ("child", "Open the confirmation"), ("back", "Escape returns to Review"),
                    ("reopen", "Reopen the confirmation"), ("apply", "Return applies Reset")
                ), ("child", 19))
        else:
            output[theme], _ = verify(args.root, theme, args.system_reduced, args.pack)
    ((args.pack or args.root)/"results.json").write_text(json.dumps(output, indent=2)+"\n")
    print("Nested motion checks passed", args.root)
