import ApplicationServices
import Foundation

// Read the full window hierarchy. Keep window chrome in the trace, including
// unnamed title-bar buttons, so the grader can distinguish it from content.
let args = CommandLine.arguments
guard args.count == 3, let pid = pid_t(args[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    let status = AXUIElementCopyAttributeValue(node, key as CFString, &result)
    guard status == .success || status == .attributeUnsupported || status == .noValue else {
        print("Failed to read", key, status.rawValue)
        exit(3)
    }
    return result
}
func tree(_ node: AXUIElement, depth: Int = 0) -> [String: Any] {
    guard depth < 32, let role = read(node, kAXRoleAttribute) as? String else { exit(4) }
    let children = read(node, kAXChildrenAttribute) as? [AXUIElement] ?? []
    var actions: CFArray?
    guard AXUIElementCopyActionNames(node, &actions) == .success else { exit(5) }
    var row: [String: Any] = ["role": role, "actions": (actions as? [String] ?? []).sorted(),
                              "children": children.map { tree($0, depth: depth+1) }]
    row["subrole"] = read(node, kAXSubroleAttribute) as? String
    row["focused"] = read(node, kAXFocusedAttribute) as? Bool
    return row
}
guard let windows = read(app, kAXWindowsAttribute) as? [AXUIElement], windows.count == 1,
      let focus = read(app, kAXFocusedUIElementAttribute),
      let size = read(windows[0], kAXSizeAttribute) else { exit(6) }
var bounds = CGSize.zero
guard AXValueGetValue(size as! AXValue, .cgSize, &bounds) else { exit(7) }
let result: [String: Any] = [
    "os": ProcessInfo.processInfo.operatingSystemVersionString,
    "windowPt": [bounds.width, bounds.height],
    "focusOnWindow": CFEqual(focus, windows[0]),
    "tree": tree(windows[0])
]
try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
    .write(to: URL(fileURLWithPath: args[2]))
