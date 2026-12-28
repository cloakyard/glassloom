"""Exercise the Windows UIA publication race without a Windows desktop."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch


class COMError(Exception):
    def __init__(self, code):
        self.hresult = code


WINDOWS = Path(__file__).resolve().parents[1] / "ports/windows"
with patch.object(sys, "path", [str(WINDOWS), *sys.path]), patch.dict(
    sys.modules, comtypes=SimpleNamespace(COMError=COMError),
    desktop=SimpleNamespace(desktop=None), field_provider=SimpleNamespace(FieldProvider=None),
):
    import field_ranges


def provider(*reads):
    fields = Mock()
    fields.pattern.return_value.DocumentRange.GetText.side_effect = reads
    return fields


class DocumentPublication(unittest.TestCase):
    value = "a🌊e\u0301 lake"

    def setUp(self):
        self.now = 0.
        self.probe = Mock()
        self.open = Mock()
        clock = SimpleNamespace(monotonic=lambda: self.now, sleep=self.sleep)
        mocks = patch.multiple(field_ranges, FieldProvider=self.open, time=clock)
        mocks.start()
        self.addCleanup(mocks.stop)
        self.addCleanup(self.probe.assert_called_once_with,
                        "read-controls.ps1", "value", "Edit", "Enter name", self.value)

    def sleep(self, seconds):
        self.assertGreater(seconds, 0)
        self.assertLessEqual(seconds, .04)
        self.now += seconds

    def edit(self, fields):
        return field_ranges.set_value(self.probe, 42, fields, self.value)

    def test_pending_publication_keeps_the_live_provider(self):
        fields = provider("lake lake", "a🌊é lake", self.value)
        self.assertIs(self.edit(fields), fields)
        self.assertEqual(self.now, .08)
        self.open.assert_not_called()

    def test_stale_read_and_rebinding_recover_on_the_same_window(self):
        original = provider(COMError(-2147220991))
        fresh = provider("lake lake", self.value)
        self.open.side_effect = [COMError(0x80040201), fresh]
        self.assertIs(self.edit(original), fresh)
        original.pattern.return_value.DocumentRange.GetText.assert_called_once_with(-1)
        self.assertEqual(self.open.call_args_list, [call(42), call(42)])
        self.assertEqual(self.now, .12)

    def test_stale_edit_is_never_retried(self):
        self.probe.side_effect = COMError(-2147220991)
        fields = provider(self.value)
        with self.assertRaises(COMError):
            self.edit(fields)
        fields.pattern.assert_not_called()
        self.open.assert_not_called()

    def test_unrelated_com_error_fails_immediately(self):
        with self.assertRaises(COMError):
            self.edit(provider(COMError(0x80040200)))
        self.assertEqual(self.now, 0)
        self.open.assert_not_called()

    def test_provider_assertion_is_never_retried(self):
        self.open.side_effect = AssertionError("duplicate fields")
        with self.assertRaisesRegex(AssertionError, "duplicate fields"):
            self.edit(provider(COMError(-2147220991)))
        self.open.assert_called_once_with(42)

    def test_permanent_unavailability_preserves_cause_and_deadline(self):
        unavailable = COMError(-2147220991)
        self.open.side_effect = unavailable
        with self.assertRaisesRegex(RuntimeError, "Timed out") as failure:
            self.edit(provider(COMError(-2147220991)))
        self.assertIs(failure.exception.__cause__, unavailable)
        self.assertEqual(self.now, 5)

    def test_stale_text_after_rebinding_cannot_restart_the_deadline(self):
        self.open.return_value = provider(*(["old"] * 150))
        with self.assertRaisesRegex(RuntimeError, "Timed out"):
            self.edit(provider(COMError(-2147220991)))
        self.assertEqual(self.now, 5)
        self.open.assert_called_once_with(42)

    def test_late_rebinding_cannot_start_another_read(self):
        fresh = provider(self.value)
        def slow_open(_):
            self.now += 6
            return fresh
        self.open.side_effect = slow_open
        with self.assertRaisesRegex(RuntimeError, "Timed out"):
            self.edit(provider(COMError(-2147220991)))
        fresh.pattern.assert_not_called()

    def test_late_success_does_not_hide_timeout(self):
        def slow_read(_):
            self.now += 6
            return self.value
        fields = provider()
        fields.pattern.return_value.DocumentRange.GetText.side_effect = slow_read
        with self.assertRaisesRegex(RuntimeError, "Timed out"):
            self.edit(fields)


if __name__ == "__main__":
    unittest.main()
