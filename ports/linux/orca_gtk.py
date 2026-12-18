"""Control for the Wayland reader test. Open two native GTK windows without GPUI."""
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk


def window(title, label, value):
    frame = Gtk.Window(title=title)
    field = Gtk.Entry()
    field.get_accessible().set_name(label)
    field.set_text(value)
    frame.add(field)
    frame.set_default_size(440, 100)
    frame.show_all()
    field.grab_focus()
    field.select_region(0, -1)
    return frame, field


def shortcut(_frame, event):
    if not event.state & Gdk.ModifierType.CONTROL_MASK:
        return False
    if event.keyval == Gdk.KEY_f:
        search.grab_focus()
        search.select_region(0, -1)
        return True
    if event.keyval == Gdk.KEY_comma:
        window("Library Settings", "Profile", "Home")
        return True
    return False


if __name__ == "__main__":
    main, search = window("Place Library", "Find places", "")
    main.connect("key-press-event", shortcut)
    main.connect("destroy", Gtk.main_quit)
    Gtk.main()
