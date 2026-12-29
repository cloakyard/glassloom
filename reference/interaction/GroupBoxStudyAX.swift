import AppKit
import ApplicationServices

guard let pid = pid_t(CommandLine.arguments[1]),
      let running = NSRunningApplication(processIdentifier: pid),
      running.isActive, AXIsProcessTrusted() else { exit(2) }
let app = AXUIElementCreateApplication(pid)
func read(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    return AXUIElementCopyAttributeValue(node, key as CFString, &value) == .success ? value : nil
}
func frame(_ node: AXUIElement) -> CGRect {
    var rect = CGRect.zero
    guard let p = read(node,kAXPositionAttribute), let s = read(node,kAXSizeAttribute),
          AXValueGetValue(p as! AXValue, .cgPoint, &rect.origin),
          AXValueGetValue(s as! AXValue, .cgSize, &rect.size) else { exit(3) }
    return rect
}
guard let window = (read(app,kAXWindowsAttribute) as? [AXUIElement])?.first else { exit(4) }
let origin = frame(window).origin
var rows = [[String:Any]]()
var controls = [AXUIElement]()
func visit(_ node: AXUIElement, parent: Int, depth: Int = 0) {
    guard depth < 12 else { exit(5) }
    let role = read(node,kAXRoleAttribute) as? String ?? ""
    let label = [kAXTitleAttribute,kAXDescriptionAttribute,kAXPlaceholderValueAttribute,kAXValueAttribute]
        .compactMap { read(node,$0) as? String }.first { !$0.isEmpty } ?? ""
    let rect = frame(node)
    let row = rows.count
    rows.append(["role":role, "parent":parent, "name":label, "enabled":read(node,kAXEnabledAttribute) as? Bool ?? false,
                 "bounds":[rect.minX-origin.x,rect.minY-origin.y,rect.width,rect.height]])
    controls.append(node)
    for child in read(node,kAXChildrenAttribute) as? [AXUIElement] ?? [] { visit(child,parent:row,depth:depth+1) }
}
visit(window, parent:-1)
for i in rows.indices {
    guard running.isActive else { exit(6) }
    guard let name = rows[i]["name"] as? String, ["Save","Send"].contains(name) else { continue }
    rows[i]["press"] = AXUIElementPerformAction(controls[i], kAXPressAction as CFString).rawValue
    Thread.sleep(forTimeInterval:0.35)
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:rows, options:[.prettyPrinted,.sortedKeys]))
