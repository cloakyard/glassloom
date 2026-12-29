// Windows PowerShell's UIAutomationClient predates FullDescription. Query
// that property through native UIA for the named rows of this window only.
#include <windows.h>
#include <uiautomation.h>
#include <cstdio>
#include <cstdlib>

#define CHECK(call) do { if (FAILED(call)) return 1; } while (0)

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    const auto handle = reinterpret_cast<HWND>(std::strtoull(argv[1], nullptr, 10));
    if (!handle || handle != GetForegroundWindow()) return 2;
    CHECK(CoInitializeEx(nullptr, COINIT_MULTITHREADED));
    IUIAutomation *client = nullptr;
    CHECK(CoCreateInstance(__uuidof(CUIAutomation), nullptr, CLSCTX_INPROC_SERVER,
                           IID_PPV_ARGS(&client)));
    IUIAutomationElement *root = nullptr;
    CHECK(client->ElementFromHandle(handle, &root));
    IUIAutomationCondition *condition = nullptr;
    VARIANT type{};
    type.vt = VT_I4;
    type.lVal = UIA_TreeItemControlTypeId;
    CHECK(client->CreatePropertyCondition(UIA_ControlTypePropertyId, type, &condition));
    IUIAutomationElementArray *rows = nullptr;
    CHECK(root->FindAll(TreeScope_Descendants, condition, &rows));
    int count = 0;
    CHECK(rows->get_Length(&count));
    for (int i = 0; i < count; ++i) {
        IUIAutomationElement *row = nullptr;
        CHECK(rows->GetElement(i, &row));
        BSTR name = nullptr;
        CHECK(row->get_CurrentName(&name));
        VARIANT value{};
        CHECK(row->GetCurrentPropertyValue(UIA_FullDescriptionPropertyId, &value));
        // The example uses unique ASCII titles and integer badge values.
        std::printf("%ls=%ls\n", name, value.vt == VT_BSTR && value.bstrVal ? value.bstrVal : L"");
        VariantClear(&value);
        SysFreeString(name);
        row->Release();
    }
    rows->Release();
    condition->Release();
    root->Release();
    client->Release();
    CoUninitialize();
    return count > 0 ? 0 : 1;
}
