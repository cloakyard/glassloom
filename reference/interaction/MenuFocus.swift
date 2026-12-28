// Read the live AX tree from a separate process while MenuReplay drives
// the Layers fixture. Consecutive identical observations share one line.
// The individual AX reads can straddle a change of selection.
import AppKit
import ApplicationServices

func attribute(_ node: AXUIElement, _ name: String) -> CFTypeRef? {
  var result: CFTypeRef?
  return AXUIElementCopyAttributeValue(node, name as CFString, &result) == .success ? result : nil
}
func role(_ node: AXUIElement) -> String { attribute(node, kAXRoleAttribute) as? String ?? "" }
func label(_ n: AXUIElement) -> String {
  attribute(n, kAXDescriptionAttribute) as? String ?? attribute(n, kAXTitleAttribute) as? String
    ?? ""
}
func tree(_ node: AXUIElement) -> [AXUIElement] {
  [node] + (attribute(node, kAXChildrenAttribute) as? [AXUIElement] ?? []).flatMap(tree)
}
guard CommandLine.arguments.count == 2, let pid = pid_t(CommandLine.arguments[1]),
  pid > 0, AXIsProcessTrusted()
else {
  FileHandle.standardError.write(
    Data("Expected a running menu comparison PID and Accessibility access.\n".utf8))
  exit(1)
}
let app = AXUIElementCreateApplication(pid)
var last = ""
for _ in 0..<600 {
  Thread.sleep(forTimeInterval: 0.03)
  if kill(pid, 0) != 0 { break }
  guard let w = (attribute(app, kAXWindowsAttribute) as? [AXUIElement])?.first else { continue }
  let controls = tree(w)
  let owner = attribute(app, kAXFocusedUIElementAttribute).map { $0 as! AXUIElement }
  let menus = controls.filter { role($0) == "AXMenu" }.map(label)
  let commands = controls.filter { role($0) == "AXMenuItem" }
  let selected = commands.filter { (attribute($0, kAXSelectedAttribute) as? Bool) == true }.map(
    label)
  let disabled = commands.filter { (attribute($0, kAXEnabledAttribute) as? Bool) == false }.map(
    label)
  let line =
    "\(menus) • \(owner.map(role) ?? "") \(owner.map(label) ?? "") • \(selected) • \(disabled)"
  if line != last {
    print(line)
    last = line
  }
}
