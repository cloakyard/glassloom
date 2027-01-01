import AppKit
import ApplicationServices

// External client for the public example. Query only the process we launched.
func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &result) == .success ? result : nil
}

func findSlider(_ node: AXUIElement, depth: Int = 0) -> AXUIElement? {
    if read(node, kAXRoleAttribute) as? String == kAXSliderRole,
       [kAXTitleAttribute, kAXDescriptionAttribute].contains(where: { read(node, $0) as? String == "Glass strength" }) {
        return node
    }
    if depth < 10 {
        for child in read(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] where !CFEqual(node, child) {
            if let slider = findSlider(child, depth: depth + 1) { return slider }
        }
    }
    return nil
}

func check(_ condition: @autoclosure () -> Bool, _ message: String) {
    if !condition() {
        FileHandle.standardError.write(Data((message + "\n").utf8))
        exit(1)
    }
}
func waitFor(_ condition: () -> Bool) -> Bool {
    for _ in 0..<100 {
        if condition() { return true }
        Thread.sleep(forTimeInterval: 0.05)
    }
    return false
}

guard CommandLine.arguments.count == 2, let pid = pid_t(CommandLine.arguments[1]) else { exit(2) }
check(AXIsProcessTrusted(), "External AX client requires macOS Accessibility access")
let app = AXUIElementCreateApplication(pid)
var target: AXUIElement?
if !waitFor({ target = findSlider(app); return target != nil }) {
    let windows = read(app, kAXWindowsAttribute) as? [AXUIElement] ?? []
    check(windows.isEmpty || !windows.allSatisfy { CFEqual($0, app) },
          "External AX enumeration failed. AXWindows returned only the application itself")
    // Some applications expose windows separately from AXChildren.
    target = windows.lazy.compactMap { findSlider($0) }.first
    check(target != nil, "Missing Glass strength AXSlider")
}
let slider = target!
func value() -> Double? { read(slider, kAXValueAttribute) as? Double }
check(read(slider, kAXMinValueAttribute) as? Double == 0, "Minimum missing")
check(read(slider, kAXMaxValueAttribute) as? Double == 100, "Maximum missing")
check(value() == 50, "Expected initial value 50")
check(AXUIElementSetAttributeValue(slider, kAXFocusedAttribute as CFString, kCFBooleanTrue) == .success,
      "Focus request failed")
check(waitFor { read(slider, kAXFocusedAttribute) as? Bool == true }, "Focus missing")
var observations: [String: Double] = ["initial": 50]
for (action, expected) in [(kAXIncrementAction, 55.0), (kAXDecrementAction, 50.0)] {
    check(AXUIElementPerformAction(slider, action as CFString) == .success, "Failed " + action)
    check(waitFor { value() == expected }, "Unexpected value after " + action)
    observations[action] = value()
}
for (request, expected) in [(73, 75.0), (-5, 0.0), (110, 100.0)] {
    check(AXUIElementSetAttributeValue(slider, kAXValueAttribute as CFString, NSNumber(value: request)) == .success,
          "Setting slider value failed")
    check(waitFor { value() == expected }, "Failed to snap or clamp slider value")
    observations["set_\(request)"] = value()
}
let report: [String: Any] = ["role": kAXSliderRole, "name": "Glass strength", "focused": true,
                             "minimum": 0, "maximum": 100, "values": observations]
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]))
print()
