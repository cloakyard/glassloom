import AppKit
import ApplicationServices

// Inspect only this fixture window. Activate the link through a separate process.
let args = CommandLine.arguments
guard args.count == 4, let pid = pid_t(args[1]) else { exit(2) }
let app = AXUIElementCreateApplication(pid)
func attribute(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &value)
    return value
}
var found = [[String: Any]]()
var link: AXUIElement?
func visit(_ node: AXUIElement) {
    let role = attribute(node, kAXRoleAttribute) as? String ?? ""
    if let title = [kAXTitleAttribute, kAXDescriptionAttribute, kAXValueAttribute]
        .compactMap({ attribute(node, $0) as? String })
        .first(where: { ["Field notes", "Bookmarks", "Downloads", "Favorites"].contains($0) }) {
        var item: [String: Any] = ["name": title, "role": role]
        if role == "AXLink" {
            var actions: CFArray?
            AXUIElementCopyActionNames(node, &actions)
            item["actions"] = actions as? [String] ?? []
            item["enabled"] = attribute(node, kAXEnabledAttribute) as? Bool
            item["url"] = (attribute(node, kAXURLAttribute) as? URL)?.absoluteString
            link = node
        }
        found.append(item)
    }
    for child in attribute(node, kAXChildrenAttribute) as? [AXUIElement] ?? [] { visit(child) }
}
for window in attribute(app, kAXWindowsAttribute) as? [AXUIElement] ?? [] { visit(window) }
try JSONSerialization.data(withJSONObject: found, options: [.prettyPrinted, .sortedKeys])
    .write(to: URL(fileURLWithPath: args[3]))
guard let link else {
    FileHandle.standardError.write(Data("Missing AXLink in fixture\n".utf8))
    exit(1)
}
let result = AXUIElementPerformAction(link, kAXPressAction as CFString)
if args[2] != "disabled" && result != .success { exit(1) }
