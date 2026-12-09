"""Read and operate the real IUIAutomationTextPattern from outside the example process."""
import comtypes.client

UIA = comtypes.client.GetModule("UIAutomationCore.dll")


class FieldProvider:
    def __init__(self, hwnd, plain="Enter name", password="Enter password"):
        self.client = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
        self.root = self.client.ElementFromHandle(hwnd)
        self.plain = self.field(plain)
        self.password = self.field(password) if password else None

    def field(self, name):
        label = self.client.CreatePropertyCondition(UIA.UIA_NamePropertyId, name)
        edit = self.client.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_EditControlTypeId)
        fields = self.root.FindAll(UIA.TreeScope_Descendants, self.client.CreateAndCondition(label, edit))
        assert fields.Length == 1, name
        return fields.GetElement(0)

    def pattern(self):
        return self.plain.GetCurrentPattern(UIA.UIA_TextPatternId).QueryInterface(UIA.IUIAutomationTextPattern)

    def select(self, start, expected, length=None):
        r = self.pattern().DocumentRange
        begin, end = UIA.TextPatternRangeEndpoint_Start, UIA.TextPatternRangeEndpoint_End
        r.MoveEndpointByRange(end, r, begin)
        assert r.MoveEndpointByUnit(begin, UIA.TextUnit_Character, start) == start
        if length is None:
            r.ExpandToEnclosingUnit(UIA.TextUnit_Word)
        else:
            assert r.MoveEndpointByUnit(end, UIA.TextUnit_Character, length) == length
        assert r.GetText(-1) == expected, (start, length, r.GetText(-1), expected)
        r.Select()

    def read(self):
        text = self.pattern()
        doc = text.DocumentRange
        selection = text.GetSelection()
        assert selection.Length == 1
        selected = selection.GetElement(0)
        prefix = doc.Clone()
        prefix.MoveEndpointByRange(UIA.TextPatternRangeEndpoint_End, selected, UIA.TextPatternRangeEndpoint_Start)
        coords = selected.GetBoundingRectangles() or ()
        rect = self.plain.CurrentBoundingRectangle
        assert len(coords) % 4 == 0
        boxes = []
        for offset in range(0, len(coords), 4):
            x, y, w, h = coords[offset:offset + 4]
            boxes.append(dict(x=x - rect.left, y=y - rect.top, w=w, h=h))
        row = dict(value=doc.GetText(-1) or "", selected=selected.GetText(-1) or "",
                    start_utf16=len((prefix.GetText(-1) or "").encode("utf-16-le")) // 2,
                    rectangles=boxes, focus=self.client.GetFocusedElement().CurrentName)
        if self.password is not None:
            password = self.password
            row["password"] = dict(protected=bool(password.CurrentIsPassword),
                                  has_text_pattern=bool(password.GetCurrentPropertyValue(UIA.UIA_IsTextPatternAvailablePropertyId)),
                                  has_value_pattern=bool(password.GetCurrentPropertyValue(UIA.UIA_IsValuePatternAvailablePropertyId)),
                                  children=password.FindAll(UIA.TreeScope_Descendants, self.client.CreateTrueCondition()).Length)
        return row
