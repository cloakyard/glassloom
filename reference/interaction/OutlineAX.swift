import ApplicationServices
import Foundation

// This process has no view handles. Ask the application's public AX server for
// a small range, then act on the same row after it has entered the viewport.
func attribute(_ node: AXUIElement, _ name: String) -> CFTypeRef? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(node, name as CFString, &result) == .success else { return nil }
    return result
}

func elements(_ node: AXUIElement, _ key: String) -> [AXUIElement] {
    attribute(node, key) as? [AXUIElement] ?? []
}

func label(_ node: AXUIElement) -> String {
    for name in [kAXDescriptionAttribute, kAXTitleAttribute, kAXValueAttribute] {
        if let value = attribute(node, name) as? String, !value.isEmpty { return value }
    }
    return ""
}

func findOutline(_ node: AXUIElement, _ depth: Int = 0) -> AXUIElement? {
    if attribute(node, kAXRoleAttribute) as? String == "AXOutline" { return node }
    if depth < 8 {
        for child in elements(node, kAXChildrenAttribute) {
            if let tree = findOutline(child, depth + 1) { return tree }
        }
    }
    return nil
}

let args = CommandLine.arguments
guard args.count == 4, let pid = pid_t(args[1]), AXIsProcessTrusted() else { exit(2) }
let app = AXUIElementCreateApplication(pid)
let table = args[2] == "table"
let output = URL(fileURLWithPath: args[3])
var trace = [[String: Any]]()
var found: AXUIElement?
for _ in 0..<100 {
    if let window = elements(app, kAXWindowsAttribute).first, let node = findOutline(window) {
        found = node
        break
    }
    Thread.sleep(forTimeInterval: 0.1)
}
guard let tree = found else { print("No AXOutline in application windows"); exit(3) }

func rows(_ start: Int, _ length: Int) -> [AXUIElement] {
    var result: CFArray?
    let status = AXUIElementCopyAttributeValues(tree, "AXRows" as CFString, start, length, &result)
    if status != .success { print("AXRows", status.rawValue) }
    return result as? [AXUIElement] ?? []
}

func record(_ name: String, _ status: AXError = .success, _ target: AXUIElement? = nil) throws {
    Thread.sleep(forTimeInterval: 0.35)
    var count = 0
    let read = AXUIElementGetAttributeValueCount(tree, "AXRows" as CFString, &count)
    let visible = elements(tree, "AXVisibleRows")
    var item: [String: Any] = [
        "state": name, "status": status.rawValue, "countStatus": read.rawValue, "count": count,
        "visible": visible.map(label), "selected": elements(tree, "AXSelectedRows").map(label),
        "focused": visible.filter { attribute($0, kAXFocusedAttribute) as? Bool == true }.map(label)
    ]
    if let row = target {
        var actions: CFArray?
        _ = AXUIElementCopyActionNames(row, &actions)
        item["actions"] = actions as? [String] ?? []
        item["label"] = label(row)
        item["retained"] = visible.contains { CFEqual(row, $0) }
    }
    trace.append(item)
    let data = try JSONSerialization.data(withJSONObject: trace, options: [.prettyPrinted, .sortedKeys])
    try data.write(to: output, options: .atomic)
    print(name, status.rawValue, item["visible"]!, item["selected"]!)
}

func row(_ index: Int) -> AXUIElement {
    let page = rows(index, 1)
    guard let result = page.first, page.count == 1 else { print("Missing row", index); exit(4) }
    return result
}

try record("initial")
if !table {
    let local = row(2)
    try record("expand", AXUIElementSetAttributeValue(local, "AXDisclosing" as CFString, kCFBooleanTrue), local)
}
let first = row(0)
let last = row(table ? 12 : 5)
try record("outside", .success, last)
try record("scroll", AXUIElementPerformAction(last, "AXScrollToVisible" as CFString), last)
try record("last", AXUIElementPerformAction(last, kAXPressAction as CFString), last)
try record("first", AXUIElementPerformAction(first, kAXPressAction as CFString), first)
try record("focus", AXUIElementSetAttributeValue(last, kAXFocusedAttribute as CFString, kCFBooleanTrue), last)
