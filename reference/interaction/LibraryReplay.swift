import AppKit
import ApplicationServices
import ScreenCaptureKit

struct Failure: Error, CustomStringConvertible { let description: String; init(_ s: String) { description = s } }
func attribute(_ node: AXUIElement, _ name: String) -> CFTypeRef? {
    var result: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, name as CFString, &result) == .success ? result : nil
}
func role(_ node: AXUIElement) -> String { attribute(node, kAXRoleAttribute) as? String ?? "" }
func names(_ node: AXUIElement) -> [String] {
    [kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute].compactMap { attribute(node, $0) as? String }
}
func children(_ n: AXUIElement) -> [AXUIElement] { attribute(n, kAXChildrenAttribute) as? [AXUIElement] ?? [] }
func tree(_ root: AXUIElement) -> [AXUIElement] { [root] + children(root).flatMap(tree) }
func frame(_ n: AXUIElement) throws -> CGRect {
    var origin = CGPoint.zero, size = CGSize.zero
    guard let p = attribute(n,kAXPositionAttribute), let s = attribute(n,kAXSizeAttribute),
          AXValueGetValue(p as! AXValue,.cgPoint,&origin), AXValueGetValue(s as! AXValue,.cgSize,&size)
          else { throw Failure("Missing frame for " + role(n)) }
    return CGRect(origin: origin,size: size)
}
func resize(_ w: AXUIElement, _ width: CGFloat) throws {
    var size = try frame(w).size
    size.width = width
    guard AXUIElementSetAttributeValue(w, kAXSizeAttribute as CFString, AXValueCreate(.cgSize, &size)!) == .success
        else { throw Failure("Resize refused") }
}
func press(_ n: AXUIElement) throws {
    guard AXUIElementPerformAction(n,kAXPressAction as CFString) == .success else { throw Failure("AXPress failed: \(names(n))") }
}
func key(_ pid: pid_t, _ code: CGKeyCode, _ flags: CGEventFlags = []) {
    for down in [true,false] {
        let event = CGEvent(keyboardEventSource: nil,virtualKey: code,keyDown: down)!
        event.flags = flags
        event.postToPid(pid)
    }
}
func pause(_ ms: Int = 280) async throws { try await Task.sleep(for: .milliseconds(ms)) }

@main struct Replay {
    @MainActor static func main() async {
        do { try await run() }
        catch { FileHandle.standardError.write(Data("\(error)\n".utf8)); exit(1) }
    }
    @MainActor static func run() async throws {
        let pid = pid_t(CommandLine.arguments[1])!
        let out = URL(fileURLWithPath: CommandLine.arguments[2],isDirectory: true)
        guard AXIsProcessTrusted() else { throw Failure("Accessibility access required for the replay") }
        for _ in 0..<50 { if NSRunningApplication(processIdentifier: pid)?.isFinishedLaunching == true { break }; try await pause(100) }
        guard let running = NSRunningApplication(processIdentifier: pid) else { throw Failure("Library process unavailable") }
        running.activate(options: [.activateIgnoringOtherApps])
        let app = AXUIElementCreateApplication(pid)
        func windows() -> [AXUIElement] { (attribute(app,kAXWindowsAttribute) as? [AXUIElement] ?? []).filter { names($0).contains("Place Library") } }
        for _ in 0..<60 { if windows().count == 1 { break }; try await pause(100) }
        guard let original = windows().first, windows().count == 1 else { throw Failure("Expected one library window") }
        if ["--toolbar-drag", "--toolbar-motion", "--toolbar-hit"].contains(CommandLine.arguments.dropFirst(3).first ?? "") {
            try await replayToolbarDrag(window: original, running: running, directory: out)
            return
        }
        let mode = CommandLine.arguments.dropFirst(3).first
        if let mode, ["--settings", "--settings-access", "--settings-return", "--settings-fast-close", "--settings-link"].contains(mode) {
            try await replaySettings(app: app, library: original, running: running, out: out, mode: mode)
            return
        }
        if CommandLine.arguments.dropFirst(3).first == "--actions" {
            try await replayLibraryActions(app: app, window: original, running: running, directory: out)
            return
        }
        func button(_ w: AXUIElement, _ title: String) throws -> AXUIElement {
            guard let b = tree(w).first(where: { role($0) == "AXButton" && names($0).contains(title) }) else {
                throw Failure("Missing \(title) in \(tree(w).map { [role($0)] + names($0) })")
            }
            return b
        }
        func snap(_ state: String, _ w: AXUIElement) async throws -> [String:Any] {
            try await pause()
            guard running.isActive else { throw Failure("Library is inactive at " + state) }
            let bounds = try frame(w), nodes = tree(w)
            let options = try await SCShareableContent.excludingDesktopWindows(true,onScreenWindowsOnly: true)
            guard let window = options.windows.first(where: {
                $0.owningApplication?.processID == pid && $0.title == "Place Library" &&
                abs($0.frame.minX-bounds.minX)<2 && abs($0.frame.minY-bounds.minY)<2 && abs($0.frame.width-bounds.width)<2
            }) else { throw Failure("No matching capture window at \(bounds)") }
            let filter = SCContentFilter(desktopIndependentWindow: window)
            let scale = CGFloat(filter.pointPixelScale)
            let config = SCStreamConfiguration()
            config.width = Int(bounds.width*scale); config.height = Int(bounds.height*scale)
            config.ignoreShadowsSingleWindow = true; config.showsCursor = false
            let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
            try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!.write(to: out.appendingPathComponent(state+".png"))
            var buttons = [String:Any]()
            for name in ["Previous","Next","New Window"] {
                let b = try button(w,name), rect = try frame(b).offsetBy(dx: -bounds.minX,dy: -bounds.minY)
                buttons[name] = ["rect":[rect.minX,rect.minY,rect.width,rect.height],"enabled":attribute(b,kAXEnabledAttribute) as? Bool ?? false]
            }
            let text = nodes.filter { role($0) == "AXStaticText" }
            var rows = [[String:Any]]()
            for n in text {
                let r = try frame(n).offsetBy(dx: -bounds.minX,dy: -bounds.minY)
                rows.append(["names":names(n),"rect":[r.minX,r.minY,r.width,r.height]])
            }
            let focus = attribute(app,kAXFocusedUIElementAttribute)
            print(state, rows.flatMap { $0["names"] as? [String] ?? [] })
            return ["state":state, "windows":windows().count,"window":window.windowID,
                    "size":[bounds.width,bounds.height], "scale":scale, "buttons":buttons,"text":rows,"active":running.isActive,
                    "focusedRole":focus.map { role($0 as! AXUIElement) } ?? "",
                    "focusedName":focus.map { names($0 as! AXUIElement) } ?? []]
        }
        var states = [[String:Any]]()
        try resize(original,680)
        states.append(try await snap("wide",original))
        try press(button(original,"Next"))
        states.append(try await snap("next",original))
        // Route a real pointer click only while the target process owns this point.
        let bounds = try frame(original)
        let row = CGPoint(x: bounds.minX+60, y: bounds.minY+202)
        var hit: AXUIElement?, owner: pid_t = 0
        guard running.isActive,
              AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(row.x), Float(row.y), &hit) == .success,
              let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid else {
            throw Failure("Library row is covered by another window")
        }
        let cursor = CGEvent(source: nil)?.location
        for type in [CGEventType.leftMouseDown, .leftMouseUp] {
            guard let click = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: row, mouseButton: .left)
                else { throw Failure("Could not create row click") }
            click.setIntegerValueField(.mouseEventClickState, value: 1)
            click.post(tap: .cghidEventTap)
            try await pause(60)
        }
        if let cursor { CGWarpMouseCursorPosition(cursor) }
        states.append(try await snap("row",original))
        key(pid,125)
        states.append(try await snap("down",original))
        try press(button(original,"Previous"))
        states.append(try await snap("previous",original))
        try resize(original,500)
        states.append(try await snap("narrow",original))
        key(pid,3,.maskCommand); try await pause(); key(pid,35)
        states.append(try await snap("filtered",original))
        key(pid,48)
        states.append(try await snap("tab",original))
        try press(button(original,"Next"))
        states.append(try await snap("pine",original))
        try press(button(original,"New Window"))
        for _ in 0..<40 { if windows().count == 2 { break }; try await pause(100) }
        guard windows().count == 2, let second = windows().first(where: { !CFEqual($0,original) }) else { throw Failure("No independent second window") }
        states.append(try await snap("second",second))
        try press(button(second,"Next")); try await pause(); try press(button(second,"Next"))
        states.append(try await snap("second-changed",second))
        guard let close = attribute(second,kAXCloseButtonAttribute) else { throw Failure("Missing close button") }
        try press(close as! AXUIElement)
        states.append(try await snap("restored",original))
        try resize(original,680)
        states.append(try await snap("wide-again",original))
        let ws = NSWorkspace.shared
        let data: [String:Any] = ["states":states, "os":ProcessInfo.processInfo.operatingSystemVersionString,
                                  "increaseContrast":ws.accessibilityDisplayShouldIncreaseContrast,
                                  "reduceTransparency":ws.accessibilityDisplayShouldReduceTransparency,
                                  "reduceMotion":ws.accessibilityDisplayShouldReduceMotion,
                                  "keyboardUIMode":UserDefaults.standard.integer(forKey:"AppleKeyboardUIMode")]
        try JSONSerialization.data(withJSONObject: data,options:[.prettyPrinted,.sortedKeys]).write(to:out.appendingPathComponent("observations.json"))
    }
}
