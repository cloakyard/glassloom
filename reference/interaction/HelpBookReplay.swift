import AppKit
import ApplicationServices

private enum Failure: Error {
  case missing(String)
  case obstructed, inactive, noAccess
}

private func attr(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
  var result: CFTypeRef?
  AXUIElementCopyAttributeValue(node, key as CFString, &result)
  return result
}

private func text(_ node: AXUIElement, _ key: String) -> String {
  attr(node, key) as? String ?? ""
}

private func name(_ node: AXUIElement) -> String {
  let title = text(node, "AXTitle")
  return title.isEmpty ? text(node, "AXDescription") : title
}

private func frame(_ node: AXUIElement) throws -> CGRect {
  var point = CGPoint.zero
  var size = CGSize.zero
  guard let p = attr(node, "AXPosition"), let s = attr(node, "AXSize"),
    AXValueGetValue(p as! AXValue, .cgPoint, &point),
    AXValueGetValue(s as! AXValue, .cgSize, &size),
    size.width > 0, size.height > 0
  else { throw Failure.missing(name(node)) }
  return CGRect(origin: point, size: size)
}

private func tree(_ node: AXUIElement) -> [AXUIElement] {
  [node] + (attr(node, "AXChildren") as? [AXUIElement] ?? []).flatMap(tree)
}

private func wait(_ seconds: Double) {
  RunLoop.current.run(until: Date(timeIntervalSinceNow: seconds))
}

private var viewer: NSRunningApplication? {
  NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.helpviewer").first
}

// The first AX query can expose the book's sidebar before the web content.
private func topic(_ id: String) throws -> [String: String] {
  let heading = "Almanac " + id
  let body = id == "arrival" ? "Choose a travel date." : "Choose a session duration."
  for _ in 0..<60 {
    wait(0.12)
    guard let reader = viewer else { continue }
    let ax = AXUIElementCreateApplication(reader.processIdentifier)
    let windows = attr(ax, "AXWindows") as? [AXUIElement] ?? []
    guard
      let web = windows.flatMap(tree).first(where: {
        text($0, "AXRole") == "AXWebArea" && name($0) == heading
      })
    else { continue }
    let items = tree(web)
    if items.contains(where: { text($0, "AXRole") == "AXHeading" && name($0) == heading }),
      items.contains(where: { text($0, "AXRole") == "AXStaticText" && text($0, "AXValue") == body })
    {
      return ["topic": id, "title": name(web), "heading": heading, "body": body]
    }
  }
  throw Failure.missing(heading)
}

private func run(_ path: String, _ profile: String, _ book: String) throws -> [String: Any] {
  guard AXIsProcessTrusted(), CGPreflightPostEventAccess() else { throw Failure.noAccess }
  guard viewer == nil else { throw Failure.obstructed }
  let app = Process()
  app.executableURL = URL(fileURLWithPath: path)
  let swiftUI = profile == "swiftui"
  if !swiftUI {
    app.arguments = ["--links", "--help-book", book] + (profile == "touch" ? ["--touch"] : [])
  }
  try app.run()
  defer { if app.isRunning { app.terminate() } }
  let pid = app.processIdentifier
  let ax = AXUIElementCreateApplication(pid)
  func button(_ label: String) -> AXUIElement? {
    tree(ax).first { name($0) == label + " help" && text($0, "AXRole") == "AXButton" }
  }
  func active() -> Bool { NSWorkspace.shared.frontmostApplication?.processIdentifier == pid }
  for _ in 0..<80 {
    wait(0.10)
    if active(), button("Arrival") != nil { break }
  }
  guard active() else { throw Failure.inactive }
  let windows = attr(ax, "AXWindows") as? [AXUIElement]
  guard let window = windows?.first else { throw Failure.inactive }
  var origin = CGPoint(x: 68, y: 112)
  AXUIElementSetAttributeValue(window, "AXPosition" as CFString, AXValueCreate(.cgPoint, &origin)!)
  wait(0.4)
  var buttons = [[String: Any]]()
  for label in ["Arrival", "Session", "Hidden"] {
    guard let item = button(label), let enabled = attr(item, "AXEnabled") as? Bool else {
      throw Failure.missing(label)
    }
    let box = try frame(item)
    buttons.append([
      "label": name(item), "enabled": enabled, "role": text(item, "AXRole"),
      "url": attr(item, "AXURL") != nil, "size": [box.width, box.height],
    ])
  }
  guard let disabled = button("Hidden") else { throw Failure.missing("disabled") }
  let refusal = AXUIElementPerformAction(disabled, "AXPress" as CFString).rawValue
  wait(0.4)
  guard viewer == nil, active() else { throw Failure.missing("disabled refusal") }

  var stale = [String]()
  var visits = [[String: String]]()
  if !swiftUI {
    func press(_ key: CGKeyCode) throws {
      guard active() else { throw Failure.inactive }
      for down in [true, false] {
        CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: down)!.postToPid(pid)
        wait(0.08)
      }
    }
    for (kind, key) in [("topic", 26), ("book", 20), ("disabled", 19), ("fresh", 18)] {
      guard let target = button("Arrival") else { throw Failure.missing(kind) }
      let bounds = try frame(target)
      let point = CGPoint(x: bounds.midX, y: bounds.midY)
      func mouse(_ type: CGEventType) {
        let e = CGEvent(
          mouseEventSource: nil, mouseType: type, mouseCursorPosition: point, mouseButton: .left)!
        e.setIntegerValueField(.mouseEventClickState, value: 1)
        e.post(tap: .cghidEventTap)
        wait(0.15)
      }
      var hit: AXUIElement?
      var owner: pid_t = 0
      AXUIElementCopyElementAtPosition(
        AXUIElementCreateSystemWide(),
        Float(point.x), Float(point.y), &hit)
      guard active(), let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid,
        name(hit) == "Arrival help"
      else { throw Failure.obstructed }
      mouse(.leftMouseDown)
      do {
        defer { mouse(.leftMouseUp) }
        if kind != "fresh" {
          try press(CGKeyCode(key))
          try press(18)
        }
      }
      if kind == "fresh" {
        var arrival = try topic("arrival")
        arrival["input"] = "Quartz click"
        visits.append(arrival)
        continue
      }
      wait(0.28)
      guard viewer == nil, active() else { throw Failure.missing("stale " + kind) }
      stale.append(kind)
    }
  }
  for id
    in (swiftUI
    ? ["arrival", "session", "arrival", "session"] : ["session", "arrival", "session"])
  {
    guard let target = button(id.capitalized),
      AXUIElementPerformAction(target, "AXPress" as CFString) == .success
    else {
      throw Failure.missing("AXPress " + id)
    }
    var visit = try topic(id)
    visit["input"] = "AXPress"
    visits.append(visit)
  }
  // The caller starts only with no viewer. Close only the tested window.
  if let reader = viewer {
    let owner = AXUIElementCreateApplication(reader.processIdentifier)
    let windows = attr(owner, "AXWindows") as? [AXUIElement] ?? []
    if windows.count == 1 && tree(windows[0]).contains(where: { name($0) == "Almanac session" }) {
      reader.terminate()
    }
  }
  return [
    "profile": profile, "buttons": buttons, "disabledPress": refusal,
    "cancelled": stale, "visits": visits,
  ]
}

do {
  let args = CommandLine.arguments
  guard args.count == 5 else { throw Failure.missing("APP PROFILE BOOK REPORT") }
  let result = try run(args[1], args[2], args[3])
  try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys, .prettyPrinted])
    .write(to: URL(fileURLWithPath: args[4]))
} catch {
  print(error)
  exit(1)
}
