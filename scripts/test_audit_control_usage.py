"""Distinguish framework usage from incidental calls and shared example files."""
from pathlib import Path
import runpy
import tempfile
import unittest


audit = runpy.run_path(str(Path(__file__).with_name("audit-control-usage.py")))


class SharedExampleUsage(unittest.TestCase):
    def test_documented_counts_match_current_consumers(self):
        data = audit["inventory"]()
        rows = {row["name"]: row for row in data["entries"]}
        document = audit["OUTPUT"].with_suffix(".md").read_text()
        counts = [line.split("|")[1:-1] for line in document.splitlines() if line.startswith("| ")]
        self.assertGreater(len(counts), 1)
        for role, *values in counts[1:]:
            with self.subTest(role=role.strip()):
                row = rows[role.strip()]
                self.assertEqual([int(n) for n in values],
                                 [len(row[channel]) for channel in data["consumers"]])

    def test_read_only_the_shared_scenes_included_by_this_consumer(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            (base / "chart").mkdir()
            (base / "chart/unused.rs").touch()
            main = base / "chart.rs"
            main.write_text('#[path = "chart/scene.rs"]\nmod scene;\n')
            scene = base / "chart/scene.rs"
            scene.write_text('include!("../motion.rs");')
            motion = base / "motion.rs"
            motion.write_text("GlassMaterialSurface::new(thickness, radius)")
            self.assertEqual(audit["example_sources"](main), {main, scene, motion})

    def test_relative_layout_does_not_count_as_a_container_shape(self):
        _, signals = audit["classify"]("ContainerRelativeShape", "GlassContainerShape::relative", set())
        with tempfile.TemporaryDirectory() as folder:
            scene = Path(folder, "scene.rs")
            for call, expected in [
                ("div().relative()", False),
                ("div().relative( /* layout */ )", False),
                ("shape.relative(rgb(MINT))", True),
                ("GlassContainerShape::relative(shape, color)", True),
            ]:
                with self.subTest(call=call):
                    scene.write_text("let shape = GlassContainerShape::new(g, radius);\n" + call)
                    refs = audit["collect"]([scene])
                    self.assertEqual(any(audit["matches"](s, refs) for s in signals), expected)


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
