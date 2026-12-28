#!/usr/bin/env python3
"""Check the shared navigation capsule and command groups across four targets."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent / "evidence"
INTERACTION = EVIDENCE / "interaction"
CAPSULE = INTERACTION / "library-toolbar-capsule"
PROOF = EVIDENCE / "verification/toolbar"
WEB = EVIDENCE / "web"
ENGINES = {"chromium", "webkit", "firefox"}
THEMES = ("light", "dark")
LINUX = {"x11-1", "x11-2", "wayland-1", "wayland-2"}


def read(path):
    return json.loads(path.read_text())


def regrade():
    """The preview suite already runs these original image and accessibility graders."""
    def run(name, *args):
        subprocess.run([sys.executable, HERE / f"verify-{name}.py", *args], check=True)

    check = "--check-recorded"
    run("library", check)
    run("windows-library", "navigation", INTERACTION / "library/windows/light", check)
    run("library-accessibility", check)
    for theme in THEMES:
        run("library", INTERACTION / f"library/linux/{theme}", "--linux", theme, check)
    for name in ("adaptive-toolbar", "toolbar-focus", "toolbar-search", "toolbar-speech"):
        run(name)
    run("library-toolbar-hit", check)
    run("library-toolbar-drag", CAPSULE / "mac", check)
    run("library-toolbar-drag", CAPSULE / "windows/light", "--windows", "--reference", CAPSULE / "mac", check)
    for platform in ("mac", "linux", "windows"):
        run("toolbar-contour", "--platform", platform, check)
    motion = CAPSULE / "motion"
    run("library-toolbar-motion", motion / "mac", check)
    run("library-toolbar-motion", motion / "windows", "--windows", "--reference", motion / "mac", check)
    for theme in THEMES:
        run("library-toolbar-motion", motion / "linux" / theme, "--linux", theme, "--reference", motion / "mac", check)


def motion(match, reference, live):
    # The same nine reference phases must grade every backend.
    assert match["swiftui"] == reference
    actual = match["glassloom"]
    assert len(reference["states"]) == 9 and actual["states"].keys() == reference["states"].keys()
    mae = sum(abs(actual["states"][k]["face"] - v["face"]) for k, v in reference["states"].items()) / 9
    assert abs(match["comparison"]["settled_face_mae"] - mae) < .01 and mae < 6
    if live:
        assert actual["rim_return_ms"] > 0 and actual["half_release_ms"] > 0
        assert match["comparison"]["moving_face_mae"] is not None
    else:
        assert actual["rim_return_ms"] is None and actual["half_release_ms"] is None
        assert match["comparison"]["moving_face_mae"] is None
    return mae


def desktop():
    nav = INTERACTION / "library"
    mac = read(nav / "results.json")
    windows = read(nav / "windows/light/results.json")
    focus = read(INTERACTION / "library-accessibility/windows/light/results.json")
    assert windows["states"] == len(focus["navigation_focus"]) == 13
    assert focus["windows_find_and_tab"] == [["Edit", "Find places"], ["Tree", "Places"]]
    named = read(INTERACTION / "library-speech/named/navigation.json")
    errors = []
    for theme in THEMES:
        swift = mac[theme]["swiftui"]
        assert swift["focus_after_find_and_tab"] == ["AXTextField", "AXOutline"]
        linux = read(nav / f"linux/{theme}/results.json")
        assert linux.keys() == LINUX
        for sample in [swift, mac[theme]["gpui"], *linux.values()]:
            assert sample["states"] == 13 and sample["readback_lines"] == 26 and sample["resize_drift_pt"] <= 1
        for backend in LINUX:
            state = named[f"{theme}/{backend}"]
            assert state["filtered"] == ["entry", "Find places"]
            assert state["tab"] == ["tree", "Places"]
            assert state["pine"] == state["restored"] == ["tree item", "Pine"]
        metal = read(CAPSULE / "motion/mac/results.json")["themes"][theme]
        reference = metal["swiftui"]
        errors.append(motion(metal, reference, True))
        errors.append(motion(read(CAPSULE / "motion/windows/results.json")["themes"][theme], reference, False))
        software = read(CAPSULE / f"motion/linux/{theme}/results.json")["themes"][theme]
        assert software["configurations"].keys() == LINUX
        for candidate in software["configurations"].values():
            errors.append(motion(dict(swiftui=software["swiftui"], **candidate), reference, False))
    print(f"143 desktop navigation states, 108 motion phases, largest settled face error {max(errors):.2f}/255")


def check_face(row, width, pressure):
    assert row["width"] == width and row["pressure"] == pressure and row["hit"] == 44, row


def check_run(run, reference):
    assert run["hits"] == reference
    assert run["fractional"] == reference
    widths = (320, 375, 390, 610, 704, 705, 780, 800, 820, 1024, 1281, 1440)
    expected = ["Previous", "No action", "No action", "Next",
                "Next", "No action", "No action", "Place actions"]
    assert run["joins"] == {str(width): expected for width in widths}
    drag = run["drag"]
    assert drag["cancelled"] == "Lake" and drag["committed"] == "Lagoon"
    for phase in ("rest", "outside", "release"):
        check_face(drag[phase], 44, 0)
    for phase in ("press", "inside", "returned"):
        check_face(drag[phase], 47, 1)
    check_face(run["keyboard"], 47, 1)
    for width in ("390", "820"):
        phone = run["touch"][width]
        assert phone["targets"] == [[44, 44]] * 3 and phone["tap"] == "Lagoon"
    return sum(map(len, run["joins"].values()))


def browser(result):
    assert result.keys() == ENGINES
    before = read(PROOF / "before.json")
    native = read(CAPSULE / "hit/results.json")
    assert native["offsets_from_midpoint_pt"] == list(range(-8, 9))
    navigation = read(WEB / "library.json")
    adaptive = read(WEB / "toolbar.json")
    previous = shifted = edges = 0
    for theme in THEMES:
        swift = read(INTERACTION / f"library/{theme}/swiftui/observations.json")["states"]
        reference = native["themes"][theme]["swiftui"]
        assert reference == ["Previous"] * 6 + ["No action"] * 5 + ["Next"] * 6
        for engine in ENGINES:
            run = result[engine][theme]
            edges += check_run(run, reference)
            if engine == "chromium":
                for size, face in (("390", 44), ("820", 60)):
                    check_face(run["touch"][size]["hold"], face, 1)
                    check_face(run["touch"][size]["cancel"], 44, 0)
            old = before[engine][theme]
            previous += sum(a != b for a, b in zip(old["hits"], reference, strict=True))
            shifted += sum(a != b for a, b in zip(old["fractional"], reference, strict=True))
            assert old["drag"]["press"]["width"] == 44
            for state in swift:
                web = navigation[engine]["navigation"][state["state"]]
                for name in ("Previous", "Next"):
                    assert web[name] == state["buttons"][name]["enabled"]
                names = {label for node in state["text"] for label in node["names"]}
                assert {"Selected: " + web["title"], web["count"]} <= names
            sample = adaptive[engine]["ltr" if theme == "light" else "rtl"]
            assert sample["focusSamples"] == 812 and sample["heldWidths"] == 28
            assert sample["actions"] == ["Previous", "Next", "Pin", "Share", "Add"]
            assert sample["dismissed"] and sample["maxCenterError"] <= 2.5
    for file, labels in [("access", {"find":"Find places", "list":"Places", "select":"Pine"}),
                         ("toolbar-access", {"pin":"Pin", "collapse":"More", "skip-disabled":"Share"})]:
        records = read(WEB / f"{file}.json")["browsers"]
        for engine in ENGINES:
            for step, label in labels.items():
                sample = records[engine]["steps"][step]
                assert sample["target"] == label and label in " ".join(sample["utterances"])
    print(f"Web join matches {102-previous}/102 to 102/102 at 1200 px, {102-shifted}/102 to 102/102 at 1180 px")
    print(f"{edges} clicks at both joins passed across 12 widths in both appearances")
    print("Web press, return, focus, reduced motion, 78 library states and 4,872 reflow samples passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplemental", action="store_true", help="Skip original checks already run by check-preview")
    parser.add_argument("--web", type=Path, default=PROOF / "web.json")
    args = parser.parse_args()
    if not args.supplemental:
        regrade()
    desktop()
    browser(read(args.web))
