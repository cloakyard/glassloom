"""Settings links are a host action, so ordinary settings buttons must not count."""
from pathlib import Path
import runpy
import tempfile
import unittest


audit = runpy.run_path(str(Path(__file__).with_name("audit-control-usage.py")))


class SettingsLinkUsage(unittest.TestCase):
    def linked(self, scene, window="let settings = GlassSettingsWindow::new();"):
        with tempfile.TemporaryDirectory() as folder:
            files = [Path(folder, name) for name in ("scene.rs", "settings.rs")]
            files[0].write_text(scene)
            files[1].write_text(window)
            refs = audit["collect"](files)
        return any(audit["matches"](signal, refs) for signal in audit["SIGNALS"]["SettingsLink"].split())

    def test_nested_update_in_aliased_button(self):
        scene = '''
            use glassloom::GlassButton as Button;
            Button::new("settings", "Open Settings", move |w, cx| {
                link.update(cx, |view, cx| view.show_settings(w, cx));
            })
        '''
        self.assertTrue(self.linked(scene))
        self.assertFalse(self.linked(scene, window="use glassloom::GlassSettingsWindow;"))

    def test_unrelated_button_and_settings_handler(self):
        button = 'GlassButton::new("save", "Save", move |w, cx| doc.save(w, cx))'
        for extra in ("; view.show_settings(w, cx);", ".disabled(view.show_settings())",
                      ", listen(|view| view.show_settings())"):
            with self.subTest(extra=extra):
                self.assertFalse(self.linked(button + extra))

    def test_nonexecutable_mentions(self):
        self.assertFalse(self.linked('''
            GlassButton::new("settings", "Open Settings", |_, _| {
                // view.show_settings(w, cx)
                log("view.show_settings()");
            })
        '''))
