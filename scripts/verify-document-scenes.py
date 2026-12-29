#!/usr/bin/env python3
"""Replay document preparation, window lifetime and alert actions in Writing Desk."""

import argparse
import json
import runpy
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
rgb = runpy.run_path(str(ROOT / "scripts/studio_capture.py"))["rgb"]
ARCHIVE = ROOT / "evidence/verification/document-scenes"
DESK, ONE, TWO = "Writing Desk", "Draft 1", "Draft 2"
TOOLS, REVIEW, CLEAR = "Desk Tools", "Review drafts", "Clear reviews"
SIZES = {
    DESK: (540, 340),
    ONE: (480, 300),
    TWO: (480, 300),
    TOOLS: (360, 222),
    REVIEW: (420, 260),
    CLEAR: (420, 260),
}


def steps():
    original = (ROOT / "ports/studio.steps").read_text().splitlines()
    for line in original:
        step, title, count, action = line.split(":")
        yield step, title, int(count), action.replace(",", " ")
        if step == "again":
            for name, event in [
                ("disabled", "ctrl-p"),
                ("disabledTap", "110 96"),
                ("disabledKey", "ctrl-n"),
                ("enabled", "ctrl-p"),
                ("prime", "ctrl-k"),
                ("decline", "110 96"),
                ("press", "hold 110 96"),
                ("outside", "move 197 124"),
                ("abort", "release"),
            ]:
                yield name, DESK, 1, event
    yield "deleteAsk", CLEAR, 2, "ctrl-d"
    yield "deleteClick", DESK, 1, "268 169"
    yield "reviewAgain", REVIEW, 2, "ctrl-r"
    yield "reviewClick", DESK, 1, "210 144"
    yield "deleteCancel", CLEAR, 2, "ctrl-d"
    yield "safe", DESK, 1, "146 169"
    yield "returnOne", ONE, 2, "ctrl-1"
    yield "selectOne", ONE, 2, "ctrl-a"
    yield "emptyOne", ONE, 2, "backspace"
    yield "unsaved", DESK, 2, "ctrl-l"
    yield "minimized", ONE, 2, "minimize"
    yield "restored", DESK, 2, "140 241"
    yield "closedDesk", ONE, 1, "native-close"
    yield "relaunch", DESK, 2, "140 241"
    yield "stillEdited", ONE, 2, "ctrl-1"
    yield "undoOne", ONE, 2, "ctrl-z"
    yield "last", DESK, 1, "ctrl-w"


def postcard_steps():
    yield "start", ""
    for mode, key in [("image", "p"), ("icon", "i"), ("text", "t"), ("url", "l")]:
        if mode != "image":
            yield mode, key
        yield "panel-" + mode, "580 38" if mode in ("image", "url") else "space"
        yield "cancel-" + mode, "escape"


def postcard_plan():
    return [dict(mode="postcard", postcard=True, width=640, height=480,
                 steps=[f"{step} {action}".strip() for step, action in postcard_steps()],
                 front={step: "Postcard" for step, _ in postcard_steps()}, titles=["Postcard"])]


def plan():
    return [
        {
            "mode": "studio",
            "studio": True,
            "width": 540,
            "height": 340,
            "steps": [f"{name} {action}".strip() for name, _, _, action in steps()],
            "front": {name: title for name, title, _, _ in steps()},
            "titles": list(SIZES),
        }
    ]


def capture(out, *, postcard=False, shapes=None, inherited=False):
    import os
    import subprocess
    import tempfile

    inspector = runpy.run_path(str(ROOT / "scripts/inspect-macos.py"))
    native = ROOT / "reference/interaction"
    src = "crates/glassloom/examples/"
    _, files = inspector["sources"](
        {
            src + "studio_replay.rs": native / "StudioReplay.rs",
            src + "studio/scene.rs": ROOT / src / "studio/scene.rs",
            src + "shapes/inherited.rs": ROOT / src / "shapes/inherited.rs",
            src + "shapes/masks.rs": ROOT / src / "shapes/masks.rs",
            src + "shapes/masks/layout.rs": ROOT / src / "shapes/masks/layout.rs",
            src + "postcard/scene.rs": ROOT / src / "postcard/scene.rs",
        }
    )
    for source in ("EdgeAppearance.m", "ControlPeers.m"):
        files["crates/glassloom/src/button_access.m"] += b"\n" + (native / source).read_bytes()
    # Share the peer and input functions only. The normal replay entry point
    # requires the hidden inspector renderer, which cannot own a key window.
    helpers, marker, _ = (native / "ControlReplay.rs").read_bytes().partition(b"pub fn replay<")
    assert marker, "Missing ControlReplay entry point"
    files[src + "control_replay.rs"] = helpers
    inputs = "\n".join(f"{name}:{action.replace('ctrl-', 'cmd-')}" for name, _, _, action in steps())
    if postcard:
        inputs = "\n".join(f"{name}:{action}" for name, action in postcard_steps())
    if shapes is not None:
        inputs = "\n".join(f"{name}:{action}" for name, action in shapes)
    study = "shapes" if shapes is not None else "postcard" if postcard else "studio"
    if inherited:
        study = "inherited"
    out = out.resolve()
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as stage:
        root = Path(stage)
        inspector["sync"](
            root,
            {
                k: v
                for k, v in files.items()
                if k.startswith("crates/") or k in ("Cargo.lock", "Cargo.toml")
            },
        )
        (root / ".deps").symlink_to(ROOT / ".deps", target_is_directory=True)
        (root / "src").mkdir()
        (root / "src/main.rs").write_text("fn main() {}\n")
        command = [
            "cargo",
            "build",
            "--locked",
            "--quiet",
            "-p",
            "glassloom",
            "--example",
            "studio_replay",
            "--message-format=json-render-diagnostics",
        ]
        messages = subprocess.check_output(command, text=True, cwd=root).splitlines()
        (binary,) = [
            m["executable"]
            for m in map(json.loads, messages)
            if m.get("executable") and m["target"]["name"] == "studio_replay"
        ]
        (out / "host.txt").write_bytes(
            subprocess.check_output(["sw_vers"]) + subprocess.check_output(["xcodebuild", "-version"])
        )
        for theme in ("light", "dark"):
            dest = out / theme
            dest.mkdir()
            env = dict(os.environ, GLASS_REPLAY_TEXT_PEERS="1", GLASS_REPLAY_KEY_WINDOW="1")
            rows = subprocess.check_output(
                [binary, theme, inputs, f"--{study}-study"], env=env, cwd=dest, timeout=140
            )
            (dest / "states.json").write_bytes(rows.splitlines()[-1] + b"\n")
            if inherited:
                (dest / "app.log").write_bytes(rows)


TITLE = {
    "cut": "",
    "first": "",
    "second": "Lake",
    "replace": "Lake",
    "undo": "Lake",
    "emptyOne": "",
    "minimized": "",
    "closedDesk": "",
    "stillEdited": "",
}
STRENGTH = {"panel": 0.5, "raised": 0.5, "maximum": 1, "minimum": 0, "tuned": 1, "shown": 1}
DISABLED = {"disabled", "disabledTap", "disabledKey"}
EARLY = {"start", "again", *DISABLED, "enabled", "prime", "decline", "press", "outside", "abort"}
CATALOG = ROOT / "evidence/interaction/apple-27/catalog"
THEMES = ("light", "dark")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def references():
    before = read(ARCHIVE / "mac-utility-before.json")
    assert before["step"] == "panel"
    levels = {w["title"]: w["level"] for w in before["native"]}
    assert levels == {DESK: 0, TOOLS: 0}
    results = {"priorMacWindowLevels": levels}
    cases = ("testGlassButton", "testDocumentPreparation", "testDocumentScene", "testDialogs")
    for device in ("iPhone", "iPad"):
        folder = CATALOG / "0.3/sequence"
        log = read(folder / f"{device}.json")
        trace = read(folder / f"{device}-states.json")
        assert trace["os"].startswith("Version 27.")
        for theme in THEMES:
            tested = log["modes"][theme]["tests"]
            assert all(tested[case] == "Passed" for case in cases)
            compared = [
                row["state"] for row in trace["attempts"][0]["compared"] if row["appearance"] == theme
            ]
            for state in (
                "testDocumentPreparation Cancelled preparation",
                "testDocumentPreparation Document launch",
                "testDocumentScene Initial document",
                "testDocumentScene Changed document",
                "testDialogs Confirmation dialog",
            ):
                if theme == "light" or not state.startswith("testDocumentScene"):
                    assert state + ".png" in compared
        results[device] = {
            "os": trace["os"],
            "input": log["input"],
            "tests": cases,
            "appearances": THEMES,
        }
    for theme in THEMES:
        data = read(CATALOG / "windows" / f"{theme}.json")
        assert data["appearance"] == theme
        rows = data["steps"]
        assert len(rows) == 13
        assert (
            len({r["desk"] for r in rows[1:11]}) == 1 and "desk" not in rows[11] and "desk" in rows[12]
        )
        assert [r["step"] for r in rows if r.get("minimized")] == ["minimize"]
        assert [r["key"] for r in rows] == ["catalog" if i in (0, 3, 11) else "desk" for i in range(13)]
        assert [r["strength"] for r in rows if "tools" in r] == [50, 50, 100, 100]
        assert rows[5]["tools"] == rows[6]["tools"] == rows[7]["tools"]
        assert data["roles"]["tools"]["level"] == 3 and data["roles"]["tools"]["hidesOnDeactivate"]
        assert all(
            not c["enabled"] and not c["menuEnabled"]
            for r in rows
            for c in data["controls"][r["controls"]].values()
        )
        # The original fixture mounted the explicit toggles before their
        # targets were ready. Compare actions against the late-mounted run.
        late = read(ARCHIVE.parent / "window-visibility" / f"{theme}.json")
        assert late["appearance"] == theme and late["os"] == data["os"]
        controls = {r["action"]: r for r in late["steps"]}
        assert len(controls) == len(late["steps"]) == 15
        for row in controls.values():
            for target in ("desk", "tools"):
                command = row[target]
                assert command["enabled"] and command["menuEnabled"]
                assert command["button"] == command["menu"]
        for action, verb in (
            ("button hide tools", "Show"),
            ("menu show tools", "Hide"),
            ("menu hide tools", "Show"),
            ("button show tools", "Hide"),
            ("close tools", "Show"),
            ("button reopen tools", "Hide"),
        ):
            assert controls[action]["tools"]["button"] == f"{verb} Desk Tools"
        assert controls["minimize desk"]["desk"]["button"] == "Show Writing Desk"
        restored = controls["menu restore desk"]
        assert restored["restoredSameWindow"] and restored["desk"]["button"] == "Hide Writing Desk"
        results["mac-" + theme] = {
            "os": data["os"],
            "states": len(rows),
            "earlyVisibilityCommands": "disabled",
            "lateVisibilityStates": len(controls),
        }
    return results


def identity(rows, host):
    assert len(rows) == 63 and [r["step"] for r in rows] == [s for s, *_ in steps()]
    ids = {}
    for row, (name, title, count, _) in zip(rows, steps()):
        status = row["status"]
        if host == "linux" and name == "minimized":
            count = 1  # xdotool counts only mapped windows.
        assert status["title"] == title and status["windows"] == count, (name, status)
        assert status["window"]
        ids[name] = status["window"]
        if host == "mac":
            native = row["native"]
            assert len(native) == count and len({w["number"] for w in native}) == count
            assert [w["title"] for w in native if w["key"]] == [title]
            assert [w["title"] for w in native if w["minimized"]] == (
                [DESK] if name == "minimized" else []
            )
            for w in native:
                assert w["level"] == (3 if w["title"] == TOOLS else 0)
                if w["title"] == TOOLS:
                    assert w["hidesOnDeactivate"] is True
    grouped = [
        name for name, title, *_ in steps() if title == DESK and name not in ("relaunch", "last")
    ]
    for names in [
        grouped,
        *(
            s.split()
            for s in (
                "relaunch last",
                "draft select cut first restore reuse remaining",
                "second replace paste undo redo save back",
                "reopen clean",
                "panel raised maximum minimum tuned",
                "review once",
                "destructive blocked",
                "returnOne selectOne emptyOne minimized closedDesk stillEdited undoOne",
            )
        ),
    ]:
        assert len({ids[s] for s in names}) == 1, names
    for other in ("second", "reopen"):
        assert len({ids["start"], ids["draft"], ids[other]}) == 3
    for name, title, *_ in steps():
        if title != DESK and name not in ("closedDesk", "stillEdited", "undoOne"):
            assert ids[name] != ids["start"]
    assert ids["relaunch"] != ids["stillEdited"]
    # A Windows HWND may be recycled only after destruction.
    if host != "windows":
        for a, b in (
            ("start", "last"),
            ("second", "reopen"),
            ("draft", "returnOne"),
            ("panel", "shown"),
            ("review", "prompt"),
        ):
            assert ids[a] != ids[b], (a, b)
    if host == "mac":
        native_ids = {}
        for row in rows:
            windows = {w["title"]: w["number"] for w in row["native"]}
            title = row["status"]["title"]
            assert len(windows) == len(row["native"])
            assert windows[title] == native_ids.setdefault(ids[row["step"]], windows[title])
            if row["step"] not in ("closedDesk", "relaunch", "stillEdited", "undoOne", "last"):
                assert windows[DESK] == native_ids[ids["start"]]


def check_tree(row, host):
    title, name = row["status"]["title"], row["step"]
    peers = row["peers"]

    def label(p):
        return p["label" if host == "mac" else "name"]

    def role(p):
        return p["role"].removeprefix("AX").lower()

    def bounds(p, point=None):
        x, y, w, h = p["frame" if host == "mac" else "bounds"]
        width, height = SIZES[title]
        assert 0 <= x < x + w <= width and 0 <= y < y + h <= height, (name, p)
        if point:
            assert x <= point[0] < x + w and y <= point[1] < y + h, (name, p, point)

    def find(key, roles, point=None):
        items = [p for p in peers if label(p) == key and role(p) in roles]
        assert len(items) == 1, (name, key, items)
        p = items[0]
        bounds(p, point)
        assert p["enabled"] is (key != "New Draft" or name not in DISABLED), (name, p)
        return p

    focused = [p for p in peers if p["focused"]]
    if title == DESK:
        target = find("New Draft", ("button",), (110, 96))
        find("Show Tools", ("button",), (270, 96))
        find("Review", ("button",), (430, 96))
        for i in (1, 2):
            key = "Open " + str(i)
            available = [p["enabled"] for p in peers if label(p) == key]
            assert available == [name not in EARLY], (name, key, available)
        if name in DISABLED and host == "mac":
            assert not focused
            return
    elif title == TOOLS:
        target = find("Glass strength", ("slider",))
        assert target["value"] == STRENGTH[name], (name, target)
        if host == "linux":
            assert any(label(p) == "Hide Tools" and p["enabled"] for p in peers)
    elif title in (ONE, TWO):
        # Covered windows are still open. Only a minimized or closed scene
        # offers Show. The next pointer action uses the verified hit bounds.
        verb = "Show" if name in ("minimized", "closedDesk") else "Hide"
        buttons = [p for p in peers if role(p) == "button" and label(p).endswith("Writing Desk")]
        assert buttons and all(label(p) == f"{verb} Writing Desk" and p["enabled"] for p in buttons), (name, buttons)
        for button in buttons:
            bounds(button, (140, 241))
        # AT-SPI includes peers belonging to other live editors.
        assert len(focused) == 1
        target = focused[0]
        assert (
            role(target) in ("entry", "edit", "textfield")
            and label(target) == "Title"
            and target["enabled"]
        )
        bounds(target)
        assert target["value"] == TITLE.get(name, "North"), (name, target)
        if host == "mac" and name in ("select", "replace", "selectOne"):
            assert target["selection"] == [0, len(target["value"])]
    else:
        find("Cancel", ("button",), (146, 169) if title == CLEAR else (210, 178))
        key = "Clear" if title == CLEAR else "Review"
        actions = [p for p in peers if label(p) == key and role(p) == "button" and p["enabled"]]
        assert len(actions) == (2 if host == "linux" and title == REVIEW else 1), (name, actions)
        # The desk also exposes Review in the full AT-SPI application tree.
        (accept,) = [p for p in actions if (p.get("bounds") or p["frame"])[1] > 120]
        bounds(accept, (210, 144) if title == REVIEW else (268, 169))
        if host == "mac":
            assert not focused
            return
        if host == "linux":
            target = find(title, ("alert",) if title == REVIEW else ("dialog",))
        else:
            target = find(title, ("text",) if title == REVIEW else ("pane",))
    assert focused == [target], (name, focused, target)


def grade(folder, host):
    rows = read(folder / "states.json")
    identity(rows, host)
    scale = 2 if host == "mac" else 1
    headers, buttons, previews, counters, fills = {}, {}, {}, {}, {}
    for row in rows:
        name, title = row["step"], row["status"]["title"]
        check_tree(row, host)
        if host == "mac":
            assert (
                row["appearance"].lower() == folder.name
                and row["scale"] == scale
                and not row["reduced"]
            )
        width, height = SIZES[title]
        file = row.get("image", name + ".png")
        assert Path(file).name == file and file.endswith(".png")
        frame = rgb(folder / file).astype(np.int16)
        if host == "mac":
            # 33 pt native title chrome on macOS 27.
            frame = frame[33 * scale :]
        assert frame.shape == (height * scale, width * scale, 3), (name, frame.shape)

        def region(x, y, right, bottom, frame=frame):
            return frame[y * scale : bottom * scale, x * scale : right * scale].copy()

        def pixel(x, y, color, frame=frame, name=name):
            actual = frame[y * scale, x * scale]
            assert np.max(abs(actual - list(bytes.fromhex(color)))) <= 3, (name, actual, color)

        if title == DESK:
            pixel(12, 18, "214b57")
            for x in (140, 390):
                pixel(x, 140, "dce3e5" if name in EARLY else "d0e7e3")
            headers[name] = region(270, 5, 530, 54)
            buttons[name] = region(55, 74, 170, 118)
            counters[name] = region(22, 270, 251, 298)
        elif title == TOOLS:
            pixel(12, 18, "484869")
            rail = region(30, 130, 330, 131)
            fill = int((rail[:, :, 2] - rail[:, :, 0] > 90).sum()) / scale**2
            expected = (0, 140, 286) if host == "mac" else (0, 131, 272)
            assert abs(fill - expected[int(2 * STRENGTH[name])]) <= 5, (name, fill)
            fills[name] = fill
        elif title in (REVIEW, CLEAR):
            red, _, blue = region(88, 128, 332, 195).transpose(2, 0, 1)
            primary = ((blue - red > 90) & (blue > 150)).sum() / scale**2
            destructive = ((red - blue > 45) & (red > 95)).sum() / scale**2
            assert (
                primary > 1500 and destructive < 150
                if title == REVIEW
                else destructive > 1500 and primary < 150
            ), (name, primary, destructive)
        else:
            dirty = name in (
                "cut",
                "paste",
                "redo",
                "first",
                "emptyOne",
                "minimized",
                "closedDesk",
                "stillEdited",
            )
            pixel(12, 18, "9a502c" if dirty else "256358")
            previews[name] = region(31, 167, 234, 202)

    def diff(a, b):
        return int((np.max(abs(a - b), axis=2) > 18).sum()) / scale**2

    anchors = {"North": previews["draft"], "Lake": previews["second"], "": previews["cut"]}
    for name, preview in previews.items():
        for value, anchor in anchors.items():
            delta = diff(preview, anchor)
            assert delta == 0 if value == TITLE.get(name, "North") else delta > 60, (name, value, delta)
    for name, header in headers.items():
        if name in DISABLED:
            anchor = "disabled"
        elif name in ("decline", "press", "outside", "abort"):
            anchor = "decline"
        else:
            anchor = "start" if name in EARLY else "close"
        assert diff(header, headers[anchor]) == 0, name
    for before, after in (("start", "disabled"), ("start", "decline"), ("decline", "close")):
        assert diff(headers[before], headers[after]) > 30, after
    response = {
        key: diff(buttons["decline"], buttons[key]) for key in ("disabled", "press", "outside", "abort")
    }
    assert min(response["disabled"], response["press"]) > 100, response
    assert max(response["outside"], response["abort"]) < 20, response
    # Proportional digits can move the second counter when the first changes.
    for before, after in (("dismissed", "cancel"), ("confirm", "escape"), ("reviewClick", "safe")):
        assert diff(counters[before][:, : 90 * scale], counters[after][:, : 90 * scale]) == 0, after
        assert diff(counters[before][:, 110 * scale :], counters[after][:, 110 * scale :]) > 12, after
    for before, after in (
        ("cancel", "confirm"),
        ("escape", "deleteClick"),
        ("deleteClick", "reviewClick"),
    ):
        assert diff(counters[before][:, : 90 * scale], counters[after][:, : 90 * scale]) > 12, after
    assert diff(counters["escape"], counters["reviewClick"]) == 0
    for name in ("unsaved", "restored", "relaunch", "last"):
        assert diff(counters["safe"], counters[name]) == 0, name
    images = {r.get("image", r["step"] + ".png") for r in rows}
    return {
        "states": len(rows),
        "images": len(images),
        "scale": scale,
        "peerObservations": sum(len(row["peers"]) for row in rows),
        "newDraftChangePt2": response,
        "editorPreviews": len(previews),
        "deskStates": len(headers),
        "toolsFillPt": fills,
        "maximumWindows": max(row["status"]["windows"] for row in rows),
    }


def archive(root, host, source):
    out = root / host
    out.mkdir(parents=True)
    if host == "mac":
        (out / "host.txt").write_text((source / "host.txt").read_text())
    else:
        (out / "host.json").write_text(json.dumps(read(source / "host.json"), indent=2) + "\n")
    for theme in THEMES if host == "mac" else ("studio",):
        origin = source / theme
        dest = out / theme
        dest.mkdir()
        rows = read(origin / "states.json")
        shared = {}
        for row in rows:
            file = row["step"] + ".png"
            frame = rgb(origin / file)
            row["image"] = shared.setdefault((frame.shape, frame.tobytes()), file)
            if row["image"] == file:
                Image.fromarray(frame).save(dest / file)
        (dest / "states.json").write_text(
            "[\n"
            + ",\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in rows)
            + "\n]\n"
        )
        print(grade(dest, host))


def verify(root):
    result = {"reference": references()}
    mac = (root / "mac/host.txt").read_text().splitlines()
    assert "27.3.1" in mac[1] and "26C91" in mac[2]
    result["mac"] = dict(host=mac, **{theme: grade(root / "mac" / theme, "mac") for theme in THEMES})
    for host in ("linux", "windows"):
        source = root / host
        info = read(source / "host.json")
        if host == "linux":
            assert (
                info["os"].startswith("Ubuntu ")
                and info["machine"] == "aarch64"
                and info["backend"] == "x11"
                and info["scale"] == 1
            )
        else:
            assert info["os"] == "Windows 11" and info["dpi"] == 96
        result[host] = dict(host=info, **grade(source / "studio", host))
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", type=Path, default=ARCHIVE)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--plan", type=Path)
    action.add_argument("--mac", type=Path)
    action.add_argument("--archive", nargs=2, metavar=("HOST", "SOURCE"))
    args = parser.parse_args()
    if args.mac:
        capture(args.mac)
    elif args.plan:
        args.plan.write_text(json.dumps(plan(), indent=2) + "\n")
    elif args.archive:
        host, source = args.archive
        if host not in ("mac", "windows", "linux"):
            parser.error("Choose mac, windows or linux")
        archive(args.captures, host, Path(source))
    else:
        print(json.dumps(verify(args.captures), indent=2))
