"""Exercise XIM and measure the real Fcitx candidate window on a private X server."""
import json
import re
import subprocess
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
from xim_fixture import candidate, geometry, run, xdo


def study(pid, folder, scale):
    window = xdo("search", "--sync", "--onlyvisible", "--name", "^Adaptive toolbar$")
    xdo("windowmove", window, 0, 72)
    xdo("windowfocus", "--sync", window)
    app = example_application(pid)
    app.set_cache_mask(Atspi.Cache.NONE)
    history = []

    def sample(step):
        time.sleep(.45)
        nodes = list(descendants(app))
        entry, = [n for n in nodes if n.get_name() == "Find places" and n.get_role_name() == "entry"]
        text = entry.get_text_iface()
        # Fcitx can resize its separate window after reporting the final
        # preedit. Only pair a root screenshot with stable window geometry.
        mark = {"mark": "zhong guo", "overwrite": "zhong guo", "cancel": "shui"}.get(step)

        def capture():
            popup = candidate()
            if mark and (not popup or not Atspi.Text.get_text(text, 0, -1).endswith(mark)):
                return
            rect = geometry(window)
            crop = f"{round(640*scale)}x{round(240*scale)}+{rect[0]}+{rect[1]}"
            subprocess.run(["import", "-window", "root", "-crop", crop, "+repage", folder / f"{step}.png"],
                           check=True)
            if popup == candidate() and rect == geometry(window):
                return popup, rect

        popup, rect = eventually(capture, f"XIM capture did not settle at {step}")
        history.append(dict(step=step, window=rect, candidate=popup,
                            text=Atspi.Text.get_text(text, 0, -1), caret=Atspi.Text.get_caret_offset(text),
                            selections=[[r.start_offset, r.end_offset] for i in range(Atspi.Text.get_n_selections(text))
                                        for r in [Atspi.Text.get_selection(text, i)]],
                            focused=entry.get_state_set().contains(Atspi.StateType.FOCUSED),
                            options=[n.get_name() for n in nodes if n.get_role_name() == "list item"]))
        (folder / "tree.json").write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")

    def ready():
        return any(n.get_name() == "Find places" and n.get_state_set().contains(Atspi.StateType.FOCUSED)
                   for n in descendants(app))

    eventually(ready, "Search field never received keyboard focus")
    # The private server logs request names. Keep the setup ordering up to
    # the first key, without recording per-key diagnostics in the archive.
    def handshake():
        events = re.findall(r"-- (XIM_\w+)", (folder / "fcitx.log").read_text())
        if "XIM_FORWARD_EVENT" in events:
            events = events[:events.index("XIM_FORWARD_EVENT")+1]
        (folder / "handshake.txt").write_text("".join(event+"\n" for event in events))
        return "XIM_CREATE_IC" in events

    eventually(handshake, "No XIM input context")
    time.sleep(.35)
    xdo("type", "--delay", 150, "la")
    sample("seed")
    handshake()
    assert history[-1]["text"] == "la", history[-1]
    xdo("key", "ctrl+space")
    time.sleep(.9)
    xdo("type", "--delay", 125, "zhongguo")
    sample("mark")
    assert history[-1]["candidate"], "No Pinyin candidates. Check the Fcitx Pinyin and Classic UI modules."
    for step, width in (("compact", 240), ("narrow", 180), ("restore", 640)):
        xdo("windowsize", "--sync", window, round(width*scale), round(240*scale))
        sample(step)
    xdo("key", "space")
    sample("commit")
    xdo("type", "--delay", 125, "shui")
    sample("cancel")
    xdo("key", "Escape")
    sample("discard")
    xdo("key", "ctrl+space")
    for step, key in (("undo", "ctrl+z"), ("redo", "ctrl+y")):
        xdo("key", key)
        sample(step)

    xdo("key", "ctrl+a")
    sample("select")
    xdo("key", "ctrl+space")
    time.sleep(.35)
    xdo("type", "--delay", 125, "zhongguo")
    sample("overwrite")
    xdo("key", "space")
    sample("replace")
    xdo("key", "ctrl+space")
    xdo("key", "ctrl+z")
    sample("undo-replace")
    xdo("key", "ctrl+y")
    sample("redo-replace")


if __name__ == "__main__":
    run(study, "--search-study")
