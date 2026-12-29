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
    rows.append(["role":role, "parent":parent, "expanded":read(node,kAXExpandedAttribute) ?? NSNull(), "value":read(node,kAXValueAttribute) as? NSNumber ?? -1, "name":label, "enabled":read(node,kAXEnabledAttribute) as? Bool ?? false,
                 "bounds":[rect.minX-origin.x,rect.minY-origin.y,rect.width,rect.height]])
    controls.append(node)
    for child in read(node,kAXChildrenAttribute) as? [AXUIElement] ?? [] { visit(child,parent:row,depth:depth+1) }
}
var trace: [[[String:Any]]] = []
for expanded in [false, true, false] {
    rows = []
    controls = []
    visit(window, parent:-1)
    guard running.isActive,
          let index = rows.firstIndex(where: { $0["role"] as? String == "AXDisclosureTriangle" }),
          rows[index]["name"] as? String == "Folders",
          rows[index]["value"] as? Bool == expanded else { exit(6) }
    trace.append(rows)
    if trace.count < 3 {
        guard AXUIElementPerformAction(controls[index],kAXPressAction as CFString) == .success else { exit(7) }
        Thread.sleep(forTimeInterval:0.5)
    }
}
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:trace, options:[.prettyPrinted,.sortedKeys]))
