"""Inspect and edit live range controls through Windows UI Automation."""
import json
import time


class Ranges:
    """Keep the original COM elements across all redraws, including focus changes."""

    def __init__(self, hwnd, out, *names):
        import comtypes.client
        self.ui = ui = comtypes.client.GetModule("UIAutomationCore.dll")
        self.client = comtypes.client.CreateObject(ui.CUIAutomation, interface=ui.IUIAutomation)
        root = self.client.ElementFromHandle(hwnd)
        self.out = out
        self.history = {}
        self.nodes = {}
        self.patterns = {}
        # DWM can present the first frame before UIA publishes its children.
        # Only wait for initial discovery. Keep the same COM nodes thereafter.
        deadline = time.monotonic() + 1
        for name in names:
            condition = self.client.CreatePropertyCondition(ui.UIA_NamePropertyId, name)
            matches = root.FindAll(ui.TreeScope_Descendants, condition)
            while matches.Length == 0 and time.monotonic() < deadline:
                time.sleep(.025)
                matches = root.FindAll(ui.TreeScope_Descendants, condition)
            assert matches.Length == 1, (name, matches.Length)
            node = matches.GetElement(0)
            self.nodes[name] = node
            self.patterns[name] = node.GetCurrentPattern(ui.UIA_RangeValuePatternId).QueryInterface(
                ui.IUIAutomationRangeValuePattern)

    def record(self, state):
        rows = {}
        for name, node in self.nodes.items():
            value = self.patterns[name]
            rect = node.CurrentBoundingRectangle
            rows[name] = dict(control_type=node.CurrentControlType, orientation=node.CurrentOrientation,
                              role=node.CurrentLocalizedControlType, size=[rect.right - rect.left, rect.bottom - rect.top],
                              focused=bool(node.CurrentHasKeyboardFocus), enabled=bool(node.CurrentIsEnabled),
                              read_only=bool(value.CurrentIsReadOnly), value=value.CurrentValue,
                              limits=[value.CurrentMinimum, value.CurrentMaximum, value.CurrentSmallChange])
        self.history[state] = rows
        (self.out / "ranges.json").write_text(json.dumps(self.history, indent=2) + "\n")
        return rows

    def focus(self, name):
        node = self.nodes[name]
        node.SetFocus()
        deadline = time.monotonic() + 5
        while not node.CurrentHasKeyboardFocus:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Keyboard focus did not reach {name}")
            time.sleep(.025)

    def set(self, name, number):
        self.patterns[name].SetValue(number)
        time.sleep(.2)
