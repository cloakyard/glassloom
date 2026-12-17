// A separate process queries the same ApplicationServices API as an assistive client.
import AppKit
import ApplicationServices

func require(_ ok: Bool, _ message: String) throws {
    if !ok { throw NSError(domain: message, code: 1) }
}

func read(_ node: AXUIElement, _ key: String, _ parameter: CFTypeRef? = nil) -> CFTypeRef? {
    var value: CFTypeRef?
    let status: AXError
    if let parameter {
        status = AXUIElementCopyParameterizedAttributeValue(node, key as CFString, parameter, &value)
    } else {
        status = AXUIElementCopyAttributeValue(node, key as CFString, &value)
    }
    return status == .success ? value : nil
}

func waitFor(_ description: String, _ predicate: () -> Bool) throws {
    for _ in 0..<80 {
        if predicate() { return }
        RunLoop.current.run(until: Date(timeIntervalSinceNow: 0.1))
    }
    throw NSError(domain: description, code: 2)
}

func editors(_ node: AXUIElement, depth: Int = 0) -> [AXUIElement] {
    guard depth < 12 else { return [] }
    if let role = read(node, "AXRole") as? String, ["AXTextField", "AXTextArea"].contains(role) {
        return [node]
    }
    return (read(node, "AXChildren") as? [AXUIElement] ?? []).flatMap { editors($0, depth: depth + 1) }
}

func encoded(_ r: NSRange) -> AXValue {
    var value = CFRange(location: r.location, length: r.length)
    return AXValueCreate(.cfRange, &value)!
}

func range(_ value: CFTypeRef?) -> NSRange? {
    var r = CFRange(location: 0, length: 0)
    guard let value, CFGetTypeID(value) == AXValueGetTypeID(),
          AXValueGetValue(value as! AXValue, .cfRange, &r) else { return nil }
    return NSRange(location: r.location, length: r.length)
}

func bounds(_ node: AXUIElement, _ r: NSRange) throws -> CGRect {
    var rect = CGRect.zero
    guard let v = read(node, "AXBoundsForRange", encoded(r)),
          AXValueGetValue(v as! AXValue, .cgRect, &rect) else {
        throw NSError(domain: "Missing AXBoundsForRange \(r)", code: 3)
    }
    return rect
}

func origin(_ node: AXUIElement) throws -> CGPoint {
    var p = CGPoint.zero
    guard let v = read(node, "AXPosition"), AXValueGetValue(v as! AXValue, .cgPoint, &p) else {
        throw NSError(domain: "Missing control position", code: 4)
    }
    return p
}

func relative(_ rect: CGRect, to node: AXUIElement) throws -> [CGFloat] {
    let p = try origin(node)
    return [rect.minX - p.x, rect.minY - p.y, rect.width, rect.height]
}

func hit(_ node: AXUIElement, _ r: NSRange) throws -> [CGFloat] {
    let box = try bounds(node, r)
    try require(!box.isEmpty, "Empty bounds for \(r)")
    var p = CGPoint(x: box.midX, y: box.midY)
    let actual = range(read(node, "AXRangeForPosition", AXValueCreate(.cgPoint, &p)!))
    try require(actual == r, "Hit at \(box) returned \(String(describing: actual)), expected \(r)")
    return try relative(box, to: node)
}

func set(_ node: AXUIElement, _ key: String, _ value: CFTypeRef) throws {
    let status = AXUIElementSetAttributeValue(node, key as CFString, value)
    try require(status == .success, "Cannot set \(key), error \(status.rawValue)")
}

func select(_ node: AXUIElement, _ text: NSString, _ r: NSRange) throws {
    try set(node, "AXSelectedTextRange", encoded(r))
    try waitFor("Selection \(r) did not take effect") {
        range(read(node, "AXSelectedTextRange")) == r &&
        read(node, "AXSelectedText") as? String == text.substring(with: r)
    }
}

func replay() throws {
    let args = CommandLine.arguments
    try require(args.count == 3 && AXIsProcessTrusted(), "Expected a trusted external AX client")
    let process = Process()
    process.executableURL = URL(fileURLWithPath: args[1])
    process.arguments = ["--study", "--mixed"]
    try process.run()
    defer { if process.isRunning { process.terminate() } }
    let app = AXUIElementCreateApplication(process.processIdentifier)
    var controls = [String: AXUIElement]()
    try waitFor("Missing Trail notes text controls") {
        guard let window = (read(app, "AXWindows") as? [AXUIElement])?.first else { return false }
        controls.removeAll()
        for node in editors(window) {
            for key in ["AXTitle", "AXDescription"] {
                if let label = read(node, key) as? String, !label.isEmpty { controls[label] = node }
            }
        }
        return ["Trail name", "Route", "Gate code"].allSatisfy { controls[$0] != nil }
    }
    let title = controls["Trail name"]!, route = controls["Route"]!, code = controls["Gate code"]!
    let phrase = "A אבג B"
    let note = (phrase + "\n" + String(repeating: "Wind ", count: 15) + "end\ne\u{301}cho\nNorth\nSouth") as NSString
    try require(read(route, "AXRole") as? String == "AXTextArea", "Wrong document role")
    try require(read(title, "AXValue") as? String == phrase && read(route, "AXValue") as? String == note as String, "Incorrect text order")
    try require(read(code, "AXSubrole") as? String == "AXSecureTextField", "Missing secure role")
    for key in ["AXValue", "AXSelectedText", "AXStringForRange"] {
        let parameter = key == "AXStringForRange" ? encoded(NSRange(location: 0, length: 1)) : nil
        try require((read(code, key, parameter) as? String ?? "").isEmpty, "Secure field exposed text through \(key)")
    }
    var result: [String: Any] = ["protected": true, "revision": ProcessInfo.processInfo.environment["GITHUB_SHA"] ?? "local",
                                 "run": ProcessInfo.processInfo.environment["GITHUB_RUN_ID"] ?? "local"]
    for (key, node) in [("title", title), ("route", route)] {
        let boxes = try (2...4).map { try hit(node, NSRange(location: $0, length: 1)) }
        try require(boxes[0][0] > boxes[1][0] && boxes[1][0] > boxes[2][0], "RTL order in \(key)")
        result[key] = boxes
    }
    // The other replay drives arrow keys through GPUI's input handler.
    // Convert AX control-relative positions to the same window coordinates.
    let output = URL(fileURLWithPath: args[2])
    let keyboard = output.deletingLastPathComponent().appendingPathComponent("direction.json")
    let recording = try JSONSerialization.jsonObject(with: Data(contentsOf: keyboard)) as! [String: Any]
    let xs = recording["caret_x"] as! [Double]
    let window = (read(app, "AXWindows") as! [AXUIElement])[0]
    let inset = try origin(title).x - origin(window).x
    for (i, rect) in (result["title"] as! [[CGFloat]]).enumerated() {
        let left = rect[0] + inset
        try require(abs(left - xs[i + 1]) < 0.01 && abs(left + rect[2] - xs[i]) < 0.01,
                    "AX edges disagree with keyboard stops at Hebrew letter \(i)")
    }
    result["titleInset"] = inset
    try set(title, "AXFocused", kCFBooleanTrue)
    try waitFor("Focus did not reach title") { read(title, "AXFocused") as? Bool == true }
    try select(title, phrase as NSString, NSRange(location: 0, length: 3))
    try set(route, "AXFocused", kCFBooleanTrue)
    try waitFor("Focus did not reach note") { read(route, "AXFocused") as? Bool == true }
    let wrapped = NSRange(location: 8, length: 78)
    guard let line = range(read(route, "AXRangeForLine", NSNumber(value: 1))),
          let next = range(read(route, "AXRangeForLine", NSNumber(value: 2))) else {
        throw NSError(domain: "Missing line ranges", code: 5)
    }
    let split = next.location
    try require(line.location == 8 && NSMaxRange(line) == split && NSMaxRange(next) == 87, "Unexpected wrap \(line) \(next)")
    try require(read(route, "AXLineForIndex", NSNumber(value: split)) as? Int == 2, "Wrong side of soft break")
    let before = try hit(route, NSRange(location: split - 1, length: 1))
    let after = try hit(route, NSRange(location: split, length: 1))
    let both = try relative(bounds(route, wrapped), to: route)
    try require(before[0] > after[0] && before[1] + before[3] == after[1] && both[3] == before[3] + after[3], "Wrapped rows disagree")
    result["wrap"] = ["offset": split, "before": before, "after": after, "bounds": both] as [String: Any]
    try select(route, note, NSRange(location: split, length: 0))
    let insertion = try relative(bounds(route, NSRange(location: split, length: 0)), to: route)
    try require(insertion == [after[0], after[1], 1, after[3]], "Caret on wrong side of soft break")
    result["wrapCaret"] = insertion
    try select(route, note, wrapped)
    let accent = note.range(of: "e\u{301}")
    try require(read(route, "AXStringForRange", encoded(accent)) as? String == "e\u{301}", "Wrong combining sequence")
    result["accent"] = try hit(route, accent)
    let bottom = note.range(of: "South")
    try require(try bounds(route, bottom).isEmpty, "Offscreen word reported visible")
    try select(route, note, bottom)
    result["scrolled"] = try hit(route, NSRange(location: note.length - 1, length: 1))
    try require(try bounds(route, NSRange(location: 0, length: 1)).isEmpty, "First row still visible after scroll")
    try set(route, "AXValue", "one\n" as CFString)
    try waitFor("Document did not accept a trailing newline") { read(route, "AXValue") as? String == "one\n" }
    let lastLine = NSRange(location: 4, length: 0)
    try require(range(read(route, "AXRangeForLine", NSNumber(value: 1))) == lastLine &&
                read(route, "AXInsertionPointLineNumber") as? Int == 1, "Missing empty final row")
    let finalCaret = try relative(bounds(route, lastLine), to: route)
    try require(finalCaret == [after[0], before[1], 1, after[3]], "Trailing caret frame \(finalCaret)")
    result["trailingCaret"] = finalCaret
    try set(title, "AXFocused", kCFBooleanTrue)
    try waitFor("Title lost focus") { read(title, "AXFocused") as? Bool == true }
    let sample = "x🌊e\u{301}Z"
    try set(title, "AXValue", sample as CFString)
    try waitFor("AX replacement failed") { read(title, "AXValue") as? String == sample }
    let emoji = NSRange(location: 1, length: 2)
    try select(title, sample as NSString, emoji)
    result["emoji"] = try hit(title, emoji)
    try set(title, "AXSelectedText", "y" as CFString)
    try waitFor("Replacement touched text outside the selected emoji") {
        read(title, "AXValue") as? String == "xye\u{301}Z" &&
        range(read(title, "AXSelectedTextRange")) == NSRange(location: 2, length: 0)
    }
    result["replacement"] = read(title, "AXValue") as? String
    try set(title, "AXValue", "" as CFString)
    try waitFor("Title did not clear") { read(title, "AXValue") as? String == "" }
    let empty = NSRange(location: 0, length: 0)
    try require(range(read(title, "AXVisibleCharacterRange")) == empty, "Placeholder appeared as text")
    let caret = try relative(bounds(title, empty), to: title)
    try require(caret[0] >= 0 && caret[2] == 1 && caret[3] == 19, "Missing empty field caret \(caret)")
    result["emptyCaret"] = caret
    try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys, .prettyPrinted])
        .write(to: output)
    print("Passed field and document AX bounds, hits, wrap, scroll, UTF-16 editing and secure input")
}

do { try replay() } catch {
    FileHandle.standardError.write(Data("\(error)\n".utf8))
    exit(1)
}
