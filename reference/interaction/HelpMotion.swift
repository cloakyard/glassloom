import AppKit
import ApplicationServices
import ScreenCaptureKit

private enum Failure: Error {
  case access, window, focus, arguments
  case missing(String)
  case obstructed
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

private func tree(_ node: AXUIElement) -> [AXUIElement] {
  [node] + (attr(node, "AXChildren") as? [AXUIElement] ?? []).flatMap(tree)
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

private func hostSeconds() -> Double { CMClockGetTime(CMClockGetHostTimeClock()).seconds }

private func wait(_ ms: Int) async throws { try await Task.sleep(for: .milliseconds(ms)) }

@main private enum HelpMotion {
  @MainActor
  static func main() async {
    do { try await capture() } catch {
      print("Help motion capture failed", error)
      exit(1)
    }
  }

  @MainActor
  static func capture() async throws {
    _ = NSApplication.shared
    let args = CommandLine.arguments
    guard args.count == 4 else { throw Failure.arguments }
    guard AXIsProcessTrusted(), CGPreflightPostEventAccess(), CGPreflightScreenCaptureAccess()
    else {
      throw Failure.access
    }
    let profile = args[2]
    let folder = URL(fileURLWithPath: args[3], isDirectory: true)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
    let app = Process()
    app.executableURL = URL(fileURLWithPath: args[1])
    if profile != "swiftui" {
      app.arguments = ["--help-motion"]
      if profile == "touch" { app.arguments?.append("--touch") }
      if profile == "reduced" { app.arguments?.append("--reduce-help-motion") }
    }
    var env = ProcessInfo.processInfo.environment
    env["GLASS_TRACE_FIXTURE"] = "1"
    app.environment = env
    let log = folder.appendingPathComponent("actions.log")
    FileManager.default.createFile(atPath: log.path, contents: nil)
    app.standardOutput = try FileHandle(forWritingTo: log)
    try app.run()
    defer { if app.isRunning { app.terminate() } }
    let pid = app.processIdentifier
    let ax = AXUIElementCreateApplication(pid)
    func active() -> Bool {
      app.isRunning && NSWorkspace.shared.frontmostApplication?.processIdentifier == pid
    }
    func control(_ label: String) -> AXUIElement? {
      (attr(ax, "AXWindows") as? [AXUIElement] ?? []).flatMap(tree).first {
        text($0, "AXRole") == "AXButton" && name($0) == label
      }
    }
    for _ in 0..<80 {
      try await wait(100)
      if active() && control("Calendar help") != nil { break }
    }
    guard active(), let window = (attr(ax, "AXWindows") as? [AXUIElement])?.first else {
      throw Failure.window
    }
    var origin = CGPoint(x: 68, y: 112)
    AXUIElementSetAttributeValue(
      window, "AXPosition" as CFString, AXValueCreate(.cgPoint, &origin)!)
    try await wait(450)
    guard let help = control("Calendar help") else { throw Failure.missing("Help") }
    let box = try frame(help)
    let center = CGPoint(x: box.midX, y: box.midY)
    let bounds = CGRect(x: floor(center.x) - 320, y: floor(center.y) - 36, width: 500, height: 340)
    let content = try await SCShareableContent.excludingDesktopWindows(
      true, onScreenWindowsOnly: true)
    guard let owner = content.applications.first(where: { $0.processID == pid }),
      let display = content.displays.first(where: { $0.frame.contains(bounds) })
    else {
      throw Failure.window
    }
    // SwiftUI's popover is a second AppKit window. Filter by application
    // so the capture sees it and excludes other apps on the display.
    let filter = SCContentFilter(display: display, including: [owner], exceptingWindows: [])
    let config = SCStreamConfiguration()
    config.sourceRect = bounds.offsetBy(dx: -display.frame.minX, dy: -display.frame.minY)
    config.width = Int(bounds.width)
    config.height = Int(bounds.height)
    config.showsCursor = false
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.queueDepth = 6
    let stream = SCStream(filter: filter, configuration: config, delegate: nil)
    let frames = ControlFrames(
      x: 0, y: 0, width: config.width, height: config.height,
      sourceWidth: config.width, sampledRows: Array(stride(from: 0, to: config.height, by: 2)))
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = hostSeconds()
    var events = [[String: Any]]()
    func mark(_ action: String) {
      events.append(["action": action, "ms": (hostSeconds() - start) * 1000])
    }
    func state(_ action: String) throws {
      guard active(), let focused = attr(ax, "AXFocusedUIElement") else { throw Failure.focus }
      let focus = focused as! AXUIElement
      let done = control("Done")
      let trace = try String(contentsOf: log, encoding: .utf8)
      var row: [String: Any] = [
        "action": action, "ms": (hostSeconds() - start) * 1000,
        "focus": [text(focus, "AXRole"), name(focus)],
        "opens": trace.split(separator: "\n").filter { $0 == "Calendar help" }.count,
      ]
      if let done {
        let f = try frame(done)
        row["done"] = [f.minX - bounds.minX, f.minY - bounds.minY, f.width, f.height]
      }
      events.append(row)
    }
    func mouse(_ kind: CGEventType) {
      let event = CGEvent(
        mouseEventSource: nil, mouseType: kind, mouseCursorPosition: center, mouseButton: .left)!
      event.setIntegerValueField(.mouseEventClickState, value: 1)
      event.post(tap: .cghidEventTap)
    }
    func press(_ action: String, _ label: String) throws {
      guard active(), let button = control(label) else { throw Failure.missing(label) }
      mark(action)
      guard AXUIElementPerformAction(button, "AXPress" as CFString) == .success else {
        throw Failure.missing("AXPress " + label)
      }
    }
    func escape(_ action: String) throws {
      guard active() else { throw Failure.focus }
      mark(action)
      for down in [true, false] {
        let e = CGEvent(keyboardEventSource: nil, virtualKey: 53, keyDown: down)!
        e.flags = []
        e.postToPid(pid)
      }
    }
    do {
      try await wait(400)
      try state("rest")
      func requireHit() throws {
        var hit: AXUIElement?
        var hitPid: pid_t = 0
        AXUIElementCopyElementAtPosition(
          AXUIElementCreateSystemWide(), Float(center.x), Float(center.y), &hit)
        guard active(), let hit, AXUIElementGetPid(hit, &hitPid) == .success, hitPid == pid,
          name(hit) == "Calendar help"
        else { throw Failure.obstructed }
      }
      try requireHit()
      mouse(.mouseMoved)
      try await wait(300)
      mark("down")
      mouse(.leftMouseDown)
      do {
        defer {
          mark("lift")
          mouse(.leftMouseUp)
        }
        try await wait(230)
        try state("held")
      }
      try await wait(580)
      try state("opened")
      try escape("escape")
      try await wait(530)
      try state("closed")
      // SwiftUI's AXPress can block until the popover is partly open.
      // Timestamp a real pointer release for the interruptible entry.
      try requireHit()
      mouse(.leftMouseDown)
      do {
        defer {
          mark("early")
          mouse(.leftMouseUp)
        }
        try await wait(55)
      }
      try await wait(90)
      try escape("interrupt")
      try await wait(580)
      try state("interrupted")
      if control("Done") != nil {
        try press("recover", "Done")
        try await wait(540)
      }
      try press("again", "Calendar help")
      try await wait(580)
      try state("reopened")
      if profile == "desktop" || profile == "touch" {
        // Resolve before Escape. An AX tree walk can outlast the entire exit.
        guard let button = control("Calendar help") else { throw Failure.missing("opener") }
        try escape("leave")
        try await wait(55)
        guard active() else { throw Failure.focus }
        mark("resume")
        guard AXUIElementPerformAction(button, "AXPress" as CFString) == .success else {
          throw Failure.missing("reopen during exit")
        }
        try await wait(450)
        try state("resumed")
      }
      try press("dismiss", "Done")
      try await wait(510)
      try state("finished")
    } catch {
      try? await stream.stopCapture()
      throw error
    }
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(folder) }
    let workspace = NSWorkspace.shared
    let report: [String: Any] = [
      "events": events, "times": frames.times.map { ($0 - start) * 1000 },
      "profile": profile, "diameter": [box.width, box.height], "scale": filter.pointPixelScale,
      "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
      "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
      "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
    ]
    try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys])
      .write(to: folder.appendingPathComponent("report.json"))
  }
}
