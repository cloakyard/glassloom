"""Sample an animated GPUI window independently of the application's timer."""
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

from atspi_fixture import Atspi, descendants, example_application

pid, backend, scale, geometry, root, theme = sys.argv[1:]
root = Path(root)
scale = int(scale)
app = example_application(int(pid))
app.set_cache_mask(Atspi.Cache.NONE)
size = (112*scale, 40*scale)
if backend == "wayland":
    window = json.loads(geometry)
    region = f"{window['x']+214},{window['y']+212} 112x40"
    grab = ["grim", "-g", region, "-t", "ppm", "-"]
    start = ["wtype", "-P", "m", "-s", "50", "-p", "m"]
else:
    region = f"{size[0]}x{size[1]}+{214*scale}+{212*scale}"
    grab = ["import", "-window", geometry, "-crop", region, "-depth", "8", "ppm:-"]
    start = ["xdotool", "key", "m"]


def check_disabled():
    nodes = list(descendants(app))
    buttons = [n for n in nodes if n.get_role() == Atspi.Role.PUSH_BUTTON]
    assert len(buttons) == 10 and any(n.get_name() == "Actions 0" for n in nodes)
    for button in buttons:
        assert not button.get_state_set().contains(Atspi.StateType.FOCUSED)
        iface = button.get_action_iface()
        assert not iface or not any(iface.get_action_name(i) == "click" for i in range(iface.get_n_actions()))


# The initial stripe frame can arrive after the accessibility tree is ready.
# Wait for the exposed backdrop at offset zero before dispatching input. No
# frame may be dropped once motion starts, including a stale return frame.
pattern = os.environ.get("GLASS_BUTTON_PATTERN", "astronaut")
expected = None
if pattern == "stripes":
    art = Path(os.environ.get("GLASS_BUTTON_ART", "reference/groups"))
    with Image.open(art / "stripes.png") as source:
        chart = source.convert("RGB").resize((source.width*scale, source.height*scale), Image.Resampling.BILINEAR)
        expected = chart.crop((214*scale, 212*scale, 326*scale, 215*scale))
waiting = 0
tiles, frames = {}, []
epoch = time.monotonic()
ended = None
while ended is None or time.monotonic()-ended < .25:
    before = time.monotonic()
    assert before-epoch < 15, "scroll command timed out"
    data = subprocess.check_output(grab, timeout=2)
    after = time.monotonic()
    image = Image.open(io.BytesIO(data)).convert("RGB")
    assert image.size == size, (image.size, size)
    if not frames and expected is not None:
        strip = image.crop((0, 0, size[0], expected.height))
        if max(ImageStat.Stat(ImageChops.difference(strip, expected)).mean) > 2:
            waiting += 1
            time.sleep(.01)
            continue
    index = tiles.setdefault(image.tobytes(), len(tiles))
    frames.append([round((before-epoch)*1000, 3), round((after-epoch)*1000, 3), index])
    if len(frames) == 1:
        check_disabled()
        trigger = subprocess.Popen(start)
    if ended is None and "scroll 0 " in (root/"window.log").read_text():
        ended = after
    time.sleep(max(0, .009-(after-before)))
assert trigger.wait(timeout=2) == 0
check_disabled()
events = [[int(v) for v in line.split()[1:]] for line in (root/"window.log").read_text().splitlines()
          if line.startswith("scroll ")]
atlas = Image.new("RGB", (size[0], size[1]*len(tiles)))
for pixels, index in tiles.items():
    atlas.paste(Image.frombytes("RGB", size, pixels), (0, index*size[1]))
atlas.save(root/"scroll.png")
(root/"scroll.json").write_text(json.dumps(dict(backend=backend, scale=scale, appearance=theme,
    pattern=pattern, initial_wait_samples=waiting, events_us=events, samples_ms=frames,
    actions=0, clickable=[], focused=[]), indent=2)+"\n")
