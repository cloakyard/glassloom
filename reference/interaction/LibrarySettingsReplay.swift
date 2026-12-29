import AppKit
import ApplicationServices
import ScreenCaptureKit

@MainActor
func replaySettings(app: AXUIElement, library: AXUIElement, running: NSRunningApplication, out: URL, mode: String)
  async throws
{
  let pid = running.processIdentifier
  let assistive = mode == "--settings-access"
  let fastClose = mode == "--settings-fast-close"
  let linkTest = mode == "--settings-link"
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
  let cursor = fastClose || linkTest ? nil : CGEvent(source: nil)?.location
  defer { if let cursor { CGWarpMouseCursorPosition(cursor) } }
  var states = [[String: Any]]()
  var secondLinkAction = "pending"
  let keyboardMode = UserDefaults.standard.integer(forKey: "AppleKeyboardUIMode")
  var profile = [String: String]()
  func focusedRole() -> String {
    attribute(app, kAXFocusedUIElementAttribute).map { role($0 as! AXUIElement) } ?? ""
  }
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
    let focus = focusedRole()
    let labels = tree(w).flatMap(names)
    var row: [String: Any] = [
      "state": state, "window": win.windowID, "title": win.title ?? "", "windows": windows().count,
      "focusedRole": focus, "labels": labels, "scale": filter.pointPixelScale,
    ]
    if fastClose || linkTest {
      let fields = tree(w).filter { role($0) == "AXTextField" }
      guard fields.count == 1, let value = attribute(fields[0], kAXValueAttribute) as? String else {
        throw Failure("Expected a single text field at " + state)
      }
      row["entry"] = value
      row["size"] = [bounds.width, bounds.height]
    }
    if linkTest && CFEqual(w, library) {
      let link = try find(w) { role($0) == "AXButton" && names($0).contains("Open Settings") }
      let rect = try frame(link)
      row["link"] = ["role": role(link), "enabled": attribute(link, kAXEnabledAttribute) as? Bool == true,
                     "rect": [rect.minX - bounds.minX, rect.minY - bounds.minY, rect.width, rect.height]]
    }
    if assistive {
      if let active = attribute(app, kAXFocusedUIElementAttribute) {
        row["focusedNames"] = names(active as! AXUIElement)
      }
      let controls = tree(w).filter { ["AXTextField", "AXSwitch", "AXCheckBox", "AXRadioButton", "AXSlider", "AXRadioGroup"].contains(role($0)) }
      row["controls"] = try controls.map { el -> [String: Any] in
        let rect = try frame(el)
        var item: [String: Any] = ["role": role(el), "names": names(el),
          "rect": [rect.minX - bounds.minX, rect.minY - bounds.minY, rect.width, rect.height]]
        for (key, attr) in [("value", kAXValueAttribute), ("enabled", kAXEnabledAttribute),
                            ("min", kAXMinValueAttribute), ("max", kAXMaxValueAttribute)] {
          if let v = attribute(el, attr), v is NSNumber || v is NSString { item[key] = v }
        }
        return item
      }
    }
    states.append(row)
    let workspace = NSWorkspace.shared
    try JSONSerialization.data(
      withJSONObject: [
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "appearance": out.deletingLastPathComponent().lastPathComponent,
        "secondLinkAX": secondLinkAction,
        "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
        "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
        "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
        "keyboardUIMode": keyboardMode,
        "profileRouting": profile,
        "states": states,
      ],
      options: [.prettyPrinted, .sortedKeys]
    ).write(to: out.appendingPathComponent("observations.json"))
  }
  if linkTest {
    // The existing window must be raised by the link, not the replay.
    // Keep the small panel off the center of the display, where a system
    // alert can completely occlude it and suspend presentation.
    func place(_ window: AXUIElement, _ x: CGFloat, _ y: CGFloat) throws {
      var position = CGPoint(x: x, y: y)
      guard AXUIElementSetAttributeValue(window, kAXPositionAttribute as CFString,
                                          AXValueCreate(.cgPoint, &position)!) == .success
      else { throw Failure("Could not place test window") }
    }
    func invokeLink() throws {
      try press(find(library) { role($0) == "AXButton" && names($0).contains("Open Settings") })
    }
    try place(library, 20, 50)
    key(pid, 3, .maskCommand)
    try await pause()
    key(pid, 35) // p
    try await snap("filtered", library)
    try invokeLink()
    let panel = try await settings()
    try place(panel, 72, 130)
    try await snap("linked", panel)
    key(pid, 0, .maskCommand)
    for code: CGKeyCode in [0, 17, 37, 0, 1] { key(pid, code) } // atlas
    try await snap("edited", panel)
    let status = AXUIElementSetAttributeValue(library, kAXMainAttribute as CFString, kCFBooleanTrue)
    guard status == .success else {
      throw Failure("Could not make library main (AX status \(status.rawValue))")
    }
    try await snap("owner", library)
    try invokeLink()
    try await snap("reused", panel)
    key(pid, 13, .maskCommand)
    try await snap("returned", library)
    key(pid, 6) // z must not reach Find
    try await snap("guard", library)
    try invokeLink()
    let reopened = try await settings()
    try place(reopened, 72, 130)
    try await snap("reopened", reopened)
    key(pid, 13, .maskCommand)
    try await snap("closed", library)
    return
  }
  if fastClose {
    // Send keys only to this process. AXPress changes no pointer position.
    func invoke(_ name: String) throws {
      try press(find(library) { role($0) == "AXButton" && names($0).contains(name) })
    }
    key(pid, 3, .maskCommand)
    try await pause()
    key(pid, 35) // p
    try await pause()
    try invoke("Next")
    try await snap("selected", library)
    try resize(library, 580)
    try await snap("compact", library)
    let profiles: [[CGKeyCode]] = [[0, 17, 37, 0, 1], [1, 4, 31, 15, 14]] // atlas, shore
    for (index, profile) in profiles.enumerated() {
      if index == 0 {
        key(pid, 43, .maskCommand)
      } else {
        try invoke("Open Settings")
      }
      let panel = try await settings()
      try await snap(index == 0 ? "opened" : "reopened", panel)
      key(pid, 0, .maskCommand)
      for code in profile { key(pid, code) }
      key(pid, 13, .maskCommand)
      try await snap(index == 0 ? "returned" : "restored", library)
      key(pid, 6) // z
      try await snap(index == 0 ? "guard" : "second-guard", library)
      if index == 0 {
        try resize(library, 680)
        try await snap("expanded", library)
      }
    }
    key(pid, 3, .maskCommand)
    try await pause()
    key(pid, 0, .maskCommand)
    key(pid, 40) // k
    try await snap("refocused", library)
    return
  }
  if mode == "--settings-return" {
    key(pid, 3, .maskCommand)
    try await pause()
    key(pid, 35) // p
    try await snap("first-filtered", library)
    try await click(find(library) { role($0) == "AXButton" && names($0).contains("New Window") })
    let second = try find(app) { role($0) == "AXWindow" && names($0).contains("Place Library") && !CFEqual($0, library) }
    // Distinct widths disambiguate window capture when both GPUI windows share an origin.
    try resize(second, 620)
    try await pause()
    key(pid, 3, .maskCommand)
    try await pause()
    key(pid, 37) // l
    try await pause()
    key(pid, 0) // a
    try await snap("second-filtered", second)
    key(pid, 43, .maskCommand)
    let panel = try await settings()
    try await snap("settings", panel)
    key(pid, 13, .maskCommand)
    try await snap("second-return", second)
    key(pid, 6) // z, without another Find command
    try await snap("second-typed", second)
    key(pid, 3, .maskCommand)
    try await pause()
    key(pid, 0, .maskCommand)
    try await pause()
    key(pid, 40) // k selects Lake, distinct from the first window's Pine
    try await snap("second-refocused", second)
    key(pid, 13, .maskCommand)
    try await snap("first-return", library)
    key(pid, 6)
    try await snap("first-typed", library)
    return
  }
  if assistive {
    func set(_ control: AXUIElement, _ value: CFTypeRef) throws {
      let status = AXUIElementSetAttributeValue(control, kAXValueAttribute as CFString, value)
      guard status == .success else { throw Failure("AX value setter failed for " + role(control) + " (" + String(status.rawValue) + ")") }
    }
    try await snap("first", library)
    key(pid, 3, .maskCommand)
    try await pause()
    key(pid, 35)
    try await snap("filtered", library)
    try press(find(library) { role($0) == "AXButton" && names($0).contains("New Window") })
    try await pause(550)
    let second = try find(app) { role($0) == "AXWindow" && names($0).contains("Place Library") && !CFEqual($0, library) }
    try await snap("second", second)
    key(pid, 43, .maskCommand)
    let panel = try await settings()
    try await snap("opened", panel)
    key(pid, 43, .maskCommand)
    try await snap("reused", panel)
    try set(find(panel) { role($0) == "AXTextField" }, "Atlas" as CFString)
    try await snap("profile", panel)
    try press(find(panel) { ["AXCheckBox", "AXSwitch"].contains(role($0)) })
    try await snap("previews", panel)
    func segment(_ label: String) throws -> AXUIElement {
      try find(panel) { role($0) == "AXRadioButton" && names($0).contains(label) }
    }
    try press(segment("Large"))
    try await snap("large", panel)
    try press(segment("Medium"))
    try await snap("medium", panel)
    try press(segment("Large"))
    let rail = try find(panel) { role($0) == "AXSlider" }
    try set(rail, NSNumber(value: 0.75))
    try await snap("strength", panel)
    guard AXUIElementPerformAction(rail, kAXIncrementAction as CFString) == .success else {
      throw Failure("AXIncrement failed for the slider")
    }
    try await snap("slider-right", panel)
    try set(rail, NSNumber(value: 1))
    try await snap("edited", panel)
    let field = try find(panel) { role($0) == "AXTextField" }
    guard AXUIElementSetAttributeValue(field, kAXFocusedAttribute as CFString, kCFBooleanTrue) == .success else {
      throw Failure("Could not focus the SwiftUI profile field")
    }
    try await snap("tab-start", panel)
    for i in 1...4 {
      key(pid, 48)
      try await snap("tab-" + String(i), panel)
    }
    key(pid, 13, .maskCommand)
    try await snap("second-return", second)
    key(pid, 43, .maskCommand)
    let reopened = try await settings()
    try await snap("reopened", reopened)
    key(pid, 13, .maskCommand)
    try await snap("second-close", second)
    key(pid, 13, .maskCommand)
    try await snap("first-return", library)
    return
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
  profile["afterSwitch"] = focusedRole()
  try await click(find(panel) { names($0).contains("Large") })
  profile["afterPicker"] = focusedRole()
  let rail = try frame(find(panel) { role($0) == "AXSlider" })
  let middle = CGPoint(x: rail.midX, y: rail.midY)
  let end = CGPoint(x: rail.maxX - 2, y: rail.midY)
  try mouse(middle, .leftMouseDown)
  try await pause(80)
  for i in 1...6 {
    try mouse(
      CGPoint(x: middle.x + CGFloat(i) / 6 * (end.x - middle.x), y: end.y), .leftMouseDragged)
    try await pause(60)
    if i == 3 {
      try await snap("tracking", panel)
      if keyboardMode == 0 {
        key(pid, 53) // Escape while tracking. A pointer drag in SwiftUI continues.
        try await pause()
        profile["afterEscape"] = focusedRole()
      }
    }
  }
  try mouse(end, .leftMouseUp)
  try await snap("edited", panel)
  if keyboardMode == 0 {
    // Type without clicking the field or invoking Find. Restore the exact
    // value before checking what the second window receives.
    func profileText() throws -> String {
      let field = try find(panel) { role($0) == "AXTextField" }
      return attribute(field, kAXValueAttribute) as? String ?? ""
    }
    key(pid, 7) // x
    try await pause()
    profile["typed"] = try profileText()
    key(pid, 51) // delete
    try await pause()
    profile["restored"] = try profileText()
  }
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
