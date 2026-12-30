"""Check local HelpLink routing, focus and hit observations without initiating external help."""

import argparse
import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/verification/help-routing"
LABEL = "Calendar help"


def grade_nested(host, rows, trace):
    native = host == "swiftui"
    size = 44 if host == "touch" else 24
    calendar, session = LABEL, "Session help"
    # Focus targets also identify which layers should remain in the AX tree.
    steps = [
        ("start", None),
        ("click Calendar help", session),
        ("Escape", calendar),
        ("click Calendar help", session),
        ("click Session help", "Back"),
    ]
    if native:
        # Two Escapes left both SwiftUI popovers open on this host.
        steps += [("Escape", "Back"), ("held Escape", "Back"), ("Escape", "Back"),
                  ("AXPress Back", session), ("AXPress Done", calendar)]
    else:
        steps += [("Escape", session), ("held Escape", session), ("Escape", calendar)]
    steps += [("AXPress Calendar help", session), ("AXPress Session help", "Back"),
              ("AXPress Back", session), ("AXPress Done", calendar)]
    if not native:
        steps += [("Space", session), ("Tab", "Done"), ("Shift-Tab", session),
                  ("Space", "Back"), ("Tab", "Back"), ("Space", session),
                  ("Tab", "Done"), ("Space", calendar)]
    assert len(rows) == len(steps), host
    opened = []
    previous = None
    for row, (step, target) in zip(rows, steps):
        assert row["step"] == step, row
        if step.startswith(("click ", "AXPress ")) and step.endswith(" help"):
            opened.append(step.split(" ", 1)[1])
        elif step == "Space" and previous in (calendar, session):
            opened.append(previous)
        assert row["outer"] == opened.count(calendar) and row["inner"] == opened.count(session), row
        buttons = {calendar: [size, size]}
        if target in ("Back", "Done", session):
            buttons[session] = [size, size]
            buttons["Done"] = [56, 24] if native else [60, 28]
        if target == "Back":
            buttons["Back"] = [54, 24] if native else [208, 28]
        assert row["buttons"] == buttons, row
        focus = ["AXButton", target] if target else ["AXMenuButton", "Winter studio"]
        assert row["focus"] == (["AXWindow", "Almanac"] if native else focus), row
        previous = target
    assert trace == opened, (host, trace)


def grade_layers(folder):
    for host in ("swiftui", "desktop", "touch"):
        rows = json.loads((folder / f"nested-{host}.json").read_text())
        trace = (folder / f"nested-{host}.log").read_text().splitlines()
        grade_nested(host, rows, trace)
    print("Verified 54 nested Help checkpoints across SwiftUI and both Glassloom layouts.")


def grade_mac(host, width, rows):
    # AXPress again while open calls the same action. A mouse click in the
    # same location instead dismisses the panel without reopening it.
    steps = [
        ("start", False, 0),
        ("press", True, 1),
        ("press", True, 2),
        ("press-done", False, 2),
        ("click", True, 3),
        ("escape", False, 3),
        ("click", True, 4),
        ("click-done", False, 4),
        ("click", True, 5),
        ("click", False, 5),
    ]
    assert len(rows) == len(steps)
    for row, (step, opened, activations) in zip(rows, steps):
        assert row["step"] == step and row["activations"] == activations, row
        assert ("Done" in row) == opened, row
        assert row[LABEL] == rows[0][LABEL] and row[LABEL][2:] == [width, width]
        if opened:
            assert row["Done"] == rows[1]["Done"]
            assert row["doneCenterInApp"] == ["AXButton", "Done"], row
        if host == "swiftui":
            assert row["focus"] == ["AXWindow", "Almanac"]
        else:
            if step != "start":
                assert row["focus"] == ["AXButton", "Done" if opened else LABEL], row
            sibling = ["AXWindow", "Almanac"] if opened else ["AXCheckBox", "Desktop"]
            assert row["siblingHit"] == sibling, row
        if step == "click":
            assert row["hit"] == ["AXButton", LABEL], row
            assert row["hitX"] == (3 if activations == 4 else width / 2), row
        if step == "click-done":
            assert row["hit"] == ["AXButton", "Done"], row
        assert row["outside"] == [False] * 4, row
        assert row["inside"] == [True] * 4, row
        assert row["helpCenter"] == ["AXButton", LABEL], row


def grade_covered(rows):
    assert [row["step"] for row in rows] == ["start", "press", "press-done"]
    assert [row["activations"] for row in rows] == [0, 1, 1]
    for i, row in enumerate(rows):
        assert row[LABEL] == rows[0][LABEL] and row[LABEL][2:] == [24, 24]
        assert ("Done" in row) == (i == 1), row
        assert row["leading"] == ["AXWindow", "Almanac"], row
        assert row["trailing"] == ["AXButton", LABEL], row
        if i:
            assert row["focus"] == ["AXButton", "Done" if i == 1 else LABEL], row


FIRST = "https://example.invalid/notes"
SECOND = "https://example.invalid/second?view=map#top"


def grade_guide(host, report, trace, *, atspi=False, uia=False):
    link = host == "guide-link"
    assert report["name"] == "Field notes"
    roles = ("link", "button") if atspi else ("AXLink", "AXButton")
    if uia:
        roles = ("ControlType.Hyperlink", "ControlType.Button")
    assert report["role"] == roles[0 if link else 1]
    if not link:
        assert report["size"] == ([44, 44] if host == "guide-touch" else [24, 24])
    steps = [
        ("start", 0, 0, FIRST),
        ("second", 0, 1, SECOND),
        ("changed-release", 0, 1, SECOND),
        ("second-click", 1, 1, SECOND),
        ("first", 1, 2, FIRST),
        ("restored", 1, 3, SECOND),
        ("restored-release", 1, 3, SECOND),
        ("disabled", 1, 4, SECOND),
        ("enabled", 1, 5, SECOND),
        ("enabled-release", 1, 5, SECOND),
        ("repaint", 1, 6, SECOND),
        ("repaint-release", 2, 6, SECOND),
        ("press-during-hold", 3, 6, SECOND),
        ("press-release", 3, 6, SECOND),
        ("first-press", 4, 7, FIRST),
        ("space", 5, 7, FIRST),
        ("repeat", 5, 7, FIRST),
        ("replaced-repeat", 5, 8, SECOND),
        ("fresh-space", 6, 8, SECOND),
    ]
    expected = [
        "sample 7", f"opened {SECOND}", "sample 1", "sample 7", "sample 8", "sample 7",
        "sample 7", f"opened {SECOND}", f"opened {SECOND}", "sample 1", f"opened {FIRST}", f"opened {FIRST}",
        "sample 7", f"opened {SECOND}",
    ]
    if host == "guide-swiftui":
        steps, expected = steps[:1], []
    assert trace == ["link " + line for line in expected], (host, trace)
    assert len(report["steps"]) == len(steps)
    for row, (step, opens, samples, url) in zip(report["steps"], steps):
        assert row == dict(step=step, enabled=step != "disabled", opens=opens,
                           samples=samples, url=url if link else ""), (host, row)


def grade_calendar(rows, diameter):
    expected = [
        ("start", False, 0), ("press", True, 1), ("press-again", True, 2), ("done", False, 2),
        ("click", True, 3), ("escape", False, 3), ("leading-click", True, 4),
        ("click-done", False, 4), ("open", True, 5), ("dismiss", False, 5),
        ("reopen", True, 6), ("reinvoke", True, 7), ("escape-repeated", False, 7),
        ("retry", True, 8), ("space-done", False, 8),
    ]
    for row, (step, opened, count) in zip(rows, expected):
        focus = "other" if step == "start" else "done" if opened else "help"
        assert row == dict(step=step, opened=opened, focus=focus, activations=count,
                           role="ControlType.Button", size=[diameter, diameter]), row
    assert len(rows) == len(expected)


def grade_windows(folder):
    def load(name):
        return json.loads((folder / f"{name}.json").read_bytes())

    def trace(name):
        return (folder / f"{name}.log").read_text().splitlines()

    guides = ["guide-link", "guide-desktop", "guide-touch"]
    host = load("host")
    assert host["profiles"] == guides + ["calendar-desktop", "calendar-touch"]
    assert host["dpi"] == 96 and int(host["build"].split(".")[0]) >= 22000
    for name in guides:
        grade_guide(name, load(name), trace(name), uia=True)
    for name, width in (("calendar-desktop", 24), ("calendar-touch", 44)):
        grade_calendar(load(name), width)
        assert trace(name) == [LABEL] * 8
    print("Verified 54 routing steps and 30 calendar states via Windows UI Automation.")


def grade_contacts(folder):
    for profile, role, top in (("link", "AXLink", 42), ("desktop", "AXButton", 38), ("touch", "AXButton", 28)):
        lines = (folder / f"{profile}-tap.log").read_text().splitlines()
        events = [line for line in lines if line.startswith(("sample ", "link opened ", "replay "))]
        expected = []
        for i in range(9):
            expected.append(f"sample {i}")
            if i in (1, 5, 8):
                expected.append(f"link opened {FIRST}")
        assert events == expected + ["replay complete"], (profile, events)
        frames = [json.loads(line[3:])["Field notes"] for line in lines if line.startswith("ax ")]
        assert len(frames) == 10
        assert all(frame["role"] == role and frame["top"] == top for frame in frames)
    print("Verified direct taps, cancellation, AXPress during contact and fresh taps in all three layouts.")


def grade_guides(folder, *, backend=None):
    hosts = ["guide-link", "guide-desktop", "guide-touch"]
    if not backend:
        hosts.append("guide-swiftui")
    reports = {}
    for host in hosts:
        report = json.loads((folder / f"{host}.json").read_text())
        grade_guide(host, report, (folder / f"{host}.log").read_text().splitlines(), atspi=bool(backend))
        if backend:
            assert report["backend"] == backend, (host, backend)
            assert report["focused"] == ["space", "repeat", "replaced-repeat", "fresh-space"], host
            if backend == "wayland":
                view = report["wayland"]
                assert view["shell"] == "xdg_shell", view
                assert (view["client"]["width"], view["client"]["height"]) == (360, 340), view
            reports[host] = report
    if not backend:
        print("Verified 54 guide and link routing steps via Mac AX.")
    return reports


def grade_linux(x11, wayland):
    # Both sets of event logs must independently match the precise sequence
    # of URLs above, even if the two backends regress in the same way.
    first = grade_guides(x11, backend="x11")
    second = grade_guides(wayland, backend="wayland")
    digest = first["guide-link"]["binary"]
    assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
    for host, report in first.items():
        assert report["binary"] == second[host]["binary"] == digest, (host, "mixed builds")
        assert report["size"] == second[host]["size"], (host, "different hit frames")


def grade(folder, web):
    for host, width in (("swiftui", 24), ("glassloom", 24), ("glassloom-touch", 44)):
        assert (folder / f"{host}.log").read_text().splitlines() == [LABEL] * 5
        grade_mac(host, width, json.loads((folder / f"{host}.json").read_text()))

    grade_covered(json.loads((folder / "glassloom-covered.json").read_text()))
    runs = json.loads(web.read_text())["runs"]
    assert [(r["engine"], r["touch"]) for r in runs] == [
        (engine, touch)
        for engine in ("chromium", "webkit", "firefox")
        for touch in (False, True)
    ]
    for run in runs:
        size = 44 if run["touch"] else 24
        assert run["width"] == run["height"] == size
        assert run["steps"] == [
            ["Enter", "Space"],
            ["pointer", "Escape"],
            ["Space", "pointer"],
        ]
        assert run["calls"] == ["open", "done", "open", "escape", "open", "done"]
    print("Verified 12 local help cycles, a half-covered Mac opener and 18 Web cycles.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions to verify Help routing")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mac", type=Path, default=ARCHIVE)
    parser.add_argument("--nested", type=Path, default=ARCHIVE / "nested")
    parser.add_argument("--web", type=Path, default=ARCHIVE / "web.json")
    parser.add_argument("--guides", type=Path, default=ARCHIVE)
    parser.add_argument("--contacts", type=Path, default=ARCHIVE)
    parser.add_argument("--linux", type=Path, help="X11 guide replay")
    parser.add_argument("--wayland", type=Path,
                        help="Wayland guide replay from the same Linux build")
    parser.add_argument("--windows", type=Path, default=ARCHIVE / "windows")
    args = parser.parse_args()
    if bool(args.linux) != bool(args.wayland):
        parser.error("Supply both --linux and --wayland from the same build")
    grade_layers(args.nested)
    grade_windows(args.windows)
    grade_contacts(args.contacts)
    grade_guides(args.guides)
    grade_linux(args.linux or ARCHIVE / "linux", args.wayland or ARCHIVE / "linux/wayland")
    print("Verified 54 guide steps and keyboard focus per display via X11 and native Wayland AT-SPI.")
    grade(args.mac, args.web)
