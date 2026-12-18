"""Insert Pinyin into mixed text and capture the XIM panel alongside the mark."""
import json
import subprocess
import time

from edit_input import TRIALS, observe, select
from atspi_fixture import Atspi, eventually, example_application
from xim_fixture import candidate, geometry, run, xdo


def study(pid, folder, scale):
    window = xdo("search", "--sync", "--onlyvisible", "--name", "^Trail notes$")
    xdo("windowmove", window, 0, 72)
    xdo("windowfocus", "--sync", window)
    app = example_application(pid)
    app.set_cache_mask(Atspi.Cache.NONE)
    history = []

    def trial(name, label, y, start, end):
        xdo("mousemove", "--window", window, round(74*scale), round(y*scale), "click", 1)

        entry = select(app, label, start, end)
        text = entry.get_text_iface()

        def sample(stage):
            def settled():
                entry.clear_cache()
                offset = Atspi.Text.get_caret_offset(text)
                if stage in ("marked", "pre-cancel"):
                    return offset == start + 9 and candidate()
                committed = stage in ("committed", "redo")
                return offset == (start + 2 if committed else end) and not candidate()

            eventually(settled, f"{name} did not reach {stage}")
            time.sleep(.2)
            entry.clear_cache()
            rect = geometry(window)
            popup = candidate()
            row = observe(entry, name, stage, start, "zhong guo")
            if stage == "marked":
                crop = f"{round(620*scale)}x{rect[3]}+{rect[0]}+{rect[1]}"
                subprocess.run(["import", "-window", "root", "-crop", crop, "+repage",
                                folder / f"{name}.png"], check=True)
                assert popup == candidate() and rect == geometry(window)
            history.append(dict(row, window=rect, candidate=popup))
            (folder / "tree.json").write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")

        sample("selected")
        xdo("key", "ctrl+space")
        time.sleep(.55)
        xdo("type", "--delay", 125, "zhongguo")
        sample("marked")
        xdo("key", "space")
        sample("committed")
        xdo("key", "ctrl+space")
        xdo("key", "ctrl+z")
        sample("undo")
        xdo("key", "ctrl+space")
        time.sleep(.35)
        xdo("type", "--delay", 125, "zhongguo")
        sample("pre-cancel")
        xdo("key", "Escape")
        sample("cancelled")
        xdo("key", "ctrl+space")
        xdo("key", "ctrl+y")
        sample("redo")
        xdo("key", "ctrl+z")
        sample("restored")

    for args in TRIALS:
        trial(*args)


if __name__ == "__main__":
    run(study, "--study", "--mixed")
