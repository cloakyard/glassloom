"""Route real keys and pointer clicks to the front window of a study."""
from pathlib import Path
import os
import sys
import time

ports = Path(__file__).resolve().parents[1] / "ports"
sys.path.insert(0, str(ports / "windows"))
from desktop import desktop

special = {"space": 0x20, "backspace": 0x08, "home": 0x24, "end": 0x23, "enter": 0x0D, "escape": 0x1B,
           "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "space": 0x20, "pageup": 0x21, "pagedown": 0x22, "tab": 0x09}
study = "folio" if "--folio" in sys.argv[3:] else "studio"
if "--preferences" in sys.argv[3:]:
    study = "preferences"
if "--material" in sys.argv[3:]:
    study = "material"
if "--dispatch" in sys.argv[3:]:
    study = "dispatch"
if "--daybreak" in sys.argv[3:]:
    study = "daybreak"
if "--almanac" in sys.argv[3:]:
    study = "almanac"
out = Path(sys.argv[2]).resolve()
if "--lightbox" in sys.argv[3:]:
    study = "lightbox"
    os.environ["GLASS_LIGHTBOX_REPORT"] = str(out / "actions.tsv")
if "--postcard" in sys.argv[3:]:
    study = "postcard"
    os.environ["GLASS_POSTCARD_REPORT"] = str(out / "actions.tsv")
if "--atlas" in sys.argv[3:] or "--quill" in sys.argv[3:]:
    study = "atlas" if "--atlas" in sys.argv[3:] else "quill"
    os.environ["GLASS_QUILL_REPORT"] = str(out / "latest.tsv")
if study == "folio":
    os.environ["GLASS_FOLIO_DIR"] = str(out / "sample")
with desktop(Path(sys.argv[1]), out) as (capture, key, click, pointer, _):
    lines = (ports / f"{study}.steps").read_text().splitlines()
    if study == "dispatch":
        names = [line.split(":")[0] for line in lines]
        sheet_steps = set(names[names.index("show"):names.index("dismiss")])
    for line in lines:
        step, title, count, action = line.split(":")
        if action.startswith("wait,"):
            time.sleep(int(action.split(",")[1]) / 1000)
        elif action in ("wheel-up", "wheel-down"):
            pointer(window, 480, 241, 0x0800, 120 if action == "wheel-up" else -120)
        elif action.count(",") == 2:
            kind, x, y = action.split(",")
            pointer(window, int(x), int(y), {"down": 2, "move": 0, "up": 4}[kind])
        elif "," in action:
            click(window, *map(int, action.split(",")))
        elif action:
            *mods, name = action.split("-")
            key(window, special[name] if name in special else ord(name.upper()),
                ctrl="ctrl" in mods, shift="shift" in mods)
        # The translucent scrim varies across the shadow. Sample its outer
        # corners instead of assuming a single flat fill covers the dialog.
        if study == "dispatch":
            # The same corner is visible through the dimmer while a sheet is open.
            # The cover replaces it with an illustrated title page.
            if step in ("reader", "backfocus", "backcycle", "reopen"):
                witness = [((588, 122), (255, 221, 148))]
            elif step in ("pointer", "frosted") or step in sheet_steps:
                witness = [((4, 20), (155, 160, 168))]
            else:
                witness = [((4, 20), (242, 244, 245))]
        elif study == "postcard":
            witness = [((4, 20), (155, 160, 168) if step.startswith("panel-") else (242, 244, 245))]
        elif study == "material":
            backdrop = (243, 235, 224) if step.endswith("-shift") else (24, 54, 80)
            witness = [((4, 20), backdrop)]
        elif study in ("atlas", "lightbox", "preferences"):
            witness = [((4, 20), (242, 244, 245))]
        elif study in ("quill", "almanac"):
            witness = [((4, 476), (242, 244, 245))]
        elif study == "daybreak":
            witness = [((8, 308), (242, 244, 245))]
        elif title in ("Review drafts", "Clear reviews"):
            witness = [((x, 4), (137, 143, 150)) for x in (4, 415)]
        else:
            witness = [((8, 64), (242, 244, 245))]
        window = capture(step, title, int(count), witness_pixels=witness)
        if study in ("atlas", "quill"):
            with (out / "edits.tsv").open("a") as trace:
                print(step, (out / "latest.tsv").read_text(), sep="\t", file=trace)
        if study == "folio":
            with (out / "disk.tsv").open("a", encoding="utf-8") as log:
                for folder in ("Inbox", "Shelf", "Archive"):
                    for path in (out / "sample" / folder).iterdir():
                        assert path.is_file() and not path.is_symlink()
                        print(step, folder + "/" + path.name, path.read_bytes().hex(), sep="\t", file=log)
