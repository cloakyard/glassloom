"""Exercise mixed text through AT-SPI in an isolated graphical session."""
import json
import os
from pathlib import Path
import subprocess
import sys

from atspi_fixture import Atspi, descendants, eventually, example_application
from gi.repository import GLib


TITLE = "A אבג B"
ROUTE = TITLE + "\n" + "Wind " * 15 + "end\ne\u0301cho\nNorth\nSouth"


def geometry(entry, route, context):
    coords = Atspi.CoordType.WINDOW

    def read(node, i):
        r = Atspi.Text.get_character_extents(node.get_text_iface(), i, coords)
        return [r.x, r.y, r.width, r.height]

    def hit(node, i):
        x, y, w, h = box = read(node, i)
        assert w > 0 and h > 0, (i, box)
        actual = Atspi.Text.get_offset_at_point(node.get_text_iface(), x + w // 2, y + h // 2, coords)
        assert actual == i, (i, box, actual)
        return box

    title = [hit(entry, i) for i in (2, 3, 4)]
    assert title[0][0] > title[1][0] > title[2][0], title
    field = route.get_text_iface()
    assert Atspi.Text.get_text(field, 0, -1) == ROUTE
    rtl = [hit(route, i) for i in (2, 3, 4)]
    assert rtl[0][0] > rtl[1][0] > rtl[2][0], rtl
    start = ROUTE.index("Wind")
    end = ROUTE.index("end") + 3
    first, last = hit(route, start), hit(route, end - 1)
    assert first[1] == rtl[0][1] + rtl[0][3] and last[1] == first[1] + first[3], (rtl, first, last)
    # The wrap adds a visual row without inserting a newline in the value.
    split = next(i for i in range(start, end) if read(route, i)[1] == last[1])
    before, after = hit(route, split - 1), hit(route, split)
    assert before[0] > after[0] == first[0], (split, before, after)
    both = Atspi.Text.get_range_extents(field, start, end, coords)
    assert both.x == first[0] and both.y == first[1] and both.height == first[3] + last[3]
    assert both.x + both.width >= before[0] + before[2]
    assert read(route, end + 1) == read(route, end + 2), "Combining mark left its base"
    assert read(route, len(ROUTE) - 1)[3] == 0, "Offscreen line reported visible"

    def refresh():
        while context.pending():
            context.iteration(False)
        route.clear_cache()

    assert Atspi.Text.add_selection(field, start, end)

    def wrapped_selection():
        refresh()
        if Atspi.Text.get_n_selections(field) != 1:
            return False
        selected = Atspi.Text.get_selection(field, 0)
        return (selected.start_offset, selected.end_offset) == (start, end)

    eventually(wrapped_selection, "Wrapped selection failed")
    assert Atspi.Text.set_caret_offset(field, len(ROUTE))

    def scrolled():
        refresh()
        return Atspi.Text.get_caret_offset(field) == len(ROUTE) and read(route, 0)[3] == 0

    eventually(scrolled, "Accessibility bounds did not follow the editor scroll")
    bottom = hit(route, len(ROUTE) - 1)
    assert Atspi.Text.get_text(field, 0, -1) == ROUTE
    return dict(title=title, route=rtl, wrap_offset=split, before=before, after=after,
                selection=[start, end], range=[both.x, both.y, both.width, both.height],
                last_after_scroll=bottom)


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
        assert Atspi.Text.get_text(field, 0, -1) == TITLE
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
    route = eventually(
        lambda: next((n for n in descendants(app) if n.get_name() == "Route" and n.get_text_iface()), None),
        "Missing multiline field",
    )
    return observed, geometry(entry, route, context)


def collect(directory):
    backend = os.environ["XDG_SESSION_TYPE"]
    scales = ["1", "2"] if backend == "wayland" else ["1", "1.25", "1.5", "2"]
    measurements = {}
    boxes = {}
    reference = None
    for scale in scales:
        data = json.loads((directory / scale / "direction.json").read_text())
        actual, platform = data.pop("scale"), data.pop("platform")
        if actual != float(scale) or platform != "linux":
            raise ValueError((platform, actual, scale))
        xs = data.pop("caret_x")
        boxes[scale] = data["atspi"].pop("geometry")
        # The keyboard replay reads logical caret coordinates through the
        # input handler in a separate window. Each RTL character must span
        # precisely the two physical edges visited by adjacent Left presses.
        for i, (left, top, width, height) in enumerate(boxes[scale]["title"]):
            edges = [round(actual * x) for x in xs[i:i + 2]]
            if [left + width, left] != edges or not top <= 84 * actual < top + height:
                raise ValueError((scale, i, edges, boxes[scale]["title"]))
        # At fractional scales the origin can snap differently. Distances
        # between graphemes and all logical stops must remain stable.
        positions = [x - xs[0] for x in xs]
        if reference is None:
            reference = data, positions
        expected, origin = reference
        if data != expected or any(abs(a - b) > .01 for a, b in zip(positions, origin, strict=True)):
            raise ValueError((scale, data, positions, reference))
        measurements[scale] = xs
    report, _ = reference
    report["atspi"]["geometry"] = boxes
    print(json.dumps(dict(backend=backend, caret_x=measurements, **report), indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "--collect":
        collect(Path(sys.argv[2]))
        sys.exit(0)
    with subprocess.Popen([sys.argv[1], "--study", "--mixed"], stdout=subprocess.DEVNULL) as app:
        try:
            results, boxes = check(app.pid)
        finally:
            app.terminate()
            app.wait(timeout=10)
    access = dict(selections=results, password_protected=True, geometry=boxes)
    if len(sys.argv) == 3:
        output = Path(sys.argv[2])
        report = json.loads(output.read_text())
        report["atspi"] = access
        output.write_text(json.dumps(report) + "\n")
    else:
        print(json.dumps(access))
