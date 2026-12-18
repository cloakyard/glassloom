import AppKit
import ApplicationServices

// Run in a separate client. Keep the notification target as well as the
// application-wide focus and the flags exposed by individual controls.
func attribute(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &value)
    return value
}

func describe(_ node: AXUIElement) -> [String: Any] {
    let name = [kAXTitleAttribute, kAXDescriptionAttribute]
        .compactMap { attribute(node, $0) as? String }.first(where: { !$0.isEmpty }) ?? ""
    var item: [String: Any] = ["role": attribute(node, kAXRoleAttribute) as? String ?? "", "name": name]
    item["focused"] = attribute(node, kAXFocusedAttribute) as? Bool
    item["enabled"] = attribute(node, kAXEnabledAttribute) as? Bool
    item["value"] = attribute(node, kAXValueAttribute) as? NSNumber
    return item
}

func controls(_ node: AXUIElement) -> [AXUIElement] {
    let role = attribute(node, kAXRoleAttribute) as? String ?? ""
    let children = attribute(node, kAXChildrenAttribute) as? [AXUIElement] ?? []
    let roles = ["AXCheckBox", "AXSlider", "AXIncrementor", "AXRadioGroup", "AXRadioButton"]
    return (roles.contains(role) ? [node] : []) + children.flatMap(controls)
}

final class Events {
    var received = [(String, AXUIElement)]()
}

func pause(_ seconds: Double) {
    RunLoop.current.run(until: Date(timeIntervalSinceNow: seconds))
}

func replay() throws {
    let args = CommandLine.arguments
    precondition(args.count == 4 && AXIsProcessTrusted())
    let out = URL(fileURLWithPath: args[3])
    let process = Process()
    process.executableURL = URL(fileURLWithPath: args[1])
    try process.run()
    defer { if process.isRunning { process.terminate() } }
    let pid = process.processIdentifier
    let app = AXUIElementCreateApplication(pid)
    var window: AXUIElement?
    for _ in 0..<80 {
        pause(0.15)
        if let w = (attribute(app, kAXWindowsAttribute) as? [AXUIElement])?.first,
           controls(w).count >= 7 {
            window = w
            break
        }
    }
    guard let window else { throw NSError(domain: "Missing Preferences controls", code: 1) }
    let events = Events()
    var observer: AXObserver?
    let status = AXObserverCreate(pid, { _, target, notification, data in
        let events = Unmanaged<Events>.fromOpaque(data!).takeUnretainedValue()
        events.received.append((notification as String, target))
    }, &observer)
    precondition(status == .success)
    let source = AXObserverGetRunLoopSource(observer!)
    CFRunLoopAddSource(CFRunLoopGetCurrent(), source, .defaultMode)
    defer {
        CFRunLoopRemoveSource(CFRunLoopGetCurrent(), source, .defaultMode)
        withExtendedLifetime((events, observer)) {}
    }
    for event in [kAXFocusedUIElementChangedNotification, kAXValueChangedNotification,
                  kAXSelectedChildrenChangedNotification] {
        let code = AXObserverAddNotification(observer!, app, event as CFString,
                                             Unmanaged.passUnretained(events).toOpaque())
        precondition(code == .success, "Cannot observe \(event) \(code)")
    }
    let original = CGEvent(source: nil)?.location
    var pressed: CGPoint?
    var moved = false
    defer {
        if let pressed {
            CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: pressed,
                    mouseButton: .left)?.postToPid(pid)
        }
        if moved, let original { CGWarpMouseCursorPosition(original) }
    }
    func pointer(_ input: String) throws {
        let fields = input.components(separatedBy: "-")
        var position = CGPoint.zero, size = CGSize.zero
        guard let choice = controls(window).first(where: { describe($0)["name"] as? String == fields[1] }),
              let p = attribute(choice, kAXPositionAttribute), let s = attribute(choice, kAXSizeAttribute),
              AXValueGetValue(p as! AXValue, .cgPoint, &position), AXValueGetValue(s as! AXValue, .cgSize, &size),
              size.width > 0, size.height > 0 else {
            throw NSError(domain: "No visible option for " + input, code: 3)
        }
        let center = CGPoint(x: position.x + size.width / 2, y: position.y + size.height / 2)
        var kinds: [CGEventType] = [pressed == nil ? .mouseMoved : .leftMouseDragged]
        if fields[0] != "release" { kinds.append(.leftMouseDown) }
        if fields[0] != "press" { kinds.append(.leftMouseUp) }
        for kind in kinds {
            var hit: AXUIElement?, owner: pid_t = 0
            guard AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(center.x),
                                                   Float(center.y), &hit) == .success,
                  let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid,
                  let event = CGEvent(mouseEventSource: nil, mouseType: kind,
                                      mouseCursorPosition: center, mouseButton: .left) else {
                throw NSError(domain: "Covered option for " + input, code: 4)
            }
            event.setIntegerValueField(.mouseEventClickState, value: 1)
            event.post(tap: .cghidEventTap)
            moved = true
            if kind == .leftMouseDown { pressed = center }
            if kind == .leftMouseUp { pressed = nil }
            pause(0.08)
        }
    }
    let keys: [String: CGKeyCode] = ["1": 18, "3": 20, "tab": 48, "shift-tab": 48, "space": 49,
                                    "a": 0, "b": 11, "d": 2, "v": 9, "left": 123, "escape": 53,
                                    "up": 126, "right": 124, "s": 1, "n": 45, "l": 37, "h": 4, "r": 15]
    var history = [[String: Any]]()
    let lines = try String(contentsOfFile: args[2], encoding: .utf8)
    for line in lines.split(separator: "\n") {
        let fields = line.components(separatedBy: ":")
        let step = fields[0], input = fields[3]
        guard let active = attribute(app, kAXFocusedWindowAttribute), CFEqual(active, window),
              NSRunningApplication(processIdentifier: pid)?.isActive == true else {
            throw NSError(domain: "Lost Preferences at " + step, code: 2)
        }
        events.received.removeAll()
        if input.hasPrefix("ax-") {
            let targets = controls(window).filter {
                describe($0)["role"] as? String == (input == "ax-switch" ? "AXCheckBox" : "AXSlider")
            }
            precondition(targets.count == 1)
            let set = input == "ax-set"
            let result = AXUIElementSetAttributeValue(targets[0],
                (set ? kAXValueAttribute : kAXFocusedAttribute) as CFString,
                set ? NSNumber(value: 0.8) : NSNumber(value: true))
            precondition(result == .success, "AX operation \(step) returned \(result)")
        } else if input.hasPrefix("click-") || input.hasPrefix("press-") || input.hasPrefix("release-") {
            try pointer(input)
        } else if !input.isEmpty {
            for down in [true, false] {
                let event = CGEvent(keyboardEventSource: nil, virtualKey: keys[input]!, keyDown: down)!
                event.flags = input == "shift-tab" ? .maskShift : []
                event.postToPid(pid)
                pause(0.05)
            }
        }
        pause(0.55)
        var row: [String: Any] = ["state": step, "controls": controls(window).map(describe)]
        if let focused = attribute(app, kAXFocusedUIElementAttribute) {
            row["focused"] = describe(focused as! AXUIElement)
        }
        row["events"] = events.received.map { type, target -> [String: Any] in
            var item = describe(target)
            item["event"] = type
            return item
        }
        print(step, row["focused"] ?? "none", events.received.map { $0.0 })
        history.append(row)
        try JSONSerialization.data(withJSONObject: history, options: [.prettyPrinted, .sortedKeys])
            .write(to: out.appendingPathComponent("observations.json"))
    }
}

try replay()
