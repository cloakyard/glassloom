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
INTERRUPTED = {
    "parent": EXPECTED["parent"], "review": EXPECTED["review"],
    "early": (3, 1, 1, 0, 0), "child": (2, 2, 1, 0, 0), "rapid": (2, 3, 2, 0, 0),
    "back": (3, 3, 3, 0, 0), "early-late": (3, 4, 4, 0, 0),
    "reopen": (2, 5, 4, 0, 0), "rapid-late": (2, 6, 5, 0, 0),
    "apply": (3, 6, 5, 1, 0), "close": (1, 6, 5, 1, 1),
}
TURNS = ("early", "rapid", "early-late", "rapid-late")


class Run:
    def __init__(self, path, theme, reduced, pack=None, baseline=False, interrupts=False):
        expected = INTERRUPTED if interrupts else EXPECTED
        self.moves = TURNS if interrupts else MOVES
        self.ms = np.arange(0, 801 if interrupts else 401, 10)
        data = json.loads((path/"timeline.json").read_text())
        self.os = data["os"]
        assert data["scale"] == 2 and data["dark"] == (theme == "dark") and data["key"]
        assert data["reduceMotion"] == reduced and not (data["increaseContrast"] or data["reduceTransparency"])
        assert [e["name"] for e in data["events"]] == list(expected)
        self.events = {e["name"]: e for e in data["events"]}
        self.times = np.array(data["frames_ms"])
        assert np.all(np.diff(self.times) > 0)
        self.ids, self.pixels = frames(path, data, pack)
        self.measure_copy()
        self.focus = {}
        for name, e in self.events.items():
            receipt = tuple(e[k] for k in ("focus", "reviews", "declined", "applied", "cancelled"))
            assert receipt == expected[name] and e["opens"] == 1 and e["key"], (path, e)
            assert e["open"] == (name != "close") and e["reviewing"] == (name in ENTER or name.startswith("rapid"))
            last = e["changes"][-1]
            assert last["focus"] == e["focus"]
            if path.name == "swiftui":
                assert last["depth"] == int(e["open"]) + int(e["reviewing"]), e
            if interrupts:
                assert e["layers"] == e["places"] == 0, (path, e)
                assert last["reviewing"] == e["reviewing"]
            if name not in self.moves:
                continue
            times = self.times-e["ms"]
            end = 800 if interrupts else 500
            assert times[0] < -100 and times[-1] > end
            ids = self.index(name, self.ms)
            backdrop = self.pixels[ids, 20, 320].astype(int)
            assert np.ptp(backdrop, axis=0).max() <= 2, (path, name, "double dimming")
            ink = self.ink[ids]
            if interrupts:
                intermediate = self.check_turn(path, e, ids, reduced)
            else:
                hidden, shown = (ink[0], ink[-1]) if name in ENTER else (ink[-1], ink[0])
                assert hidden < .1 and shown > .85, (path, name, hidden, shown)
            travel = self.rise[ids][ink > .3]
            if reduced or baseline:
                assert np.abs(travel).max() <= 1, (path, name, travel)
            else:
                assert travel.max() > 20 and np.any((ink > .2) & (self.parent[ids] > .2)), (path, name)
            # Follow the top stroke of the destination ring. A moving blue
            # default action also crosses this line, but has a stronger blue.
            indices = np.flatnonzero((times >= 0) & (times <= end))
            x = 354 if e["reviewing"] else 497
            colors = self.pixels[self.ids[indices], 341, x].astype(int)
            blue = colors[:, 2]-colors[:, 0]
            missing = np.flatnonzero((blue < 60) | (blue > 135))
            first = missing[-1]+1 if len(missing) else 0
            assert first < len(indices), (path, name, "missing destination ring")
            self.focus[name] = dict(ring_ms=round(float(times[indices[first]]), 1),
                                    observed_ms=round(last["ms"], 1))

            if interrupts:
                assert missing.size and times[indices[first]] > e["followup_ms"], (path, name)
                # During re-entry Reset crosses the Review ring. Only sample
                # the intermediate ring while its own text is fully visible.
                other_x = 497 if e["reviewing"] else 354
                other = self.parent if e["reviewing"] else self.ink
                colors = self.pixels[self.ids[indices], 341, other_x].astype(int)
                blue = colors[:, 2]-colors[:, 0]
                ring = np.flatnonzero((blue >= 60) & (blue <= 135) & (other[self.ids[indices]] > .85))
                assert ring.size and ring[0] < first, (path, name, "missing intermediate ring")
                self.focus[name].update(posted_ms=round(e["followup_ms"], 1),
                                        intermediate_ms=round(intermediate, 1),
                                        intermediate_ring_ms=round(float(times[indices[ring[0]]]), 1))

    def check_turn(self, path, e, ids, reduced):
        name = e["name"]
        delay = 210 if name.endswith("-late") else 90
        assert delay-5 <= e["followup_ms"] < delay+40, (path, e)
        # The same destination is visible at both ends. Require a full visit
        # to the other sheet between them, in the pixels and in the focus log.
        child = e["reviewing"]
        start, middle = (2, 3) if child else (3, 2)
        changes = e["changes"]
        focused = [c for c in changes if c["focus"]]
        assert [c["focus"] for c in focused] == [start, middle, start], (path, e)
        assert [c["reviewing"] for c in focused] == [child, not child, child], (path, e)
        assert (focused[1]["ms"] < e["followup_ms"]) == reduced, (path, e)
        if path.name == "swiftui":
            assert all(c["depth"] in (1, 2) and not c["hostKey"] for c in changes)
        destination, other = (self.ink[ids], self.parent[ids]) if child else (self.parent[ids], self.ink[ids])
        assert destination[0] > .85 and destination[-1] > .85
        assert other[0] < .1 and other[-1] < .1
        assert np.any((destination < .1) & (other > .85)), (path, name, "missing intermediate sheet")
        if not reduced:
            # Both legs must travel, even when Escape arrives early.
            peak = np.argmax(other)
            for leg in (ids[:peak], ids[peak:]):
                assert np.any((self.ink[leg] > .25) & (self.rise[leg] > 15)), (path, name, "missing leg")

        return focused[1]["ms"]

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
    for name in a.moves:
        x, y = a.index(name, a.ms), b.index(name, b.ms)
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
    if a.moves == TURNS:
        result["intermediate_ring_error_ms"] = round(float(np.mean([
            abs(s["swiftui"]["intermediate_ring_ms"]-s["gpui"]["intermediate_ring_ms"])
            for s in stops.values()])), 3)
    if not baseline:
        assert result["travel_mae_pt"] < (1 if reduced else 4), result
        assert max(result["child_ink_mae"], result["parent_ink_mae"]) < .18, result
        assert result["ring_error_ms"] < (80 if reduced else 50), result
    return dict(**result, stops=stops)


def verify(root, theme, reduced, pack, interrupts):
    a, b = [Run(root/theme/app, theme, reduced, pack/theme/app if pack else None, interrupts=interrupts)
            for app in ("swiftui", "gpui")]
    result = dict(os=a.os, **compare(a, b, reduced))
    previous = root.parent/"baseline"/theme/"gpui"
    if interrupts:
        result["checkpoints"] = len(a.events)
        result["counts"] = {key: a.events["close"][key] for key in
                            ("opens", "reviews", "declined", "applied", "cancelled", "places", "layers")}
    if not reduced and (previous/"timeline.json").exists():
        archive = pack.parent/"baseline"/theme/"gpui" if pack and root.name == "standard" else None
        old = Run(previous, theme, False, archive, baseline=not interrupts, interrupts=interrupts)
        result["previous"] = compare(a, old, False, True)
        keys = ("ring_error_ms",) if interrupts else ("child_ink_mae", "parent_ink_mae", "ring_error_ms")
        for key in keys:
            assert result[key] < result["previous"][key], (key, result)
    return result, (a, b)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--system-reduced", action="store_true")
    mode.add_argument("--paired", action="store_true")
    parser.add_argument("--interrupts", action="store_true", help="Check paired Escape and Space keys")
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
                                                  args.pack/name if args.pack else None, args.interrupts)
                pairs.append(pair)
            if args.video and args.interrupts:
                video((args.pack or args.root)/theme, pairs, (
                    ("early", "Escape during entry  /  90 ms"), ("rapid", "Space during exit  /  90 ms"),
                    ("early-late", "Escape during entry  /  210 ms"), ("rapid-late", "Space during exit  /  210 ms")
                ), ("early", 19), frame_count=54)
            elif args.video:
                video((args.pack or args.root)/theme, pairs, (
                    ("child", "Open the confirmation"), ("back", "Escape returns to Review"),
                    ("reopen", "Reopen the confirmation"), ("apply", "Return applies Reset")
                ), ("child", 19))
        else:
            output[theme], _ = verify(args.root, theme, args.system_reduced, args.pack, args.interrupts)
    ((args.pack or args.root)/"results.json").write_text(json.dumps(output, indent=2)+"\n")
    print("Nested motion checks passed", args.root)
