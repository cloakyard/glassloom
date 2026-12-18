import ApplicationServices
import Foundation

// Ask macOS from a separate process. Enumerating the SwiftUI NSWindow
// directly only returns the standard window buttons on some AppKit builds.
let args = CommandLine.arguments
guard args.count == 6, let pid = pid_t(args[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
let file = URL(fileURLWithPath: args[2])
let request = args[4]

func attribute(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &value)
    return value
}

func describe(_ node: AXUIElement) -> [String: Any] {
    let names = [kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute, kAXHelpAttribute]
        .compactMap { attribute(node, $0) as? String }.filter { !$0.isEmpty }
    var row: [String: Any] = ["role": attribute(node, kAXRoleAttribute) as? String ?? "",
                              "label": names.first ?? ""]
    row["enabled"] = attribute(node, kAXEnabledAttribute) as? Bool
    row["focused"] = attribute(node, kAXFocusedAttribute) as? Bool
    return row
}

guard let windows = attribute(app, kAXWindowsAttribute) as? [AXUIElement],
      let window = windows.first else { print("No AX window", AXIsProcessTrusted()); exit(3) }
var controls = [AXUIElement]()
func visit(_ node: AXUIElement, depth: Int = 0) {
    guard depth < 12, !controls.contains(where: { CFEqual($0, node) }) else { return }
    controls.append(node)
    for child in attribute(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
        visit(child, depth: depth + 1)
    }
}
visit(window)
var row: [String: Any] = ["step": args[3], "request": request, "keyboardNavigation": args[5] == "1"]
if !request.isEmpty {
    let matches = controls.filter { describe($0)["label"] as? String == request }
    row["matches"] = matches.count
    if matches.count == 1 {
        let result = AXUIElementSetAttributeValue(matches[0], kAXFocusedAttribute as CFString, kCFBooleanTrue)
        row["result"] = result.rawValue
        Thread.sleep(forTimeInterval: 0.25)
    }
}
row["controls"] = controls.map(describe)
if let node = attribute(app, kAXFocusedUIElementAttribute) { row["focused"] = describe(node as! AXUIElement) }
var records = [[String: Any]]()
if FileManager.default.fileExists(atPath: file.path) {
    records = try JSONSerialization.jsonObject(with: Data(contentsOf: file)) as! [[String: Any]]
}
records.append(row)
try JSONSerialization.data(withJSONObject: records, options: [.prettyPrinted, .sortedKeys]).write(to: file)
