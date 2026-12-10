import Cocoa
import ApplicationServices

func attr(_ node: AXUIElement, _ name: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(node, name as CFString, &value) == .success else { return nil }
    return value
}

let pid = pid_t(CommandLine.arguments[1])!
let phase = CommandLine.arguments[2]
let directory = URL(fileURLWithPath: CommandLine.arguments[3])
var items: [[String: Any]] = []
var target: AXUIElement?

func visit(_ node: AXUIElement, parentRole: String, depth: Int) {
    let role = attr(node, kAXRoleAttribute) as? String ?? ""
    let name = (attr(node, kAXTitleAttribute) as? String) ?? (attr(node, kAXDescriptionAttribute) as? String) ?? ""
    var row: [String: Any] = ["role": role, "parentRole": parentRole, "name": name]
    for (key, attribute) in [("value", kAXValueAttribute), ("enabled", kAXEnabledAttribute), ("focused", kAXFocusedAttribute)] {
        if let value = attr(node, attribute) as? NSNumber { row[key] = value }
    }
    if let subrole = attr(node, kAXSubroleAttribute) as? String { row["subrole"] = subrole }
    items.append(row)
    if (phase.hasPrefix("switch-") || phase.hasPrefix("check-")) && name == "Soundings" && role == "AXCheckBox" { target = node }
    if name == (phase == "disabled" ? "Far" : "Mid") && ["AXRadioButton","AXButton"].contains(role) { target = node }
    if depth < 10 {
        for child in attr(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] { visit(child, parentRole: role, depth: depth+1) }
    }
}
let app = AXUIElementCreateApplication(pid)
guard let window = (attr(app, kAXWindowsAttribute) as? [AXUIElement])?.first else { exit(1) }
visit(window, parentRole: "AXApplication", depth: 0)
try JSONSerialization.data(withJSONObject: items, options: [.prettyPrinted,.sortedKeys])
    .write(to: directory.appendingPathComponent(phase + "-ax.json"))
if phase.hasPrefix("check-") && !["check-ax", "check-disabled"].contains(phase) { exit(0) }
if phase != "rest" && phase != "switch-rest" {
    guard let target else { exit(2) }
    let status = AXUIElementPerformAction(target, kAXPressAction as CFString)
    if ["press-mid", "switch-press", "check-ax"].contains(phase) && status != .success { exit(3) }
}
