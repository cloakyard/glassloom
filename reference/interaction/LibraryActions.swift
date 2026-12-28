import AppKit
import ApplicationServices
import ScreenCaptureKit
import CryptoKit

@MainActor
func replayLibraryActions(
  app: AXUIElement, window: AXUIElement, running: NSRunningApplication,
  directory: URL
) async throws {
  let pid = running.processIdentifier
  let pressRemoval = ProcessInfo.processInfo.environment["GLASS_ACTION_PRESS"] == "1"
  var removalResult = "pending"
  let bounds = try frame(window)
  let row = CGPoint(x: bounds.minX + 60, y: bounds.minY + 202)
  let cursor = CGEvent(source: nil)?.location
  defer { if let cursor { CGWarpMouseCursorPosition(cursor) } }
  var states = [[String: Any]]()
  var menuTraversal = [[String: Any]]()
  func click(_ right: Bool, at position: CGPoint? = nil) async throws {
    let target = position ?? row
    var element: AXUIElement?
    var owner: pid_t = 0
    guard running.isActive,
      AXUIElementCopyElementAtPosition(
        AXUIElementCreateSystemWide(), Float(target.x), Float(target.y), &element) == .success,
      let element, AXUIElementGetPid(element, &owner) == .success, owner == pid
    else {
      throw Failure("Another application covers the target row")
    }
    let types: [CGEventType] =
      right ? [.rightMouseDown, .rightMouseUp] : [.leftMouseDown, .leftMouseUp]
    for type in types {
      guard
        let e = CGEvent(
          mouseEventSource: nil, mouseType: type, mouseCursorPosition: target,
          mouseButton: right ? .right : .left)
      else { throw Failure("Could not create row click") }
      e.setIntegerValueField(.mouseEventClickState, value: 1)
      e.post(tap: .cghidEventTap)
      try await pause(80)
    }
  }
  func nodes() -> [AXUIElement] {
    let windows = attribute(app, kAXWindowsAttribute) as? [AXUIElement] ?? []
    var result = windows.flatMap(tree)
    if let focus = attribute(app, kAXFocusedUIElementAttribute) {
      let node = focus as! AXUIElement
      result += tree(node)
    }
    // AppKit's tracking menu can occupy its own window outside the parent AX tree.
    let point = CGEvent(source: nil)?.location ?? row
    var hit: AXUIElement?
    if AXUIElementCopyElementAtPosition(
      AXUIElementCreateSystemWide(), Float(point.x + 18),
      Float(point.y + 15), &hit) == .success, var node = hit
    {
      var owner: pid_t = 0
      for _ in 0..<6 {
        guard AXUIElementGetPid(node, &owner) == .success, owner == pid else { break }
        if role(node) == "AXMenu" {
          result += tree(node)
          break
        }
        guard let parent = attribute(node, kAXParentAttribute) else { break }
        node = parent as! AXUIElement
      }
    }
    return result
  }
  func capture(_ name: String) async throws -> (scale: CGFloat, data: Data) {
    guard running.isActive else { throw Failure("Library lost focus at " + name) }
    let content = try await SCShareableContent.excludingDesktopWindows(
      true, onScreenWindowsOnly: true)
    guard let appInfo = content.applications.first(where: { $0.processID == pid }),
      let display = content.displays.first(where: { $0.frame.contains(bounds) })
    else {
      throw Failure("Missing library display")
    }
    let filter = SCContentFilter(display: display, including: [appInfo], exceptingWindows: [])
    let config = SCStreamConfiguration()
    config.sourceRect = bounds.offsetBy(dx: -display.frame.minX, dy: -display.frame.minY)
    let scale = CGFloat(filter.pointPixelScale)
    config.width = Int(bounds.width * scale)
    config.height = Int(bounds.height * scale)
    config.showsCursor = false
    let image = try await SCScreenshotManager.captureImage(
      contentFilter: filter, configuration: config)
    let data = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
    try data.write(to: directory.appendingPathComponent(name + ".png"))
    return (scale, data)
  }
  func menuFocus(_ phase: String, result: AXError? = nil) async throws {
    try await pause(160)
    guard running.isActive else { throw Failure("Library lost focus at " + phase) }
    let focus = attribute(app, kAXFocusedUIElementAttribute).map { $0 as! AXUIElement }
    let commands = ["Mark for review…", "Remove place…"]
    let all = nodes()
    let items: [[String: Any]] = commands.compactMap { label in
      guard let item = all.first(where: { role($0) == "AXMenuItem" && names($0).contains(label) })
      else { return nil }
      let parent = attribute(item, kAXParentAttribute).map { $0 as! AXUIElement }
      return [
        "name": label, "parent": parent.map(role) ?? "", "parentNames": parent.map(names) ?? [],
        "enabled": attribute(item, kAXEnabledAttribute) as? Bool ?? false,
        "focused": attribute(item, kAXFocusedAttribute) as? Bool ?? false,
        "selected": attribute(item, kAXSelectedAttribute) as? Bool ?? false,
      ]
    }
    var record: [String: Any] = [
      "phase": phase, "focusedRole": focus.map(role) ?? "", "focusedNames": focus.map(names) ?? [],
      "items": items,
    ]
    if let result { record["result"] = result.rawValue }
    if ["first", "second", "back", "request-second"].contains(phase) {
      let data = try await capture("focus-" + phase).data
      record["sha256"] = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }
    menuTraversal.append(record)
  }
  func snap(_ name: String) async throws {
    try await pause(420)
    let scale = try await capture(name).scale
    let all = nodes()
    let roles = ["AXButton", "AXMenuItem", "AXStaticText", "AXSheet", "AXDialog", "AXMenu"]
    let records: [[String: Any]] = all.filter { roles.contains(role($0)) }.compactMap { n in
      guard let rect = try? frame(n), !rect.isEmpty else { return nil }
      return [
        "role": role(n), "names": names(n),
        "rect": [rect.minX - bounds.minX, rect.minY - bounds.minY, rect.width, rect.height],
      ]
    }
    let focused = attribute(app, kAXFocusedUIElementAttribute).map { $0 as! AXUIElement }
    print(name, records.flatMap { $0["names"] as? [String] ?? [] })
    states.append([
      "state": name, "elements": records, "scale": scale, "size": [bounds.width, bounds.height],
      "focusedRole": focused.map(role) ?? "", "focusedNames": focused.map(names) ?? [],
    ])
    let report: [String: Any] = [
      "states": states, "menuTraversal": menuTraversal, "os": ProcessInfo.processInfo.operatingSystemVersionString,
      "removalInput": pressRemoval ? "AXPress" : "pointer", "removalResult": removalResult,
      "keyboardUIMode": UserDefaults.standard.integer(forKey: "AppleKeyboardUIMode"),
    ]
    try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
      .write(to: directory.appendingPathComponent("observations.json"))
  }
  func open(_ index: Int, at target: CGPoint? = nil) async throws {
    try await click(true, at: target)
    try await pause(280)
    let name = ["Mark for review…", "Remove place…"][index]
    guard let item = nodes().first(where: { role($0) == "AXMenuItem" && names($0).contains(name) })
    else {
      throw Failure("Missing menu item " + name + ": " + String(describing: nodes().map(names)))
    }
    let result = AXUIElementPerformAction(item, kAXPressAction as CFString)
    guard result == .success || result == .cannotComplete else {
      throw Failure("Menu action failed for " + name)
    }
    // A tracking menu can disappear during AXPress. The next snapshot checks the resulting dialog.
  }
  try await click(false)
  try await snap("selected")
  let other = CGPoint(x: row.x, y: row.y - 32)
  try await open(0, at: other)
  try await snap("other-alert")
  key(pid, 53)
  try await snap("other-cancel")
  try await click(true)
  try await snap("menu")
  try await menuFocus("open")
  // Some versions of macOS insert a system search field above the two
  // commands. Record that additional stop before comparing command highlights.
  key(pid, 125)
  try await pause(160)
  if let focus = attribute(app, kAXFocusedUIElementAttribute),
    role(focus as! AXUIElement) == "AXTextField"
  {
    try await menuFocus("system-field")
    key(pid, 125)
  }
  try await menuFocus("first")
  for (phase, code) in [("second", 125), ("back", 126)] {
    key(pid, CGKeyCode(code))
    try await menuFocus(phase)
  }
  // Probe direct focus separately from invocation. Retain this exact peer to
  // ensure an assistive client cannot activate a command after dismissal.
  var retained: AXUIElement?
  if pressRemoval {
    guard let item = nodes().first(where: {
      role($0) == "AXMenuItem" && names($0).contains("Remove place…")
    }) else { throw Failure("Missing second command") }
    retained = item
    let result = AXUIElementSetAttributeValue(item, kAXFocusedAttribute as CFString, kCFBooleanTrue)
    try await menuFocus("request-second", result: result)
  }
  key(pid, 53)
  try await menuFocus("cancel")
  if let retained {
    let result = AXUIElementPerformAction(retained, kAXPressAction as CFString)
    try await menuFocus("stale-press", result: result)
  }
  try await snap("menu-cancel")
  key(pid, 109, .maskShift)
  try await snap("keyboard-menu")
  if let retained {
    let result = AXUIElementPerformAction(retained, kAXPressAction as CFString)
    try await menuFocus("stale-reopen", result: result)
  }
  if nodes().contains(where: { role($0) == "AXMenuItem" && names($0).contains("Mark for review…") })
  {
    key(pid, 125)
    try await pause(130)
    key(pid, 36)
  }
  try await snap("keyboard-result")
  key(pid, 53)
  try await pause(450)
  try await open(0)
  try await snap("alert")
  key(pid, 53)
  try await snap("alert-cancel")
  try await open(0)
  try await pause(450)
  key(pid, 36)
  try await snap("reviewed")
  try await open(1)
  try await snap("confirmation")
  try await click(false, at: other)
  try await snap("outside")
  key(pid, 53)
  try await snap("confirmation-cancel")
  try await open(1)
  try await pause(450)
  key(pid, 36)
  try await snap("confirmation-return")
  // If Return leaves the panel open, explicitly cancel before the independent removal.
  if nodes().contains(where: { role($0) == "AXButton" && names($0).contains("Remove") }) {
    key(pid, 53)
    try await pause()
  }
  try await open(1)
  try await pause(450)
  guard
    let remove = nodes().first(where: { role($0) == "AXButton" && names($0).contains("Remove") })
  else {
    throw Failure("No destructive action after reopening")
  }
  if pressRemoval {
    try press(remove)
    removalResult = "success"
  } else {
    removalResult = "pointer"
    let button = try frame(remove)
    try await click(false, at: CGPoint(x: button.midX, y: button.midY))
  }
  try await snap("removed")
  guard nodes().contains(where: { names($0).contains("Reviews: 1 · Removed: 1") }) else {
    throw Failure("Wrong removed count after " + removalResult)
  }
  key(pid, 125)
  try await snap("navigate")
}
