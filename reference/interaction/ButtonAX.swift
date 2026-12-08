import Cocoa
import ApplicationServices

// Traverse the same public AX tree that an external accessibility client reads.
private func buttonNode(pid: pid_t, title: String) -> AXUIElement? {
    func attribute(_ node: AXUIElement, _ name: String) -> CFTypeRef? {
        var value: CFTypeRef?
        return AXUIElementCopyAttributeValue(node, name as CFString, &value) == .success ? value : nil
    }
    func visit(_ node: AXUIElement, _ depth: Int) -> AXUIElement? {
        if attribute(node, kAXRoleAttribute) as? String == kAXButtonRole,
           [kAXTitleAttribute, kAXDescriptionAttribute].contains(where: { attribute(node, $0) as? String == title }) {
            return node
        }
        guard depth < 12 else { return nil }
        for child in attribute(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
            if let match = visit(child, depth + 1) { return match }
        }
        return nil
    }
    let app = AXUIElementCreateApplication(pid)
    for window in attribute(app, kAXWindowsAttribute) as? [AXUIElement] ?? [] {
        if let node = visit(window, 0) { return node }
    }
    return nil
}

let arguments = CommandLine.arguments
guard (3...4).contains(arguments.count), let pid = pid_t(arguments[1]) else { exit(2) }
let title = arguments.count == 4 ? arguments[3] : "Soundings"
let node = buttonNode(pid: pid, title: title)
if arguments[2] == "absent" { exit(node == nil ? 0 : 1) }
guard let node else {
    FileHandle.standardError.write(Data("AXButton \(title) missing from the window\n".utf8))
    exit(1)
}
if arguments[2] == "focus" {
    let status = AXUIElementSetAttributeValue(node, kAXFocusedAttribute as CFString, kCFBooleanTrue)
    guard status == .success || status == .attributeUnsupported else { exit(1) }
    // A focus request can be accepted before GPUI paints the new AX state.
    // Send it once, then observe the same node through the next frames.
    for _ in 0..<25 {
        var value: CFTypeRef?
        let read = AXUIElementCopyAttributeValue(node, kAXFocusedAttribute as CFString, &value)
        // SwiftUI can expose AXFocused with no value when navigation is off.
        guard read == .success || read == .noValue || read == .attributeUnsupported else {
            FileHandle.standardError.write(Data("AXFocused read failed (\(read.rawValue))\n".utf8))
            exit(1)
        }
        if value as? Bool == true { exit(0) }
        if status == .attributeUnsupported || read == .attributeUnsupported { break }
        Thread.sleep(forTimeInterval: 0.02)
    }
    exit(3)
}
var enabled: CFTypeRef?
var actions: CFArray?
guard AXUIElementCopyAttributeValue(node, kAXEnabledAttribute as CFString, &enabled) == .success,
      AXUIElementCopyActionNames(node, &actions) == .success else { exit(1) }
let isEnabled = enabled as? Bool == true
let result = AXUIElementPerformAction(node, kAXPressAction as CFString)
if arguments[2] == "enabled" {
    guard isEnabled, (actions as? [String])?.contains(kAXPressAction) == true, result == .success else { exit(1) }
} else if arguments[2] != "disabled" || isEnabled { exit(1) }
