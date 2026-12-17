"""The same gestures and expected pane geometry on X11, Wayland and Win32."""
from dataclasses import dataclass

LIBRARY, PREVIEW, PANEL = "Library width", "Preview height", "Resize inspector"
TITLES = {"splits": "Glass splits", "scroll_bars": "Color samples"}
FILES = {"splits": "splits-layout.json", "scroll_bars": "inspector-layout.json"}


@dataclass(frozen=True)
class Step:
    name: str
    action: str | tuple
    sizes: tuple
    focus: str | None = None


HALF = (359.5, 239.5)
INITIAL = (170, 239.5)
SAVED = (226, 247.5)
STEPS = {
    "splits": {
        "save": [
            Step("initial", "", INITIAL),
            Step("preview", ("drag", 170, 136, 210, 136), (210, 239.5), LIBRARY),
            Step("same-defaults", "0", INITIAL, LIBRARY),
            Step("late-release", "release", INITIAL, LIBRARY),
            Step("library", ("drag", 170, 136, 226, 136), (226, 239.5), LIBRARY),
            Step("committed", "release", (226, 239.5), LIBRARY),
            Step("height", ("drag", 460, 240, 460, 272), (226, 271.5), PREVIEW),
            Step("cancel", "Escape", (226, 239.5), PREVIEW),
            Step("cancelled", "release", (226, 239.5), PREVIEW),
            Step("keyboard", "Down", SAVED, PREVIEW),
        ],
        "restore": [
            Step("reopen", "", SAVED),
            Step("constrained", ("resize", 360, 280), (179, 219)),
            Step("wide", ("resize", 720, 480), SAVED),
            Step("mirror", "r", SAVED),
            Step("mirrored", ("drag", 493, 160, 453, 160), (266, 247.5), LIBRARY),
            Step("equal", "e", HALF, LIBRARY),
            Step("released", "release", HALF, LIBRARY),
        ],
        "automatic": [
            Step("reopen", "", HALF),
            Step("follow", ("resize", 520, 380), (259.5, 189.5)),
            Step("reset", "0", (170, 189.5)),
            Step("wide", ("resize", 720, 480), INITIAL),
        ],
    },
    "scroll_bars": {
        "save": [
            Step("closed", "", ()),
            Step("open", "open", (200,), "Done"),
            Step("pending", ("drag", 519, 180, 479, 180), (240,), PANEL),
            Step("same-width", "0", (200,), PANEL),
            Step("late-release", "release", (200,), PANEL),
            Step("preview", ("drag", 519, 180, 479, 180), (240,), PANEL),
            Step("committed", "release", (240,), PANEL),
            Step("keyboard", "Left", (248,), PANEL),
            Step("narrow", ("resize", 360, 400), (199,), PANEL),
            Step("dismiss", "Escape", (), "Details"),
        ],
        "restore": [
            Step("closed", "", ()),
            Step("restored", "open", (248,), "Done"),
            Step("mirror", "r", (248,)),
            Step("preview", ("drag", 248, 180, 208, 180), (208,), PANEL),
            Step("escape", "Escape", (248,), PANEL),
            Step("released", "release", (248,), PANEL),
            Step("reset", "0", (200,), PANEL),
            Step("dismiss", "Escape", (), "Details"),
            Step("reopen", "open", (200,), "Done"),
        ],
        "compact": [
            Step("open", "open", (200,), "Done"),
            Step("mirror", "r", (200,)),
            Step("dragging", ("drag", 200, 180, 236, 180), (236,), PANEL),
            Step("compact", ("resize", 320, 400), (), "Done"),
            Step("late-release", "release", (), "Done"),
            Step("wide", ("resize", 720, 400), (200,), "Done"),
            Step("narrow", ("resize", 320, 400), (), "Done"),
            Step("dismiss", "Escape", (), "Details"),
            Step("reopen", "open", (), "Done"),
            Step("restore", ("resize", 720, 400), (200,), "Done"),
        ],
    },
}
LAYOUTS = {
    "splits": {
        "save": dict(version=1, libraryWidth=226, previewHeight=247.5),
        "restore": dict(version=1, libraryWidth=None, previewHeight=None),
        "automatic": dict(version=1, libraryWidth=170, previewHeight=None),
    },
    "scroll_bars": {"save": dict(version=1, width=248), "restore": dict(version=1, width=200),
                    "compact": dict(version=1, width=200)},
}
COMMITS = {"splits": [("library", 226), ("preview", 247.5)], "scroll_bars": [("inspector", 240), ("inspector", 248)]}


def replay(example, phase, *, drag, resize, key, click, sample):
    # Keep the contact down through intermediate samples and cancellation.
    from contextlib import ExitStack
    with ExitStack() as held:
        mirrored = False
        width = 720
        for step in STEPS[example][phase]:
            match step.action:
                case ("drag", *points):
                    held.enter_context(drag(*points))
                case ("resize", w, h):
                    width = w
                    resize(w, h)
                case "release":
                    held.close()
                case "open":
                    click(width//2, 28)
                case "":
                    pass
                case name:
                    key(name)
                    if name == "r":
                        mirrored = not mirrored
            sample(step.name, mirrored)
