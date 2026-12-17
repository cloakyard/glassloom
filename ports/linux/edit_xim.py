"""Insert Pinyin into mixed text and capture the XIM panel alongside the mark."""
import json
import subprocess
import time

from atspi_fixture import Atspi, descendants, eventually, example_application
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

        def focused():
            return next((node for node in descendants(app) if node.get_name() == label and
                         node.get_state_set().contains(Atspi.StateType.FOCUSED)), None)

        entry = eventually(focused, f"Missing focused {label}")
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
            positions = []
            if stage == "marked":
                for i in range(start, start + 9):
                    box = Atspi.Text.get_character_extents(text, i, Atspi.CoordType.WINDOW)
                    positions.append([box.x, box.y, box.width, box.height])
                crop = f"{round(620*scale)}x{rect[3]}+{rect[0]}+{rect[1]}"
                subprocess.run(["import", "-window", "root", "-crop", crop, "+repage",
                                folder / f"{name}.png"], check=True)
                assert popup == candidate() and rect == geometry(window)
            selection = [[s.start_offset, s.end_offset] for i in range(Atspi.Text.get_n_selections(text))
                         for s in [Atspi.Text.get_selection(text, i)]]
            history.append(dict(case=name, stage=stage, window=rect, candidate=popup,
                                value=Atspi.Text.get_text(text, 0, -1),
                                focused=entry.get_state_set().contains(Atspi.StateType.FOCUSED),
                                caret=Atspi.Text.get_caret_offset(text), selection=selection, boxes=positions))
            (folder / "tree.json").write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")

        assert Atspi.Text.add_selection(text, start, end)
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

    trial("title", "Trail name", 84, 3, 4)
    trial("note", "Route", 146, 3, 4)
    trial("wrap", "Route", 146, 46, 47)
    trial("scroll", "Route", 146, 99, 104)


if __name__ == "__main__":
    run(study, "--study", "--mixed")
