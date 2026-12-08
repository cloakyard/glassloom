import AppKit
import ApplicationServices

func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success ? value : nil
}

var result = [String: [String: Any]]()
func visit(_ node: AXUIElement, depth: Int = 0) {
    let role = read(node, kAXRoleAttribute) as? String ?? ""
    guard role != kAXMenuBarRole, depth < 8 else { return }
    if let name = read(node, kAXDescriptionAttribute) as? String ?? read(node, kAXTitleAttribute) as? String,
       ["Download", "Sync", "Capacity", "Reserve"].contains(name) {
        let value = read(node, kAXValueAttribute) as? Double
        let minimum = read(node, kAXMinValueAttribute) as? Double
        let maximum = read(node, kAXMaxValueAttribute) as? Double
        var writable: DarwinBoolean = false
        guard result[name] == nil,
              AXUIElementIsAttributeSettable(node, kAXValueAttribute as CFString, &writable) == .success else { exit(2) }
        var actions: CFArray?
        guard AXUIElementCopyActionNames(node, &actions) == .success else { exit(3) }
        result[name] = ["role": role, "min": minimum as Any, "max": maximum as Any, "value": value as Any,
                        "writable": writable.boolValue, "actions": actions as? [String] ?? []]
    }
    for child in read(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
        visit(child, depth: depth + 1)
    }
}

guard CommandLine.arguments.count == 3, let pid = pid_t(CommandLine.arguments[1]) else { exit(1) }
visit(AXUIElementCreateApplication(pid))
try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
    .write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
if result.count != 4 { exit(4) }
