import AppKit
import SwiftUI

@MainActor private final class Model: ObservableObject {
    @Published var name = ""
    @Published var secret = ""
    var submissions = 0
}

private struct FieldStudy: View {
    @ObservedObject var model: Model
    @Environment(\.colorScheme) private var scheme
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            VStack(alignment: .leading, spacing: 6) {
                Text("Name").frame(height: 16)
                TextField("Enter name", text: $model.name)
            }
            VStack(alignment: .leading, spacing: 6) {
                Text("Password").frame(height: 16)
                SecureField("Enter password", text: $model.secret)
            }
        }
        .onSubmit { model.submissions += 1 }
        .textFieldStyle(.roundedBorder)
        .controlSize(.regular)
        .frame(width: 304)
        .frame(width: 416, height: 206)
        .background(scheme == .dark ? Color(white: 0.16) : Color(white: 0.94))
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum FieldsReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 416, height: 206),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        let model = Model()
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: FieldStudy(model: model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do { try await run(window, model); exit(0) }
            catch { print(error); exit(1) }
        }
        app.run()
    }

    @MainActor static func run(_ window: NSWindow, _ model: Model) async throws {
        let out = URL(fileURLWithPath: CommandLine.arguments[1])
        try await Task.sleep(for: .milliseconds(500))
        let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
        let steps = try String(contentsOfFile: CommandLine.arguments[3], encoding: .utf8)
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let keys: [String: (String, UInt16)] = ["l": ("l",37), "a": ("a",0), "k": ("k",40), "p": ("p",35), "e": ("e",14),
            "left": ("\u{f702}",123), "right": ("\u{f703}",124), "backspace": ("\u{7f}",51),
            "space": (" ",49), "delete": ("\u{f728}",117), "tab": ("\t",48), "enter": ("\r",36)]
        var states = [String]()
        for line in steps.split(separator: "\n") {
            let args = line.split(separator: " ").map(String.init)
            if args.count == 4 {
                let x = CGFloat(Int(args[2])!), end = CGFloat(Int(args[3])!)
                if args[1] == "drag" {
                    recorder.mouse(.leftMouseDown, x, 83)
                    try await Task.sleep(for: .milliseconds(65))
                    recorder.mouse(.leftMouseDragged, (x + end) / 2, 83)
                    try await Task.sleep(for: .milliseconds(65))
                    recorder.mouse(.leftMouseDragged, end, 83)
                    try await Task.sleep(for: .milliseconds(65))
                    recorder.mouse(.leftMouseUp, end, 83)
                } else {
                    for count in 1...(args[1] == "double" ? 2 : 3) {
                        recorder.mouse(.leftMouseDown, x, end, clicks: count)
                        try await Task.sleep(for: .milliseconds(50))
                        recorder.mouse(.leftMouseUp, x, end, clicks: count)
                        try await Task.sleep(for: .milliseconds(50))
                    }
                }
            } else if args.count == 3 && args[1] == "sample" {
                guard let editor = window.firstResponder as? NSTextView,
                      !(editor.delegate is NSSecureTextField) else { throw ReplayError(message: "Expected a plain field") }
                editor.selectAll(nil)
                editor.insertText(args[2].replacingOccurrences(of: "_", with: " "), replacementRange: editor.selectedRange())
                editor.selectAll(nil)
            } else if args.count == 3 {
                let x = CGFloat(Int(args[1])!), y = CGFloat(Int(args[2])!)
                recorder.mouse(.leftMouseDown, x, y)
                try await Task.sleep(for: .milliseconds(65))
                recorder.mouse(.leftMouseUp, x, y)
            } else if args.count == 2 {
                let key = args[1]
                if key.hasPrefix("mod-") {
                    guard let editor = window.firstResponder as? NSTextView else { throw ReplayError(message: "No field editor at " + args[0]) }
                    switch key {
                    case "mod-z", "mod-shift-z":
                        guard !(editor.delegate is NSSecureTextField), let history = editor.undoManager else {
                            throw ReplayError(message: "Missing plain undo manager")
                        }
                        if key == "mod-z" { history.undo() } else { history.redo() }
                    case "mod-a": editor.selectAll(nil)
                    case "mod-v": editor.insertText(board.string(forType: .string)!, replacementRange: editor.selectedRange())
                    case "mod-c", "mod-x":
                        // Validate the native action, then transfer plain selections via a private board.
                        let action = key == "mod-c" ? #selector(NSText.copy(_:)) : #selector(NSText.cut(_:))
                        let item = NSMenuItem(title: "", action: action, keyEquivalent: "")
                        let allowed = editor.validateUserInterfaceItem(item)
                        if args[0].hasPrefix("blocked") {
                            guard !allowed else { throw ReplayError(message: "Secure field allowed export") }
                        } else {
                            guard allowed, !(editor.delegate is NSSecureTextField) else {
                                throw ReplayError(message: "Expected a plain selection")
                            }
                            let selected = (editor.string as NSString).substring(with: editor.selectedRange())
                            board.clearContents()
                            guard board.setString(selected, forType: .string) else { throw ReplayError(message: "Failed private pasteboard write") }
                            if key == "mod-x" { editor.deleteBackward(nil) }
                        }
                    default: throw ReplayError(message: "Unknown command")
                    }
                } else {
                    let base = String(key.split(separator: "-").last!)
                    if base == "digit", !((window.firstResponder as? NSTextView)?.delegate is NSSecureTextField) {
                        throw ReplayError(message: "Expected masked focus")
                    }
                    let digit = Int.random(in: 1...4)
                    let (text, code) = base == "digit" ? (String(digit),UInt16(17+digit)) : keys[base]!
                    var flags = NSEvent.ModifierFlags()
                    if key.hasPrefix("shift-") { flags.insert(.shift) }
                    if key.contains("alt-") { flags.insert(.option) }
                    recorder.key(true, text, code, modifiers: flags)
                    try await Task.sleep(for: .milliseconds(55))
                    recorder.key(false, text, code, modifiers: flags)
                }
            }
            try await Task.sleep(for: .milliseconds(350))
            guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive fields window") }
            let editor = window.firstResponder as? NSTextView
            let selection = editor?.selectedRange() ?? NSRange(location: 0, length: 0)
            let focus = editor == nil ? "none" : ((editor?.delegate is NSSecureTextField) ? "password" : "name")
            let clip = board.string(forType: .string)
            let tag = clip == nil ? "empty" : clip == "ke" ? "pair" : clip == "lakeke" ? "full" : clip == "lake lake" ? "phrase" : clip == "a🌊e\u{301} lake" ? "unicode" : "unexpected"
            guard ["", "l", "la", "lak", "lake", "lakeke", "lakek", "lake ", "lake l",
                   "lake la", "lake lak", "lake lake", "lake k", "a🌊e\u{301} lake", "ap lake"].contains(model.name) || (args.count == 3 && args[1] == "sample"
                    && model.name == args[2].replacingOccurrences(of: "_", with: " ")) else {
                throw ReplayError(message: "Unexpected plain field value")
            }
            let state = "\(args[0]) name=\(model.name) masked=\(model.secret.utf16.count) focus=\(focus) selection=\(selection.location)+\(selection.length) clip=\(tag) submits=\(model.submissions)"
            states.append(state)
            print(state)
            try await recorder.capture(to: out.appendingPathComponent(args[0] + ".png"))
        }
        try (states.joined(separator: "\n") + "\n").write(to: out.appendingPathComponent("states.txt"), atomically: true, encoding: .utf8)
        let workspace = NSWorkspace.shared
        let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
            "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
            "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow]
        try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
            .write(to: out.appendingPathComponent("conditions.json"))
    }
}
