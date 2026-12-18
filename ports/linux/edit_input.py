"""The same selected ranges and AT-SPI observations on both Linux backends."""
from atspi_fixture import Atspi, descendants, eventually

TRIALS = (("title", "Trail name", 84, 3, 4), ("note", "Route", 146, 3, 4),
          ("wrap", "Route", 146, 46, 47), ("scroll", "Route", 146, 99, 104))


def select(app, label, start, end):
    def focused():
        return next((node for node in descendants(app) if node.get_name() == label and
                     node.get_state_set().contains(Atspi.StateType.FOCUSED)), None)

    entry = eventually(focused, f"Missing focused {label}")
    assert Atspi.Text.add_selection(entry.get_text_iface(), start, end)
    return entry


def observe(entry, name, stage, start, mark):
    entry.clear_cache()
    text = entry.get_text_iface()
    positions = []
    if stage == "marked":
        for i in range(start, start + len(mark)):
            box = Atspi.Text.get_character_extents(text, i, Atspi.CoordType.WINDOW)
            positions.append([box.x, box.y, box.width, box.height])
    selection = [[s.start_offset, s.end_offset] for i in range(Atspi.Text.get_n_selections(text))
                 for s in [Atspi.Text.get_selection(text, i)]]
    return dict(case=name, stage=stage, value=Atspi.Text.get_text(text, 0, -1),
                focused=entry.get_state_set().contains(Atspi.StateType.FOCUSED),
                caret=Atspi.Text.get_caret_offset(text), selection=selection, boxes=positions)
