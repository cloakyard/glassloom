import AppKit
import ApplicationServices
import ScreenCaptureKit

@MainActor
func replaySettings(app: AXUIElement, library: AXUIElement, running: NSRunningApplication, out: URL)
  async throws
{
  let pid = running.processIdentifier
  func windows() -> [AXUIElement] { attribute(app, kAXWindowsAttribute) as? [AXUIElement] ?? [] }
  func settings() async throws -> AXUIElement {
    for _ in 0..<40 {
      if let w = windows().first(where: { !names($0).contains("Place Library") }) { return w }
      try await pause(75)
    }
    throw Failure("Settings did not open. Windows: \(windows().map(names))")
  }
  func find(_ w: AXUIElement, _ matches: (AXUIElement) -> Bool) throws -> AXUIElement {
    let elements = tree(w)
    guard let el = elements.first(where: matches) else {
      throw Failure("Missing control in \(elements.map { [role($0)] + names($0) })")
    }
    return el
  }
  func mouse(_ p: CGPoint, _ type: CGEventType) throws {
    var hit: AXUIElement?
    var owner: pid_t = 0
    guard running.isActive,
      AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(p.x), Float(p.y), &hit)
        == .success,
      let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid
    else { throw Failure("Settings pointer target covered") }
    let ev = CGEvent(
      mouseEventSource: nil, mouseType: type, mouseCursorPosition: p, mouseButton: .left)!
    ev.setIntegerValueField(.mouseEventClickState, value: 1)
    ev.post(tap: .cghidEventTap)
  }
  func click(_ el: AXUIElement) async throws {
    let r = try frame(el)
    let p = CGPoint(x: r.midX, y: r.midY)
    try mouse(p, .leftMouseDown)
    try await pause(70)
    try mouse(p, .leftMouseUp)
    try await pause()
  }
  let cursor = CGEvent(source: nil)?.location
  defer { if let cursor { CGWarpMouseCursorPosition(cursor) } }
  var states = [[String: Any]]()
  var secondLinkAction = "pending"
  func snap(_ state: String, _ w: AXUIElement) async throws {
    try await pause(400)
    let bounds = try frame(w)
    guard running.isActive, let active = attribute(app, kAXFocusedWindowAttribute),
      CFEqual(active, w)
    else { throw Failure("Wrong focused window at " + state) }
    let list = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
    guard
      let win = list.windows.first(where: {
        $0.owningApplication?.processID == pid && $0.windowLayer == 0
          && abs($0.frame.minX - bounds.minX) < 2 && abs($0.frame.minY - bounds.minY) < 2
          && abs($0.frame.width - bounds.width) < 2 && abs($0.frame.height - bounds.height) < 2
      })
    else { throw Failure("No matching window at " + state) }
    let filter = SCContentFilter(desktopIndependentWindow: win)
    let config = SCStreamConfiguration()
    config.width = Int(bounds.width * CGFloat(filter.pointPixelScale))
    config.height = Int(bounds.height * CGFloat(filter.pointPixelScale))
    config.ignoreShadowsSingleWindow = true
    config.showsCursor = false
    let image = try await SCScreenshotManager.captureImage(
      contentFilter: filter, configuration: config)
    try NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!.write(
      to: out.appendingPathComponent(state + ".png"))
    let focus = attribute(app, kAXFocusedUIElementAttribute).map { role($0 as! AXUIElement) } ?? ""
    let labels = tree(w).flatMap(names)
    states.append([
      "state": state, "window": win.windowID, "title": win.title ?? "", "windows": windows().count,
      "focusedRole": focus, "labels": labels, "scale": filter.pointPixelScale,
    ])
    let workspace = NSWorkspace.shared
    try JSONSerialization.data(
      withJSONObject: [
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "appearance": out.deletingLastPathComponent().lastPathComponent,
        "secondLinkAX": secondLinkAction,
        "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
        "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
        "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
        "keyboardUIMode": UserDefaults.standard.integer(forKey: "AppleKeyboardUIMode"),
        "states": states,
      ],
      options: [.prettyPrinted, .sortedKeys]
    ).write(to: out.appendingPathComponent("observations.json"))
  }
  key(pid, 3, .maskCommand)
  try await snap("library", library)
  key(pid, 43, .maskCommand)
  let panel = try await settings()
  try await snap("opened", panel)
  key(pid, 43, .maskCommand)
  key(pid, 43, .maskCommand)
  try await snap("reused", panel)
  // Send input to the field the window focused when it opened.
  key(pid, 0, .maskCommand)
  for code: CGKeyCode in [0, 17, 37, 0, 1] {
    key(pid, code)
    try await pause(40)
  }
  try await click(find(panel) { ["AXCheckBox", "AXSwitch"].contains(role($0)) })
  try await click(find(panel) { names($0).contains("Large") })
  let rail = try frame(find(panel) { role($0) == "AXSlider" })
  let middle = CGPoint(x: rail.midX, y: rail.midY)
  let end = CGPoint(x: rail.maxX - 2, y: rail.midY)
  try mouse(middle, .leftMouseDown)
  try await pause(80)
  for i in 1...6 {
    try mouse(
      CGPoint(x: middle.x + CGFloat(i) / 6 * (end.x - middle.x), y: end.y), .leftMouseDragged)
    try await pause(60)
    if i == 3 { try await snap("tracking", panel) }
  }
  try mouse(end, .leftMouseUp)
  try await snap("edited", panel)
  key(pid, 13, .maskCommand)
  try await snap("returned", library)
  key(pid, 35)
  try await snap("typed", library)
  key(pid, 3, .maskCommand)
  try await pause()
  key(pid, 35)
  try await snap("refocused", library)
  try await click(find(library) { role($0) == "AXButton" && names($0).contains("Open Settings") })
  let reopened = try await settings()
  try await snap("linked", reopened)
  key(pid, 13, .maskCommand)
  try await snap("closed", library)
  try await click(find(library) { role($0) == "AXButton" && names($0).contains("New Window") })
  for _ in 0..<40 {
    if windows().count == 2 { break }
    try await pause(75)
  }
  guard
    let second = windows().first(where: {
      names($0).contains("Place Library") && !CFEqual($0, library)
    })
  else { throw Failure("No second library") }
  try await snap("second", second)
  let link = try find(second) { role($0) == "AXButton" && names($0).contains("Open Settings") }
  let status = AXUIElementPerformAction(link, kAXPressAction as CFString)
  secondLinkAction = "AXPress " + String(status.rawValue)
  if status != .success {
    // AX can time out after dispatching the action. Observe its effect before retrying by pointer.
    try await pause(400)
    if !windows().contains(where: { !names($0).contains("Place Library") }) {
      secondLinkAction += ", pointer required"
      try await click(link)
    }
  }
  let shared = try await settings()
  try await snap("second-link", shared)
  key(pid, 13, .maskCommand)
  try await snap("second-return", second)
}
