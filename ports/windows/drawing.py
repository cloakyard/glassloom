"""Replay the SwiftUI bitmap, color and shape studies in the foreground Windows client."""
import argparse
from contextlib import nullcontext
from pathlib import Path


STUDIES = {
    "images": ("center", "start", "end", "overflow", "glass", "restored"),
    "gradients": ("standard", "shifted", "translucent", "restored"),
    "shapes": ("wide", "tall", "border", "curves", "circular", *(f"shift-{i}" for i in range(6)),
               *(f"control-{i}" for i in range(6)), "restored"),
}
POINTS = Path(__file__).resolve().parents[2] / "reference/interaction/shapes.points"


def witnesses(example, stage, dark):
    if example != "shapes":
        color = (25, 35, 54) if dark else (238, 241, 248)
        pixels = [((8, 8), color), ((550, 350), color)]
        if example == "images":
            # The background alone can still belong to the previous layout.
            # Check exposed artwork outside the tall clip, then the crop anchor.
            tile = (48, 56, 71) if dark else (215, 220, 228)
            sea = (45, 122, 163)
            pixels.append(((207, 129), sea if stage == "overflow" else color))
            pixels.append(((280, 149), {"start": tile, "end": (255, 178, 77)}.get(stage, sea)))
            if stage == "restored":
                # Wait for the original artwork to reappear after the lens.
                pixels.append(((462, 302), (18, 79, 101)))
        return pixels
    if stage in ("wide", "tall", "border", "restored"):
        return [((8, 8), (41, 41, 41) if dark else (240, 240, 240)), ((8, 340), (31, 92, 117))]
    if stage in ("curves", "circular"):
        return [((8, 8), (102, 102, 102)), ((510, 340), (226, 157, 45))]
    return [((8, 8), (44, 44, 44)), ((510, 340), (229, 229, 229))]


def replay(example, executable, folder, theme, clipped=False):
    from desktop import control_reader, desktop

    title = "Glass " + example
    args = ["--study"] if example == "gradients" else []
    stages = STUDIES[example]
    if clipped:
        args = ["--motion"]
        stages = [f"step-{i}" for i in range(6)]
    # Request pattern availability as well as role and focus. desktop() reads
    # the tree from the HWND of the frame it just captured, before the next key.
    def inspect(hwnd, origin):
        return reader(hwnd, origin, True, None)

    with (nullcontext() if clipped else control_reader()) as reader, desktop(
        executable, folder, arguments=args, inspect_controls=False if clipped else inspect
    ) as (capture, key, click, _, _):
        hwnd = None
        for stage in stages:
            if hwnd is not None:
                key(hwnd, ord("C"))
            current = capture(stage, title, 1, witness_pixels=witnesses(example, stage, theme == "dark"))
            assert hwnd is None or hwnd == current
            hwnd = current
            if not clipped and stage == stages[0]:
                key(hwnd, 0x09)  # VK_TAB must skip the decorative content.
                tab = capture("tab", title, 1, witness_pixels=witnesses(example, stage, theme == "dark"))
                assert tab == hwnd
            if example == "shapes" and stage == "wide":
                for line in POINTS.read_text().splitlines():
                    click(hwnd, *map(int, line.split()))


if __name__ == "__main__":
    from appearance import dark_apps

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bin", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for theme in ("light", "dark"):
        with dark_apps() if theme == "dark" else nullcontext():
            for example in STUDIES:
                executable = args.bin / (example + ".exe")
                folder = args.output / f"{example}-{theme}"
                replay(example, executable, folder, theme)
                if example == "shapes":
                    replay(example, executable, folder / "clipped", theme, clipped=True)
