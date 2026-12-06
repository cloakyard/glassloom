// Test driver for the System Settings Display pane. The Rust library has no dependency on it.
import AppKit
import ApplicationServices

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

func attribute(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, key as CFString, &result) == .success else { return nil }
    return result
}

func switches(in element: AXUIElement, named identifier: String) -> [AXUIElement] {
    if attribute(element, "AXIdentifier") as? String == identifier,
       let role = attribute(element, "AXRole") as? String, ["AXCheckBox", "AXSwitch"].contains(role) {
        return [element]
    }
    let children = attribute(element, "AXChildren") as? [AXUIElement] ?? []
    return children.flatMap { switches(in: $0, named: identifier) }
}

func tintSliders(in element: AXUIElement) -> [AXUIElement] {
    if attribute(element, "AXRole") as? String == "AXSlider",
       attribute(element, "AXDescription") as? String == "Liquid Glass Tint Amount",
       (attribute(element, "AXMinValue") as? NSNumber)?.doubleValue == 0,
       (attribute(element, "AXMaxValue") as? NSNumber)?.doubleValue == 1 {
        return [element]
    }
    let children = attribute(element, "AXChildren") as? [AXUIElement] ?? []
    return children.flatMap { tintSliders(in: $0) }
}

let args = Array(CommandLine.arguments.dropFirst())
let settings = NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.systempreferences").first
let workspace = NSWorkspace.shared
if args.first == "tint" {
    guard AXIsProcessTrusted(), let settings else { fail("Open Appearance with Accessibility access.") }
    let matches = tintSliders(in: AXUIElementCreateApplication(settings.processIdentifier))
    guard matches.count == 1, let current = attribute(matches[0], "AXValue") as? NSNumber else {
        fail("Could not identify the Liquid Glass tint slider.")
    }
    if args.count == 1 { print(current.doubleValue); exit(0) }
    guard args.count == 2, let value = Double(args[1]), (0...1).contains(value),
          (attribute(matches[0], "AXEnabled") as? NSNumber)?.boolValue == true else {
        fail("Expected an enabled slider and a value between zero and one.")
    }
    if abs(current.doubleValue - value) > 0.00001 &&
        AXUIElementSetAttributeValue(matches[0], "AXValue" as CFString, NSNumber(value: value)) != .success {
        fail("Could not set Liquid Glass tint.")
    }
    exit(0)
}
switch args {
case ["contrast"]:
    print(workspace.accessibilityDisplayShouldIncreaseContrast ? "increased" : "standard")
case ["transparency"]:
    print(workspace.accessibilityDisplayShouldReduceTransparency ? "on" : "off")
case ["settings-running"]:
    print(settings == nil ? "no" : "yes")
case ["close-settings"]:
    _ = settings?.terminate()
default:
    guard args.count == 2, AXIsProcessTrusted(), let settings else {
        fail("The contrast fixture needs Accessibility access and the System Settings Display pane.")
    }
    let identifier: String
    let enabled: Bool
    switch (args[0], args[1]) {
    case ("contrast", "increased"), ("contrast", "standard"):
        identifier = "AX_INCREASE_CONTRAST"
        enabled = args[1] == "increased"
    case ("transparency", "on"), ("transparency", "off"):
        identifier = "AX_REDUCE_TRANSPARENCY"
        enabled = args[1] == "on"
    default:
        fail("Unknown display option.")
    }
    let targets = switches(in: AXUIElementCreateApplication(settings.processIdentifier), named: identifier)
    guard targets.count == 1, let value = attribute(targets[0], "AXValue") as? NSNumber else {
        fail("Could not identify the \(identifier) switch.")
    }
    if value.boolValue != enabled && AXUIElementPerformAction(targets[0], "AXPress" as CFString) != .success {
        fail("Could not press the \(identifier) switch.")
    }
}
