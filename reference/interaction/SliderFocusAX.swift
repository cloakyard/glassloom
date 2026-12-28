import AppKit
import ApplicationServices

// Read only the Distance slider belonging to the launched fixture.
func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success ? value : nil
}

func findSlider(_ node: AXUIElement, depth: Int = 0) -> AXUIElement? {
    if read(node, kAXRoleAttribute) as? String == kAXSliderRole,
       [kAXTitleAttribute, kAXDescriptionAttribute].contains(where: { read(node, $0) as? String == "Distance" }) {
        return node
    }
    if depth < 10 {
        for child in read(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
            if let slider = findSlider(child, depth: depth + 1) { return slider }
        }
    }
    return nil
}

guard CommandLine.arguments.count == 4, let pid = pid_t(CommandLine.arguments[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
guard let node = findSlider(app) else { fatalError("Distance slider missing") }
var status: AXError?
switch CommandLine.arguments[3] {
case "focus":
    status = AXUIElementSetAttributeValue(node, kAXFocusedAttribute as CFString, kCFBooleanTrue)
case "increment":
    status = AXUIElementPerformAction(node, kAXIncrementAction as CFString)
case "observe": break
default: exit(2)
}
if status != nil { Thread.sleep(forTimeInterval: 0.18) }
let focused = read(app, kAXFocusedUIElementAttribute)
let report: [String: Any] = [
    "label": "Distance",
    "role": read(node, kAXRoleAttribute) as Any,
    "actionStatus": status?.rawValue as Any,
    "enabled": read(node, kAXEnabledAttribute) as Any,
    "focused": read(node, kAXFocusedAttribute) as Any,
    "focusRole": focused.map { read($0 as! AXUIElement, kAXRoleAttribute) as Any } as Any,
    "focusIsSlider": focused.map { CFEqual($0, node) } as Any,
    "value": read(node, kAXValueAttribute) as Any,
    "min": read(node, kAXMinValueAttribute) as Any,
    "max": read(node, kAXMaxValueAttribute) as Any
]
try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
    .write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
