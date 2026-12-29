"""Run the Library Settings link replay under a private X11 session."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

from atspi_fixture import Atspi
import grid_panel as panel


def main(binary, output):
    if os.getenv("GLASSLOOM_SOFTWARE_VULKAN") != "1" or os.getenv("HOME") != os.getenv("XDG_RUNTIME_DIR"):
        sys.exit("Use scripts/capture-search-linux for an isolated display and accessibility session")
    info = dict(os=platform.freedesktop_os_release()["PRETTY_NAME"], machine=platform.machine(),
                kernel=platform.release(), input="xdotool and AT-SPI", backend="x11", display="Xvfb",
                scale=1, driver=os.environ["VK_DRIVER_FILES"])
    (output / "host.json").write_text(json.dumps(info, indent=2) + "\n")
    with ExitStack() as session:
        session.enter_context(panel.running(output / "wm.log", "openbox"))
        panel.accessibility(session, output)
        Atspi.set_timeout(15000, 20000)
        with panel.window(binary, output, "app", "--x11", title="Place Library", width=680, height=400) as (pid, _):
            subprocess.run([sys.executable, str(Path(__file__).with_name("library.py")), str(pid),
                            "x11", "1", str(output)], timeout=90, check=True,
                           env={**os.environ, "GLASS_APPEARANCE": "light", "GLASS_LIBRARY_SETTINGS": "link"})


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
