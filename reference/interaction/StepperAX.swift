import AppKit
import ApplicationServices

// External client for the public example. Query only the process we launched.
func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &result) == .success ? result : nil
}

func findStepper(_ node: AXUIElement, depth: Int = 0) -> AXUIElement? {
    if read(node, kAXRoleAttribute) as? String == kAXIncrementorRole,
       [kAXTitleAttribute, kAXDescriptionAttribute].contains(where: { read(node, $0) as? String == "Quantity" }) {
        return node
    }
    if depth < 10 {
        for child in read(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
            if let stepper = findStepper(child, depth: depth + 1) { return stepper }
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

guard CommandLine.arguments.count == 3, let pid = pid_t(CommandLine.arguments[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
var target: AXUIElement?
check(waitFor { target = findStepper(app); return target != nil }, "Missing Quantity AXIncrementor")
let node = target!
func value() -> Double? { read(node, kAXValueAttribute) as? Double }
check(read(node, kAXMinValueAttribute) as? Double == 0 && read(node, kAXMaxValueAttribute) as? Double == 20, "Stepper range")
check(value() == 10, "Stepper starting value")
var values = [10]
for (action, expected) in [(kAXIncrementAction, 12), (kAXDecrementAction, 10)] {
    check(AXUIElementPerformAction(node, action as CFString) == .success, "Failed " + action)
    check(waitFor { value() == Double(expected) }, "Unexpected stepper value")
    values.append(expected)
}
let report: [String: Any] = ["role": kAXIncrementorRole, "label": "Quantity", "values": values, "min": 0, "max": 20]
try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
    .write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
