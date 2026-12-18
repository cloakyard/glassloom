"""Reject menu regressions even if activation ultimately calls the right function."""
import copy
import json
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT/"evidence/interaction/menu"
TREE = runpy.run_path(str(ROOT/"scripts/verify-menu-tree.py"))
HANDOFF = runpy.run_path(str(ROOT/"scripts/verify-menu-handoff.py"))


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((MENU/"tree/light/x11-1.json").read_text())["steps"]
        self.leaf = self.rows["grandchild"]

    def check_leaf(self):
        TREE["check_step"](self.leaf, "grandchild", False, "None / 0")

    def test_nested_focus_is_unique(self):
        self.leaf["items"]["Style"]["focused"] = True
        with self.assertRaisesRegex(AssertionError, "command focus"):
            self.check_leaf()

    def test_ancestors_stay_expanded(self):
        self.leaf["items"]["Weight"]["description"] = "Submenu, collapsed"
        with self.assertRaises(AssertionError):
            self.check_leaf()

    def test_disabled_leaf_exposes_no_click(self):
        self.leaf["items"]["Medium"]["actions"] = ["click"]
        with self.assertRaisesRegex(AssertionError, "action"):
            self.check_leaf()

    def test_separator_offset_matters(self):
        self.leaf["items"]["Fine"]["rect"][1] -= 11
        with self.assertRaisesRegex(AssertionError, "branch placement|row placement"):
            self.check_leaf()

    def test_retained_child_after_left(self):
        self.rows["root"]["menus"].append("Style")
        with self.assertRaisesRegex(AssertionError, "panels"):
            TREE["check_step"](self.rows["root"], "root", False, "None / 0")

    def test_diagonal_must_cross_another_row(self):
        self.rows["diagonal"]["crossing"] = [210, 170]
        with self.assertRaisesRegex(AssertionError, "missed sibling"):
            TREE["check_step"](self.rows["diagonal"], "diagonal", False, "Heavy / 1")

    def test_hovering_a_sibling_must_eventually_replace_the_submenu(self):
        self.rows["dwell"]["menus"].append("Style")
        with self.assertRaisesRegex(AssertionError, "panels"):
            TREE["check_step"](self.rows["dwell"], "dwell", False, "Heavy / 3")

    def test_press_through_activates_once(self):
        self.rows["drag"]["status"] = "Fine / 3"
        with self.assertRaisesRegex(AssertionError, "command count"):
            TREE["check_step"](self.rows["drag"], "drag", False, "Fine / 2")

    def test_focus_returns_after_activation(self):
        self.rows["keyboard"]["trigger_focused"] = False
        with self.assertRaisesRegex(AssertionError, "trigger focus"):
            TREE["check_step"](self.rows["keyboard"], "keyboard", False, "Heavy / 1")


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.folder = MENU/"tree/previews/linux/light"
        self.rows = json.loads((self.folder/"x11-1.json").read_text())["steps"]

    def test_child_can_be_visible_while_the_parent_owns_the_keys(self):
        row = self.rows["preview"]
        TREE["check_step"](row, "preview", False, "None / 0", previews=True)
        row["items"]["Fine"]["focused"] = True
        with self.assertRaisesRegex(AssertionError, "command focus"):
            TREE["check_step"](row, "preview", False, "None / 0", previews=True)

    def test_moving_past_a_preview_does_not_leave_a_child_panel(self):
        with self.assertRaisesRegex(AssertionError, "panels"):
            TREE["check_step"](self.rows["parent"], "past", False, "None / 0", previews=True)

    def test_neutral_path_cannot_take_the_active_accent(self):
        row = self.rows["grandchild"]
        items = row["items"]
        frame = TREE["read"](self.folder/"x11-1.png")
        start = 340 * TREE["PREVIEW_IMAGES"].index("grandchild")
        crop = frame[start:start+340].copy()
        selected = {"Style", "Weight", "Fine"}
        def grade():
            TREE["check_paint"](crop, items, selected, "grandchild", 1, "light", "Fine")
        grade()
        x, y, width, height = map(int, items["Style"]["rect"])
        crop[y:y+height, x:x+width] = (0, 122, 255)
        with self.assertRaisesRegex(AssertionError, "paint"):
            grade()
        crop[y:y+height, x:x+width] = (255, 255, 255)
        with self.assertRaisesRegex(AssertionError, "ancestor paint"):
            grade()


class WindowsTreeTests(unittest.TestCase):
    def setUp(self):
        self.folder = MENU/"tree/windows/light"
        states = json.loads((self.folder/"observations.json").read_text())["states"]
        self.tree = {s["state"]: s["automation"] for s in states}

    def test_branch_must_still_support_invoke_after_opening(self):
        tree = self.tree["weight"]
        row = next(n for n in tree["controls"] if n["role"] == "MenuItem" and n["name"] == "Style")
        row["invoke"] = False
        with self.assertRaisesRegex(AssertionError, "invoke"):
            TREE["check_automation"](tree, "weight")

    def test_focus_and_selection_are_distinct(self):
        tree = self.tree["weight"]
        tree["focused"] = next(n for n in tree["controls"] if n["role"] == "MenuItem" and n["name"] == "Weight")
        with self.assertRaisesRegex(AssertionError, "focus"):
            TREE["check_automation"](tree, "weight")

    def test_parent_and_grandchild_are_both_highlighted(self):
        items, selected = TREE["check_automation"](self.tree["weight"], "weight")
        self.assertEqual(selected, {"Style", "Weight", "Fine"})
        stale = TREE["read"](self.folder/"back.png")
        with self.assertRaisesRegex(AssertionError, "paint"):
            TREE["check_paint"](stale, items, selected, "weight", 1)

    def test_closed_frame_is_only_valid_at_first_observation(self):
        rest = TREE["read"](self.folder/"initial.png")
        self.assertFalse(TREE["panel_visible"](rest, rest, self.tree["layers"], "layers-first"))
        with self.assertRaisesRegex(AssertionError, "missing panel"):
            TREE["panel_visible"](rest, rest, self.tree["layers"], "layers")

    def test_return_focus_belongs_to_trigger(self):
        tree = self.tree["return"]
        tree["focused"] = self.tree["layers"]["focused"]
        with self.assertRaisesRegex(AssertionError, "focus"):
            TREE["check_automation"](tree, "return")


class HandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = json.loads((MENU/"handoff/results.json").read_text())

    def test_double_submission_cannot_be_a_handoff(self):
        data = copy.deepcopy(self.saved["windows"])
        row = next(p["adaptive"] for p in data["light"].values()
                   if any(s.startswith("handoff_us=") for s in p["adaptive"]["timing"]))
        row["timing"].append("probe_us=100..120")
        with self.assertRaisesRegex(AssertionError, "worker event"):
            HANDOFF["grade"](data)
