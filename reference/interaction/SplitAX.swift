// External Accessibility client. The host is an ordinary example executable.
import AppKit
import ApplicationServices

func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success ? value : nil
}

func label(_ node: AXUIElement) -> String {
    [kAXTitleAttribute, kAXDescriptionAttribute].compactMap { read(node, $0) as? String }
        .first(where: { !$0.isEmpty }) ?? ""
}

func elements(_ node: AXUIElement, _ role: String, depth: Int = 0) -> [AXUIElement] {
    if read(node, kAXRoleAttribute) as? String == role { return [node] }
    guard depth < 12 else { return [] }
    return (read(node, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap {
        elements($0, role, depth: depth + 1)
    }
}

func require(_ ok: Bool, _ message: String) throws {
    if !ok { throw NSError(domain: message, code: 1) }
}

func pause(_ seconds: Double) {
    RunLoop.current.run(until: Date(timeIntervalSinceNow: seconds))
}

func frame(_ node: AXUIElement) throws -> CGRect {
    var size = CGSize.zero, origin = CGPoint.zero
    guard let p = read(node, kAXPositionAttribute), let s = read(node, kAXSizeAttribute),
          AXValueGetValue(p as! AXValue, .cgPoint, &origin),
          AXValueGetValue(s as! AXValue, .cgSize, &size) else {
        throw NSError(domain: "No frame for " + label(node), code: 2)
    }
    return CGRect(origin: origin, size: size)
}

func describe(_ node: AXUIElement, in window: CGRect) throws -> [String: Any] {
    let bounds = try frame(node)
    var result: [String: Any] = ["rect": [bounds.minX - window.minX, bounds.minY - window.minY,
                                          bounds.width, bounds.height]]
    for key in [kAXMinValueAttribute, kAXMaxValueAttribute, kAXValueAttribute, kAXOrientationAttribute,
                kAXFocusedAttribute, kAXEnabledAttribute] {
        result[key] = read(node, key)
    }
    var writable = DarwinBoolean(false)
    AXUIElementIsAttributeSettable(node, kAXValueAttribute as CFString, &writable)
    result["writable"] = writable.boolValue
    var names: CFArray?
    AXUIElementCopyActionNames(node, &names)
    result["actions"] = (names as? [String] ?? []).sorted()
    return result
}

struct Input: Decodable {
    let step: String
    let action: String
    let target: String
    let value: Double?
}

final class Notifications {
    var records = [(String, AXUIElement)]()
}

func replay() throws {
    let args = CommandLine.arguments
    try require(args.count == 4 && AXIsProcessTrusted(), "Expected a trusted external AX client")
    let steps = try JSONDecoder().decode([Input].self, from: Data(contentsOf: URL(fileURLWithPath: args[2])))
    let output = URL(fileURLWithPath: args[3])
    let process = Process()
    process.executableURL = URL(fileURLWithPath: args[1])
    try process.run()
    defer { if process.isRunning { process.terminate() } }
    let pid = process.processIdentifier
    let app = AXUIElementCreateApplication(pid)
    var first: AXUIElement?
    for _ in 0..<80 {
        pause(0.15)
        if let window = (read(app, kAXWindowsAttribute) as? [AXUIElement])?.first,
           !elements(window, kAXSplitterRole).isEmpty || !elements(window, kAXButtonRole).isEmpty {
            first = window
            break
        }
    }
    guard let window = first else { throw NSError(domain: "No accessible example window", code: 3) }
    // AppKit can round a centered origin and the opposite edge separately.
    // Set the fixture's client height before observing events. A spare point
    // changes the midpoint and the maximum of the nested vertical split.
    let heights: [String: CGFloat] = ["splits": 480, "scroll_bars": 400, "waypoints": 440]
    if let height = heights[URL(fileURLWithPath: args[1]).lastPathComponent] {
        var size = try frame(window).size
        let content = NSRect(x: 0, y: 0, width: size.width, height: height)
        let desired = NSWindow.frameRect(forContentRect: content,
                                        styleMask: [.titled, .closable, .miniaturizable, .resizable])
        if abs(size.height - desired.height) > 0.5 {
            size.height = desired.height
            let status = AXUIElementSetAttributeValue(window, kAXSizeAttribute as CFString,
                                                      AXValueCreate(.cgSize, &size)!)
            try require(status == .success, "Could not size the split fixture")
            pause(0.4)
            let actual = try frame(window).size
            try require(actual == size, "Unexpected split fixture size")
        }
    }
    let events = Notifications()
    var observer: AXObserver?
    let result = AXObserverCreate(pid, { _, target, event, context in
        let state = Unmanaged<Notifications>.fromOpaque(context!).takeUnretainedValue()
        state.records.append((event as String, target))
    }, &observer)
    try require(result == .success, "Could not create AX observer")
    let source = AXObserverGetRunLoopSource(observer!)
    CFRunLoopAddSource(CFRunLoopGetCurrent(), source, .defaultMode)
    defer {
        CFRunLoopRemoveSource(CFRunLoopGetCurrent(), source, .defaultMode)
        withExtendedLifetime((events, observer)) {}
    }
    for event in [kAXFocusedUIElementChangedNotification, kAXValueChangedNotification] {
        let status = AXObserverAddNotification(observer!, app, event as CFString,
                                                Unmanaged.passUnretained(events).toOpaque())
        try require(status == .success, "Cannot subscribe to " + event)
    }
    let keys: [String: CGKeyCode] = ["left": 123, "right": 124, "up": 126, "down": 125, "r": 15, "e": 14, "escape": 53,
                                    "1": 18, "2": 19, "3": 20, "0": 29]
    var retained = [String: AXUIElement]()
    var history = [[String: Any]]()
    pause(0.4)
    for step in steps {
        try require(NSRunningApplication(processIdentifier: pid)?.isActive == true, "Lost focus at " + step.step)
        events.records.removeAll()
        var status = AXError.success
        if let code = keys[step.action] {
            for down in [true, false] {
                let key = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down)!
                key.flags = []
                key.postToPid(pid)
                pause(0.05)
            }
        } else if step.action == "resize" {
            var size = try frame(window).size
            size.width = step.value!
            status = AXUIElementSetAttributeValue(window, kAXSizeAttribute as CFString,
                                                   AXValueCreate(.cgSize, &size)!)
        } else if step.action == "open" {
            let buttons = elements(window, kAXButtonRole).filter { label($0) == step.target }
            try require(buttons.count == 1, "Missing button " + step.target)
            status = AXUIElementPerformAction(buttons[0], kAXPressAction as CFString)
        } else if step.action != "initial" {
            guard let node = retained[step.target] else {
                throw NSError(domain: "Missing splitter " + step.target, code: 4)
            }
            switch step.action {
            case "focus":
                status = AXUIElementSetAttributeValue(node, kAXFocusedAttribute as CFString, kCFBooleanTrue)
            case "set":
                status = AXUIElementSetAttributeValue(node, kAXValueAttribute as CFString, NSNumber(value: step.value!))
            case "inc", "dec":
                let action = step.action == "inc" ? kAXIncrementAction : kAXDecrementAction
                status = AXUIElementPerformAction(node, action as CFString)
            default: throw NSError(domain: "Unknown input " + step.action, code: 5)
            }
        }
        try require(status == .success, "\(step.step) AX operation returned \(status)")
        pause(0.45)
        let bounds = try frame(window)
        var controls = [String: Any]()
        for node in elements(window, kAXSplitterRole) {
            let name = label(node)
            try require(!name.isEmpty && controls[name] == nil, "Missing or duplicate divider label")
            if let old = retained[name] {
                try require(CFEqual(old, node), "Lost splitter identity at " + step.step)
            }
            retained[name] = node
            controls[name] = try describe(node, in: bounds)
        }
        retained = retained.filter { controls[$0.key] != nil }
        let focus = read(app, kAXFocusedUIElementAttribute).map { label($0 as! AXUIElement) } ?? ""
        let changes = events.records.compactMap { type, node -> [String: String]? in
            guard read(node, kAXRoleAttribute) as? String == kAXSplitterRole else { return nil }
            return ["event": type, "target": label(node)]
        }
        let row: [String: Any] = ["step": step.step, "controls": controls, "focused": focus,
                                  "events": changes, "windowWidth": bounds.width, "windowHeight": bounds.height]
        history.append(row)
        print(step.step, "splitters", controls.keys.sorted(), "focus", focus, "events", changes)
        try JSONSerialization.data(withJSONObject: history, options: [.prettyPrinted, .sortedKeys]).write(to: output)
    }
}

do { try replay() } catch {
    FileHandle.standardError.write(Data("\(error)\n".utf8))
    exit(1)
}
