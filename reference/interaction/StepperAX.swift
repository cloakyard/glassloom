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

let observe = CommandLine.arguments.count == 4 && CommandLine.arguments.last == "--observe"
guard observe || CommandLine.arguments.count == 3, let pid = pid_t(CommandLine.arguments[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
var target: AXUIElement?
check(waitFor { target = findStepper(app); return target != nil }, "Missing Quantity AXIncrementor")
let node = target!
func value() -> Double? { read(node, kAXValueAttribute) as? Double }
check(read(node, kAXMinValueAttribute) as? Double == 0 && read(node, kAXMaxValueAttribute) as? Double == 20, "Stepper range")
if observe {
    let focused = read(app, kAXFocusedUIElementAttribute)
    let state: [String: Any] = [
        "value": value() as Any,
        "enabled": read(node, kAXEnabledAttribute) as? Bool as Any,
        "focused": read(node, kAXFocusedAttribute) as? Bool as Any,
        "focusRole": focused.flatMap { read($0 as! AXUIElement, kAXRoleAttribute) as? String } as Any,
        "focusedElementIsStepper": focused.map { CFEqual($0, node) } as Any
    ]
    try JSONSerialization.data(withJSONObject: state, options: [.prettyPrinted, .sortedKeys])
        .write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
    exit(0)
}
check(value() == 10, "Stepper starting value")
var values = [10]
for (action, expected) in [(kAXIncrementAction, 12), (kAXDecrementAction, 10)] {
    check(AXUIElementPerformAction(node, action as CFString) == .success, "Failed " + action)
    check(waitFor { value() == Double(expected) }, "Unexpected stepper value")
    values.append(expected)
}
func frame(_ element: AXUIElement) -> CGRect {
    var origin = CGPoint.zero
    var size = CGSize.zero
    guard let position = read(element, kAXPositionAttribute), let extent = read(element, kAXSizeAttribute),
          CFGetTypeID(position) == AXValueGetTypeID(), CFGetTypeID(extent) == AXValueGetTypeID(),
          AXValueGetValue(position as! AXValue, .cgPoint, &origin),
          AXValueGetValue(extent as! AXValue, .cgSize, &size) else { return .null }
    return CGRect(origin: origin, size: size)
}
let bounds = frame(node)
check(bounds.size == CGSize(width: 20, height: 24), "Unexpected AXIncrementor size")
let children = read(node, kAXChildrenAttribute) as? [AXUIElement] ?? []
check(children.count == 2, "Expected two arrow children")
var arrows = [[String: Any]]()
for (index, child) in children.enumerated() {
    let up = index == 0
    let subrole = up ? kAXIncrementArrowSubrole : kAXDecrementArrowSubrole
    check(read(child, kAXRoleAttribute) as? String == kAXButtonRole, "Missing button")
    check(read(child, kAXSubroleAttribute) as? String == subrole, "Missing " + subrole)
    let link = read(node, up ? kAXIncrementButtonAttribute : kAXDecrementButtonAttribute)
    check(link != nil && CFEqual(link!, child), "Incorrect arrow link")
    let area = frame(child).offsetBy(dx: -bounds.minX, dy: -bounds.minY)
    check(area == CGRect(x: 0, y: 12 * index, width: 20, height: 12), "Incorrect arrow frame: \(area)")
    check(AXUIElementPerformAction(child, kAXPressAction as CFString) == .success, "Failed arrow press")
    let expected = up ? 12 : 10
    check(waitFor { value() == Double(expected) }, "Unexpected arrow result")
    arrows.append(["subrole": subrole, "frame": [area.minX, area.minY, area.width, area.height], "value": expected])
}
let report: [String: Any] = ["role": kAXIncrementorRole, "label": "Quantity", "values": values,
                             "min": 0, "max": 20, "buttons": arrows]
try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
    .write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
