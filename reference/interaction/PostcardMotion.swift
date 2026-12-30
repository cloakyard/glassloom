import AppKit
import ApplicationServices
import ScreenCaptureKit

private enum Failure: Error {
  case access, window, focus, arguments
}

private func attr(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
  var result: CFTypeRef?
  AXUIElementCopyAttributeValue(node, key as CFString, &result)
  return result
}

private func hostSeconds() -> Double {
  CMClockGetTime(CMClockGetHostTimeClock()).seconds
}

@main private enum PostcardMotion {
  @MainActor
  static func main() async {
    do { try await capture() } catch {
      print("Postcard capture failed", error)
      exit(1)
    }
  }

  @MainActor
  static func capture() async throws {
    _ = NSApplication.shared
    let args = CommandLine.arguments
    guard args.count == 3 else { throw Failure.arguments }
    guard AXIsProcessTrusted(), CGPreflightPostEventAccess(), CGPreflightScreenCaptureAccess()
    else {
      throw Failure.access
    }
    let folder = URL(fileURLWithPath: args[2], isDirectory: true)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
    let app = Process()
    app.executableURL = URL(fileURLWithPath: args[1])
    var environment = ProcessInfo.processInfo.environment
    // The study uses a local destination and only posts Space and Escape.
    let receipts = folder.appendingPathComponent("actions.tsv")
    environment["GLASS_POSTCARD_REPORT"] = receipts.path
    app.environment = environment
    try app.run()
    defer { if app.isRunning { app.terminate() } }
    let pid = app.processIdentifier
    let ax = AXUIElementCreateApplication(pid)
    func active() -> Bool {
      app.isRunning && NSWorkspace.shared.frontmostApplication?.processIdentifier == pid
    }
    func focused() -> Bool {
      guard let element = attr(ax, "AXFocusedUIElement") else { return false }
      let item = element as! AXUIElement
      return attr(item, "AXRole") as? String == "AXButton"
        && ["AXTitle", "AXDescription"].contains { attr(item, $0) as? String == "Share" }
        && attr(item, "AXEnabled") as? Bool == true
    }
    for _ in 0..<80 {
      try await Task.sleep(for: .milliseconds(100))
      if active() && focused() { break }
    }
    guard active(), focused() else { throw Failure.focus }
    try await Task.sleep(for: .milliseconds(500))
    let content = try await SCShareableContent.excludingDesktopWindows(
      true, onScreenWindowsOnly: true)
    guard
      let window = content.windows.first(where: {
        $0.owningApplication?.processID == pid && $0.title == "Postcard"
      }), window.frame.width == 640, window.frame.height >= 480
    else { throw Failure.window }
    let filter = SCContentFilter(desktopIndependentWindow: window)
    let config = SCStreamConfiguration()
    config.width = 1280
    config.height = Int(window.frame.height * 2)
    config.showsCursor = false
    config.ignoreShadowsSingleWindow = true
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.queueDepth = 6
    let stream = SCStream(filter: filter, configuration: config, delegate: nil)
    // A narrow vertical strip crosses the static backdrop and preview artwork.
    let frames = ControlFrames(
      x: 100, y: config.height - 960, width: 24, height: 960,
      sourceWidth: config.width)
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = hostSeconds()
    var events = [[String: Any]]()
    func key(_ action: String, _ code: CGKeyCode) async throws {
      guard active() else { throw Failure.window }
      let down = hostSeconds()
      for isDown in [true, false] {
        let event = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: isDown)!
        event.flags = []
        event.postToPid(pid)
        if isDown { try await Task.sleep(for: .milliseconds(15)) }
      }
      events.append(["action": action, "ms": (down - start) * 1000])
    }
    do {
      try await Task.sleep(for: .milliseconds(480))
      for cycle in ["open", "reverse", "reopen"] {
        guard active(), focused() else { throw Failure.focus }
        try await key(cycle, 49)
        try await Task.sleep(for: .milliseconds(cycle == "reverse" ? 150 : 550))
        try await key("escape", 53)
        if cycle == "reverse" {
          try await Task.sleep(for: .milliseconds(45))
          try await key("repeat", 53)
        }
        try await Task.sleep(for: .milliseconds(540))
        guard active(), focused() else { throw Failure.focus }
        let count = try String(contentsOf: receipts, encoding: .utf8).split(separator: "\n").count
        events.append([
          "action": "restored", "ms": (hostSeconds() - start) * 1000, "receipts": count,
        ])
      }
    } catch {
      try? await stream.stopCapture()
      throw error
    }
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(folder) }
    let workspace = NSWorkspace.shared
    let report: [String: Any] = [
      "events": events, "times": frames.times.map { ($0 - start) * 1000 },
      "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
      "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
      "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
    ]
    try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys])
      .write(to: folder.appendingPathComponent("report.json"))
  }
}
