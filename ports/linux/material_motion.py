"""Record only frames acknowledged in both rows of the private Xvfb display."""

import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

from PIL import ImageGrab


def presented(app, out, expected):
    deadline = time.monotonic() + 20
    while app.poll() is None:
        frame = ImageGrab.grab(xdisplay=os.environ["DISPLAY"])
        assert frame.size == (1600, 320) and frame.mode == "RGB"
        if all(frame.getpixel((4 + 8 * i, y)) == ((255 if expected & (1 << i) else 0),) * 3
               for y in (4, 164) for i in range(16)):
            return frame
        if time.monotonic() >= deadline:
            frame.save(out / "unexpected.png")
            raise TimeoutError(f"Waiting for frame {expected} on both rows")
        time.sleep(.01)
    raise RuntimeError(f"Window exited before frame {expected}, status {app.returncode}")


def record(binary, images, out):
    driver = Path(os.environ["VK_DRIVER_FILES"])
    assert driver.name.startswith("lvp_icd") and os.environ["VK_ICD_FILENAMES"] == str(driver)
    info = dict(driver=driver.name, architecture=platform.machine(),
                os=platform.freedesktop_os_release()["PRETTY_NAME"],
                mesa=subprocess.check_output(
                    ["dpkg-query", "-W", "-f=${Version}", "mesa-vulkan-drivers"], text=True
                ).strip(), binary=hashlib.sha256(binary.read_bytes()).hexdigest())
    (out / "host.json").write_text(json.dumps(info, indent=2) + "\n")
    print(info)
    with (out / "draws.jsonl").open("wb") as log, (out / "frames.rgb").open("wb") as raw:
        with subprocess.Popen([binary, images], stdin=subprocess.PIPE, stdout=log) as app:
            try:
                for n in range(130):
                    app.stdin.write(b"next\n")
                    app.stdin.flush()
                    frame = presented(app, out, 65535 - n if n < 2 else n - 1)
                    raw.write(frame.tobytes())
                app.stdin.close()
                assert app.wait(timeout=10) == 0
            finally:
                if app.poll() is None:
                    app.kill()
    draws = [json.loads(line) for line in (out / "draws.jsonl").read_text().splitlines()]
    assert len(draws) == 128
    (out / "draws.json").write_text(json.dumps(draws))
    print("Recorded two masks and 128 paired material frames")


if __name__ == "__main__":
    record(*map(Path, sys.argv[1:]))
