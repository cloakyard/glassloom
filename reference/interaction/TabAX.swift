import ApplicationServices
import Foundation

// The same external client is invoked by NavigationReference and by the
// navigation example harness. Use only the window belonging to the supplied PID.
let args = CommandLine.arguments
guard args.count == 5, let pid = pid_t(args[1]), pid > 0 else { exit(2) }
let app = AXUIElementCreateApplication(pid)
func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &value)
    return value
}
func frame(_ node: AXUIElement) -> CGRect? {
    guard let origin = read(node, kAXPositionAttribute), let size = read(node, kAXSizeAttribute),
          CFGetTypeID(origin) == AXValueGetTypeID(), CFGetTypeID(size) == AXValueGetTypeID() else { return nil }
    var rect = CGRect.zero
    guard AXValueGetValue(origin as! AXValue, .cgPoint, &rect.origin),
          AXValueGetValue(size as! AXValue, .cgSize, &rect.size) else { return nil }
    return rect
}

var window: AXUIElement?
for _ in 0..<50 {
    if let windows = read(app, kAXWindowsAttribute) as? [AXUIElement], windows.count == 1 {
        window = windows[0]
        break
    }
    Thread.sleep(forTimeInterval: 0.05)
}
guard let window, let bounds = frame(window) else { print("Missing navigation window"); exit(3) }
func role(_ node: AXUIElement) -> String { read(node, kAXRoleAttribute) as? String ?? "" }
func label(_ node: AXUIElement) -> String {
    [kAXTitleAttribute, kAXDescriptionAttribute].compactMap { read(node, $0) as? String }
        .first { !$0.isEmpty } ?? ""
}
func describe(_ node: AXUIElement) -> [String: Any] {
    var actions: CFArray?
    AXUIElementCopyActionNames(node, &actions)
    var row: [String: Any] = ["role": role(node), "name": label(node),
                              "actions": (actions as? [String] ?? []).sorted()]
    if let box = frame(node) {
        row["windowPt"] = [box.minX - bounds.minX, box.minY - bounds.minY, box.width, box.height]
    }
    row["enabled"] = read(node, kAXEnabledAttribute) as? Bool
    row["focused"] = read(node, kAXFocusedAttribute) as? Bool
    if role(node) == kAXRadioButtonRole { row["selected"] = read(node, kAXValueAttribute) as? Bool }
    return row
}
var groups = [[String: Any]]()
var items = [[String: Any]]()
var buttons = [String]()
var targets = [AXUIElement]()
func visit(_ node: AXUIElement, group: Int? = nil, depth: Int = 0) {
    guard depth < 40 else { print("Excessive AX nesting"); exit(6) }
    var parent = group
    switch role(node) {
    case kAXTabGroupRole:
        parent = groups.count
        var row = describe(node)
        if let tabs = read(node, kAXTabsAttribute) as? [AXUIElement] { row["tabs"] = tabs.map(label) }
        groups.append(row)
    case kAXRadioButtonRole:
        var row = describe(node)
        row["group"] = group
        items.append(row)
        if label(node) == args[3] { targets.append(node) }
    case kAXButtonRole:
        if !label(node).isEmpty { buttons.append(label(node)) }
    default: break
    }
    for child in read(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
        visit(child, group: parent, depth: depth + 1)
    }
}
visit(window)
switch args[2] {
case "read":
    let result: [String: Any] = [
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "windowSizePt": [bounds.width, bounds.height], "groups": groups,
        "items": items, "buttons": buttons,
        "focusRole": read(app, kAXFocusedUIElementAttribute).map { role($0 as! AXUIElement) } ?? ""
    ]
    try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
        .write(to: URL(fileURLWithPath: args[4]))
case "select":
    guard targets.count == 1 else { print("Missing or ambiguous tab", args[3]); exit(4) }
    let status = AXUIElementPerformAction(targets[0], kAXPressAction as CFString)
    guard status == .success else { print("AXPress failed", args[3], status.rawValue); exit(5) }
default: exit(2)
}
