"""Compare public text controls, focus transitions and protected editing with SwiftUI."""
import argparse
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
FIELD = runpy.run_path(str(HERE / "verify-fields.py"))
WINDOWS = runpy.run_path(str(HERE / "verify-windows-fields.py"))
ROOT = FIELD["REFERENCE"]
WEB = EVIDENCE / "verification/fields/web.json"
ENGINES = {"chromium", "firefox", "webkit"}
STEPS = ("initial name fourth left pair shorten password mask more three select blocked-cut "
         "replace append erase submit previous").split()


def read(path):
    return json.loads(path.read_bytes())


def desktop():
    # Rebuild both sets of pixel and control observations from the PNGs and logs.
    for layout, states in [(ROOT, FIELD["STATES"]), (ROOT / "editing", FIELD["EDITING"])]:
        expected = read(layout / "results.json")
        for theme in ("light", "dark"):
            mac = FIELD["mac"](layout, theme, states)
            assert mac == expected[theme]
            folder = layout / "linux" / theme
            runs = FIELD["linux"](folder, theme, layout, states)
            assert runs == read(folder / "results.json")
            assert set(runs) == {"x11-1", "x11-2", "wayland-1", "wayland-2"}
            for row in runs.values():
                access = row["accessibility"]
                assert access["matched_roles_labels_and_focus"] == len(states)
                assert access["text_interface_states"] == {"name": len(states), "password": 0}
    win = ROOT / "ranges/windows/light"
    data = WINDOWS["grade"](win, ROOT / "ranges/light/swiftui")
    assert data == read(win / "results.json")
    assert len(data["plain"]) == 10 and len(data["password"]) == 3
    # The external AppKit reader verified the same public fields in Trail notes.
    client = EVIDENCE / "interaction/edit/macos"
    ax = read(client / "text-ax.json")
    keyboard = read(client / "direction.json")
    assert ax["protected"] is True and len(ax["title"]) == 3
    assert keyboard["offsets"] == [2, 3, 4, 5, 4, 3, 2]
    for i, (x, _, width, height) in enumerate(ax["title"]):
        left = x + ax["titleInset"]
        assert min(width, height) > 0
        for observed, expected in zip((left + width, left), keyboard["caret_x"][i:i+2], strict=True):
            assert abs(observed - expected) < 0.01
    print("Mac and Linux · 830 editing states, external AX and AT-SPI. Windows · 13 UIA ranges and masks.")


def check_web(row, native):
    assert set(row) == {"rects", "states", "blocked", "detached", "sameMask", "focus", "mask", "selection"}
    assert row["rects"] == [dict(x=56, y=y, width=304, height=24) for y in (71, 133)]
    assert list(row["states"]) == STEPS
    for step in STEPS:
        value, count, focused, span, _, actions = FIELD["STATES"][step]
        start, length = map(int, span.split("+"))
        assert row["states"][step] == [len(value), count, focused, start, length, actions], step
    assert row["blocked"] == [True]*5 and row["detached"] == [False]*5
    assert row["sameMask"] is True
    (name, old_password), (old_name, password) = row["focus"]
    assert min(name, password) >= 240 and old_name == old_password == 0
    selection, = row["selection"]
    error = FIELD["error"](selection, native["pair"]["selection_pt"])
    assert selection[1] > selection[0] and error <= 4, selection
    dots = row["mask"]
    assert len(dots) == len(native["three"]["mask_pt"]) == 3
    assert all(56 <= a < b <= 96 and 2 <= b-a <= 8 for a, b in dots)
    assert all(a[1] < b[0] for a, b in zip(dots, dots[1:]))
    # Web browsers own password glyphs. Measure, don't replace their native ink.
    return error, max(FIELD["error"](actual, [x, right]) for actual, (x, _, right, _) in
                      zip(dots, native["three"]["mask_pt"], strict=True))


def web(path):
    data = read(path)
    assert set(data["browsers"]) == ENGINES
    notes = read(EVIDENCE / "web/access.json")["browsers"]
    masks = read(EVIDENCE / "web/folder-access.json")["browsers"]
    baseline = read(ROOT / "results.json")
    for engine, runs in data["browsers"].items():
        assert set(runs) == {"version", "light", "dark"}
        assert masks[engine]["steps"]["masked"] == dict(target="Test code", utterances=["Test code password text."])
        profile = notes[engine]["steps"]["settings"]
        assert profile["target"] == "Profile" and any("Profile entry" in line for line in profile["utterances"])
        errors = [check_web(runs[t], baseline[t]["swiftui"]) for t in ("light", "dark")]
        print(engine, "34 states, max selection and mask edge differences in points", *map(max, zip(*errors)))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization so the comparisons are enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, help="grade a fresh browser run independently")
    args = parser.parse_args()
    if not args.web:
        desktop()
    web(args.web or WEB)
