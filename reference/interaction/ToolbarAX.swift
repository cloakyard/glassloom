import AppKit
import ApplicationServices

// Inspect only the public toolbar example launched by the test script.
guard CommandLine.arguments.count == 2, let pid = pid_t(CommandLine.arguments[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
let gaps = [0, 4, 8, 12, 16, 24, 32, 48]

func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &result) == .success ? result : nil
}

func buttons(_ node: AXUIElement, depth: Int = 0) -> [AXUIElement] {
    guard depth < 12 else { return [] }
    if read(node, kAXRoleAttribute) as? String == kAXButtonRole,
       label(node).hasPrefix("Gap ") { return [node] }
    return (read(node, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap { buttons($0, depth: depth + 1) }
}

func label(_ node: AXUIElement) -> String {
    [kAXTitleAttribute, kAXDescriptionAttribute].compactMap { read(node, $0) as? String }
        .first { !$0.isEmpty } ?? ""
}

func frame(_ node: AXUIElement) -> CGRect? {
    guard let position = read(node, kAXPositionAttribute), let size = read(node, kAXSizeAttribute),
          CFGetTypeID(position) == AXValueGetTypeID(), CFGetTypeID(size) == AXValueGetTypeID() else { return nil }
    var rect = CGRect.zero
    guard AXValueGetValue(position as! AXValue, .cgPoint, &rect.origin),
          AXValueGetValue(size as! AXValue, .cgSize, &rect.size) else { return nil }
    return rect
}

func waitFor(_ message: String, _ predicate: () -> Bool) {
    for _ in 0..<100 {
        if predicate() { return }
        Thread.sleep(forTimeInterval: 0.05)
    }
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}

var tools = [AXUIElement]()
waitFor("Missing eight toolbar buttons") {
    tools = buttons(app).sorted { (frame($0)?.minX ?? 0) < (frame($1)?.minX ?? 0) }
    return tools.count == gaps.count
}
precondition(tools.map(label) == gaps.map { "Gap \($0) pt" })
var rows = [[String: Any]]()
for (node, gap) in zip(tools, gaps) {
    precondition(AXUIElementSetAttributeValue(node, kAXFocusedAttribute as CFString, kCFBooleanTrue) == .success)
    waitFor("Focus failed at \(gap)") { read(node, kAXFocusedAttribute) as? Bool == true }
    precondition(AXUIElementPerformAction(node, kAXPressAction as CFString) == .success)
    var measured = [CGFloat]()
    waitFor("Wrong button bounds after selecting \(gap)") {
        let boxes = tools.compactMap(frame)
        guard boxes.count == gaps.count, boxes.allSatisfy({ $0.size == CGSize(width: 48, height: 48) }) else { return false }
        measured = zip(boxes, boxes.dropFirst()).map { $1.minX - $0.maxX }
        return measured.allSatisfy { abs($0 - CGFloat(gap)) < 0.1 }
    }
    rows.append(["button": label(node), "focused": true, "gaps_pt": measured])
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys]))
print()
