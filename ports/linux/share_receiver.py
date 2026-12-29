"""Offline destination for the isolated Postcard share study."""

import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

_, identifier, uri = sys.argv
parts = urlsplit(uri)
assert parts.scheme == "mailto" and not (parts.netloc or parts.path or parts.fragment)
fields = parse_qs(parts.query, strict_parsing=True)
assert set(fields) == {"subject", "body"}
with (Path(__file__).parent / "drafts.jsonl").open("a") as stream:
    print(json.dumps({"id": identifier, "fields": fields}), file=stream)
window = Gtk.Window(title="Local draft " + identifier)
window.add(Gtk.Label(label="Close with Escape"))
window.set_default_size(340, 140)
window.connect(
    "key-press-event",
    lambda _, event: Gtk.main_quit() if event.keyval == 65307 else False,
)
window.show_all()
window.present()
Gtk.main()
