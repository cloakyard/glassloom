"""Exercise mixed text through AT-SPI in an isolated graphical session."""
import json
import subprocess
import sys

from atspi_fixture import Atspi, descendants, eventually, example_application
from gi.repository import GLib


def check(pid):
    app = example_application(pid)
    context = GLib.MainContext.default()

    def find(role):
        while context.pending():
            context.iteration(False)
        return next((n for n in descendants(app) if n.get_role() == role), None)

    entry = eventually(lambda: find(Atspi.Role.ENTRY), "Missing plain field")
    field = entry.get_text_iface()
    password = eventually(lambda: find(Atspi.Role.PASSWORD_TEXT), "Missing password field")
    secure = password.get_text_iface()
    if secure:
        assert set(Atspi.Text.get_text(secure, 0, -1) or "") <= set("•●*"), "Unexpected password content"

    def read():
        while context.pending():
            context.iteration(False)
        entry.clear_cache()
        assert Atspi.Text.get_text(field, 0, -1) == "A אבג B"
        count = Atspi.Text.get_n_selections(field)
        if not count:
            i = Atspi.Text.get_caret_offset(field)
            return i, i
        assert count == 1
        selection = Atspi.Text.get_selection(field, 0)
        return selection.start_offset, selection.end_offset

    observed = []
    for a, b in [(2, 5), (3, 3), (0, 3), (5, 5), (4, 7), (2, 2)]:
        if a == b:
            assert Atspi.Text.set_caret_offset(field, a)
        else:
            assert Atspi.Text.add_selection(field, a, b)
        eventually(lambda: read() == (a, b), f"Expected {a}..{b} through AT-SPI")
        observed.append(read())
    return observed


if __name__ == "__main__":
    with subprocess.Popen([sys.argv[1], "--study", "--mixed"], stdout=subprocess.DEVNULL) as app:
        try:
            results = check(app.pid)
        finally:
            app.terminate()
            app.wait(timeout=10)
    print(json.dumps(dict(selections=results, password_protected=True)))
