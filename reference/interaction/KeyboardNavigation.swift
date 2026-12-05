// Opt-in test helper for the English macOS Keyboard settings pane.
import AppKit
import ApplicationServices

func value(_ element: AXUIElement, _ attribute: String) -> CFTypeRef? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, attribute as CFString, &result) == .success else { return nil }
    return result
}

func switches(_ element: AXUIElement) -> [AXUIElement] {
    if value(element, kAXRoleAttribute) as? String == kAXCheckBoxRole,
       let title = value(element, kAXTitleUIElementAttribute),
       CFGetTypeID(title) == AXUIElementGetTypeID(),
       (value(title as! AXUIElement, kAXValueAttribute) as? String)?.lowercased() == "keyboard navigation" {
        return [element]
    }
    return (value(element, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap(switches)
}

let settings = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.systempreferences").first
let op = CommandLine.arguments.last
if op == "settings-running" { print(settings == nil ? "no" : "yes"); exit(0) }
if op == "close-settings" { _ = settings?.terminate(); exit(0) }
guard let settings, AXIsProcessTrusted() else { exit(1) }
let matches = switches(AXUIElementCreateApplication(settings.processIdentifier))
guard matches.count == 1, let number = value(matches[0], kAXValueAttribute) as? NSNumber else { exit(1) }
switch op {
case "read": print(number.boolValue ? "on" : "off")
case "on", "off":
    if number.boolValue != (op == "on") {
        guard AXUIElementPerformAction(matches[0], kAXPressAction as CFString) == .success else { exit(1) }
    }
default: exit(2)
}
