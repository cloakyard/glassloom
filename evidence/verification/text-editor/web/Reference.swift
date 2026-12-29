import AppKit
import SwiftUI

private struct Draft: View {
    @State var text: String
    var body: some View {
        TextEditor(text: $text)
            .font(.system(size: 14))
            .frame(width: 592, height: 216)
    }
}

@main private enum Reference {
    @MainActor static func find(_ view: NSView) -> NSTextView? {
        if let text = view as? NSTextView { return text }
        for child in view.subviews {
            if let text = find(child) { return text }
        }
        return nil
    }

    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        let out = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: false)
        var results = [[String: Any]]()
        for dark in [false, true] {
            let window = NSWindow(
                contentRect: NSRect(x: 0, y: 0, width: 592, height: 216),
                styleMask: [.borderless], backing: .buffered, defer: false)
            window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
            let sample = "Bay 🌊 café\nالميناء 12\nDépart"
            let view = NSHostingView(
                rootView: Draft(text: sample).environment(\.colorScheme, dark ? .dark : .light))
            window.contentView = view
            window.displayIfNeeded()
            RunLoop.main.run(until: Date().addingTimeInterval(0.2))
            guard let text = find(view), window.makeFirstResponder(text), let undo = text.undoManager else {
                fatalError("No backing editor")
            }
            var steps = [String: Any]()
            func record(_ name: String) {
                RunLoop.main.run(until: Date().addingTimeInterval(0.06))
                precondition(!window.isVisible && !window.isKeyWindow)
                let selection = text.selectedRange()
                precondition(text.accessibilitySelectedTextRange() == selection)
                precondition(text.accessibilityRole() == .textArea)
                if name == "initial" || name == "selected" {
                    let bitmap = view.bitmapImageRepForCachingDisplay(in: view.bounds)!
                    view.cacheDisplay(in: view.bounds, to: bitmap)
                    let filename = "\(dark ? "dark" : "light")-\(name).png"
                    try! bitmap.representation(using: .png, properties: [:])!
                        .write(to: out.appendingPathComponent(filename))
                }
                let marked = text.markedRange()
                steps[name] = [
                    "text": text.string, "selection": [selection.location, NSMaxRange(selection)],
                    "marked": text.hasMarkedText() ? [marked.location, NSMaxRange(marked)] : [],
                ]
            }
            text.setSelectedRange(NSRange(location: 6, length: 0))
            record("initial")
            text.deleteBackward(nil)
            record("delete")
            undo.undo()
            record("undo-delete")
            text.setSelectedRange(NSRange(location: 4, length: 0))
            text.deleteForward(nil)
            record("forward-delete")
            undo.undo()
            record("undo-forward")
            text.setSelectedRange(NSRange(location: 4, length: 2))
            record("selected")
            text.insertText("f", replacementRange: text.selectedRange())
            record("replace")
            text.insertText("o", replacementRange: text.selectedRange())
            text.insertText("x", replacementRange: text.selectedRange())
            record("type")
            undo.undo()
            record("undo-type")
            undo.redo()
            record("redo-type")
            let word = (text.string as NSString).range(of: "café")
            text.setSelectedRange(word)
            record("preedit")
            text.setMarkedText("mi", selectedRange: NSRange(location: 2, length: 0), replacementRange: word)
            record("marked")
            text.setMarkedText(
                "minato", selectedRange: NSRange(location: 6, length: 0), replacementRange: text.markedRange()
            )
            record("candidate")
            text.insertText("港", replacementRange: text.markedRange())
            record("commit")
            undo.undo()
            record("undo-commit")
            undo.redo()
            record("redo-commit")
            let line =
                "A long passage wraps at the edge of the writing area so the caret can travel across a visual line without inserting a paragraph break. Follow the tide to the lighthouse."
            let body = Array(repeating: line, count: 10).joined(separator: "\n")
            text.insertText(
                body, replacementRange: NSRange(location: 0, length: (text.string as NSString).length))
            text.setSelectedRange(NSRange(location: 0, length: 0))
            text.moveToEndOfLine(nil)
            let lineEnd = text.selectedRange().location
            text.moveDown(nil)
            let next = text.selectedRange().location
            text.moveToEndOfDocument(nil)
            text.scrollRangeToVisible(text.selectedRange())
            RunLoop.main.run(until: Date().addingTimeInterval(0.08))
            let bottom = text.visibleRect.origin.y
            text.moveToBeginningOfDocument(nil)
            text.scrollRangeToVisible(text.selectedRange())
            RunLoop.main.run(until: Date().addingTimeInterval(0.08))
            let top = text.visibleRect.origin.y
            let wrap: [String: Any] = [
                "line": line, "end": lineEnd, "next": next, "bottom": bottom, "top": top,
            ]
            results.append([
                "dark": dark, "wrap": wrap, "role": text.accessibilityRole()!.rawValue, "steps": steps,
                "key": window.isKeyWindow,
                "frame": [view.frame.width, view.frame.height], "scale": window.backingScaleFactor,
            ])
        }
        let workspace = NSWorkspace.shared
        let report: [String: Any] = [
            "os": ProcessInfo.processInfo.operatingSystemVersionString,
            "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
            "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
            "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast, "cases": results,
        ]
        let data = try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys, .prettyPrinted])
        try data.write(to: out.appendingPathComponent("swiftui.json"))
    }
}
