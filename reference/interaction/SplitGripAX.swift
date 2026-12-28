import AppKit
import ApplicationServices

guard CommandLine.arguments.count == 2, let pid = pid_t(CommandLine.arguments[1]),
      let running = NSRunningApplication(processIdentifier: pid), AXIsProcessTrusted() else { exit(2) }
let app = AXUIElementCreateApplication(pid)
func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success ? value : nil
}
func splitters(_ node: AXUIElement, depth: Int = 0) -> [AXUIElement] {
    guard depth < 12 else { return [] }
    if read(node, kAXRoleAttribute) as? String == "AXSplitter" { return [node] }
    return (read(node, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap { splitters($0, depth: depth + 1) }
}
func frame(_ item: AXUIElement) -> CGRect {
    var result = CGRect.zero
    guard let p = read(item, kAXPositionAttribute), let s = read(item, kAXSizeAttribute),
          AXValueGetValue(p as! AXValue, .cgPoint, &result.origin),
          AXValueGetValue(s as! AXValue, .cgSize, &result.size) else { exit(4) }
    return result
}
for _ in 0..<100 {
    if running.isActive && splitters(app).count == 2 { break }
    Thread.sleep(forTimeInterval: 0.04)
}
guard running.isActive, let window = (read(app,kAXWindowsAttribute) as? [AXUIElement])?.first else { exit(5) }
let origin = frame(window).origin
func key(_ code: CGKeyCode, shift: Bool = false) {
    precondition(running.isActive)
    for down in [true,false] {
        let event = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down)!
        event.flags = shift ? .maskShift : []
        event.postToPid(pid)
        Thread.sleep(forTimeInterval: 0.05)
    }
}
let pipe = FileHandle(fileDescriptor:3)
func mouse(_ phase: String, _ x: CGFloat, _ y: CGFloat) {
    precondition(running.isActive)
    pipe.write(Data("\(phase) \(x) \(y)\n".utf8))
}
var states = [[String: Any]]()
func snap(_ step: String) {
    Thread.sleep(forTimeInterval: 0.04)
    precondition(running.isActive)
    let controls = splitters(window).map { el -> [String: Any] in
        let box = frame(el)
        var actions: CFArray?
        AXUIElementCopyActionNames(el, &actions)
        var writable: DarwinBoolean = false
        AXUIElementIsAttributeSettable(el,kAXValueAttribute as CFString,&writable)
        var row: [String:Any] = ["bounds":[box.minX-origin.x,box.minY-origin.y,box.width,box.height],
                                "actions":actions as? [String] ?? [], "writable":writable.boolValue]
        for field in [kAXRoleAttribute,kAXOrientationAttribute,kAXEnabledAttribute,kAXFocusedAttribute,
                      kAXValueAttribute,kAXMinValueAttribute,kAXMaxValueAttribute] { row[field] = read(el,field) }
        return row
    }
    states.append(["step":step,"controls":controls])
}
snap("initial")
for (step,x,y) in [("column",226,60),("row",224,234)] {
    let a = CGFloat(x), b = CGFloat(y)
    let dx: CGFloat = step == "column" ? 30 : 0, dy: CGFloat = step == "row" ? 18 : 0
    mouse("down",a,b)
    for (name, n) in [("half",0.5),("full",1.0)] {
        // Give the modal tracking loop a second drag sample at each stop.
        mouse("move",a+n*dx,b+n*dy)
        mouse("move",a+n*dx,b+n*dy)
        snap("\(step)-\(name)")
    }
    mouse("up",a+dx,b+dy)
    snap("\(step)-release")
    let x2 = a + dx - (dx > 0 ? 4 : 0), y2 = b + dy - (dy > 0 ? 4 : 0)
    mouse("down",x2,y2)
    mouse("move",x2-dx/2,y2-dy/2)
    mouse("move",x2-dx,y2-dy)
    mouse("up",x2-dx,y2-dy)
    snap("\(step)-reverse")
}
key(48); snap("tab")
key(48,shift:true); snap("backtab")
for (i, item) in splitters(window).enumerated() {
    let result = AXUIElementSetAttributeValue(item,kAXFocusedAttribute as CFString,kCFBooleanTrue)
    snap("focus-\(i)-\(result.rawValue)")
    key(i==0 ? 124 : 125); snap("arrow-\(i)")
}
let workspace = NSWorkspace.shared
let report: [String: Any] = ["states":states, "os":ProcessInfo.processInfo.operatingSystemVersionString,
    "scale":NSScreen.main?.backingScaleFactor ?? 0,
    "reduceMotion":workspace.accessibilityDisplayShouldReduceMotion,
    "increaseContrast":workspace.accessibilityDisplayShouldIncreaseContrast,
    "reduceTransparency":workspace.accessibilityDisplayShouldReduceTransparency,
    "keyboardUIMode":UserDefaults.standard.integer(forKey:"AppleKeyboardUIMode")]
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:report, options:[.prettyPrinted,.sortedKeys]))
