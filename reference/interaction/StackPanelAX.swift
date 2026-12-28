import AppKit
import ApplicationServices

guard CommandLine.arguments.count == 3, let pid = pid_t(CommandLine.arguments[1]),
      let running = NSRunningApplication(processIdentifier: pid), AXIsProcessTrusted() else { exit(2) }
let app = AXUIElementCreateApplication(pid)
let fields = CommandLine.arguments[2] == "fields"
func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success ? value : nil
}
func controlsIn(_ node: AXUIElement, depth: Int = 0) -> [AXUIElement] {
    guard depth < 12 else { return [] }
    let role = read(node, kAXRoleAttribute) as? String ?? ""
    if ["AXCheckBox", "AXSwitch", "AXTextField"].contains(role) { return [node] }
    return (read(node, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap { controlsIn($0, depth: depth + 1) }
}
func key(_ code: CGKeyCode, shift: Bool = false) {
    precondition(running.isActive)
    for down in [true,false] {
        let event = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down)!
        event.flags = shift ? .maskShift : []
        event.postToPid(pid)
        Thread.sleep(forTimeInterval: 0.06)
    }
}
func frame(_ item: AXUIElement) -> CGRect {
    var result = CGRect.zero
    guard let p = read(item, kAXPositionAttribute), let s = read(item, kAXSizeAttribute),
          AXValueGetValue(p as! AXValue, .cgPoint, &result.origin),
          AXValueGetValue(s as! AXValue, .cgSize, &result.size) else { exit(4) }
    return result
}
var states = [[String: Any]]()
func snap(_ step: String) {
    Thread.sleep(forTimeInterval: 0.42)
    guard running.isActive, let window = (read(app,kAXWindowsAttribute) as? [AXUIElement])?.first else { exit(5) }
    let origin = frame(window).origin
    let controls = controlsIn(window).map { el -> [String: Any] in
        let box = frame(el)
        let title = [kAXTitleAttribute,kAXDescriptionAttribute,kAXPlaceholderValueAttribute].compactMap { read(el,$0) as? String }
            .first { !$0.isEmpty } ?? ""
        return ["role": read(el,kAXRoleAttribute) as? String ?? "", "name": title,
            "value": (read(el,kAXValueAttribute) as? String) ?? (read(el,kAXValueAttribute) as? NSNumber)?.stringValue ?? "?",
            "enabled": read(el,kAXEnabledAttribute) as? Bool == true,
            "focused": read(el,kAXFocusedAttribute) as? Bool == true,
            "bounds": [box.minX-origin.x,box.minY-origin.y,box.width,box.height]]
    }
    let focused = read(app, kAXFocusedUIElementAttribute)
    let focus = controlsIn(window).firstIndex { node in focused.map { CFEqual(node, $0) } ?? false }
    states.append(["step": step, "controls":controls, "appFocus":focus ?? -1])
}
for _ in 0..<100 {
    if running.isActive && controlsIn(app).count == 2 { break }
    Thread.sleep(forTimeInterval: 0.05)
}
snap("initial")
guard controlsIn(app).count == 2 else { exit(6) }
if fields {
    guard AXUIElementSetAttributeValue(controlsIn(app)[0], kAXFocusedAttribute as CFString, kCFBooleanTrue) == .success else { exit(7) }
    snap("focus-first")
    key(0)
    snap("type-first")
    key(48)
    snap("tab")
    key(11)
    snap("type-second")
    key(48,shift:true)
    snap("backtab")
} else {
    for i in 0...1 {
        guard AXUIElementPerformAction(controlsIn(app)[i], kAXPressAction as CFString) == .success else { exit(6) }
        snap("press-\(i)")
    }
    key(48)
    snap("tab")
    key(49)
    snap("space")
    key(48,shift:true)
    snap("backtab")
}
let workspace = NSWorkspace.shared
let report: [String: Any] = ["states":states, "fields":fields,
    "os":ProcessInfo.processInfo.operatingSystemVersionString,
    "appearance":NSApplication.shared.effectiveAppearance.name.rawValue,
    "scale": NSScreen.main?.backingScaleFactor ?? 0,
    "reduceMotion":workspace.accessibilityDisplayShouldReduceMotion,
    "increaseContrast":workspace.accessibilityDisplayShouldIncreaseContrast,
    "reduceTransparency":workspace.accessibilityDisplayShouldReduceTransparency,
    "keyboardUIMode":UserDefaults.standard.integer(forKey:"AppleKeyboardUIMode")]
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: report, options:[.prettyPrinted,.sortedKeys]))
