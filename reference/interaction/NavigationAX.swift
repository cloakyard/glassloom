import ApplicationServices
import Foundation

// Query this fixture from another process so SwiftUI handles actual AX actions.
let args = CommandLine.arguments
guard args.count == 5, let pid = pid_t(args[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
func attribute(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &value)
    return value
}
func describe(_ node: AXUIElement) -> [String: Any] {
    let name = [kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute]
        .compactMap { attribute(node, $0) as? String }.first(where: { !$0.isEmpty }) ?? ""
    var row: [String: Any] = ["role": attribute(node, kAXRoleAttribute) as? String ?? "", "name": name]
    row["enabled"] = attribute(node, kAXEnabledAttribute) as? Bool
    if row["role"] as? String == "AXRadioButton" { row["selected"] = attribute(node, kAXValueAttribute) as? Bool }
    return row
}
var controls = [[String: Any]]()
var targets = [AXUIElement]()
func visit(_ node: AXUIElement) {
    let row = describe(node)
    let role = row["role"] as? String ?? ""
    if ["AXButton", "AXLink", "AXRadioButton", "AXTabGroup"].contains(role) {
        controls.append(row)
        if row["name"] as? String == args[3] { targets.append(node) }
    }
    for child in attribute(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] { visit(child) }
}
guard let windows = attribute(app, kAXWindowsAttribute) as? [AXUIElement], windows.count == 1 else { exit(3) }
visit(windows[0])
if args[2] == "read" {
    let focused = attribute(app, kAXFocusedUIElementAttribute).map { describe($0 as! AXUIElement) }
    let report: [String: Any] = ["controls": controls, "focused": focused as Any]
    try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        .write(to: URL(fileURLWithPath: args[4]))
} else {
    guard targets.count == 1 else { print("Expected one target", args[3], controls); exit(4) }
    let outcome: AXError
    switch args[2] {
    case "focus": outcome = AXUIElementSetAttributeValue(targets[0], kAXFocusedAttribute as CFString, kCFBooleanTrue)
    case "select": outcome = AXUIElementPerformAction(targets[0], kAXPressAction as CFString)
    default: exit(2)
    }
    guard outcome == .success else { print(args[2], args[3], outcome.rawValue); exit(5) }
}
