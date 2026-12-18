import AppKit

// Keep the window title and the command captions independent. The window
// widths are client-requested points. The item lists come from NSToolbar.
// The translated controls and the example consume the same logical strings.
// Keep the text in UTF-8 order and let each desktop shape it.
private let translatedTitles: [String: String] = {
    let locale = ProcessInfo.processInfo.environment["TOOLBAR_CAPTIONS"]
    guard locale == "ar" || locale == "he" else { return [:] }
    let path = "crates/glassloom/examples/adaptive_toolbar/bidi.tsv"
    let rows = try! String(contentsOfFile: path, encoding: .utf8)
    return Dictionary(uniqueKeysWithValues: rows.split(whereSeparator: \.isNewline).map { line in
        let fields = line.split(separator: "\t")
        return (String(fields[0]), String(fields[locale == "ar" ? 1 : 2]))
    })
}()

extension AdaptiveToolbar {
    func caption(_ key: String) -> String {
        if let translated = translatedTitles[key] { return translated }
        guard ProcessInfo.processInfo.environment["TOOLBAR_CAPTIONS"] == "de" else { return key }
        return [
            "Previous": "Zum vorherigen Ort zurückkehren", "Next": "Zum nächsten Ort wechseln",
            "Pin": "An die Seitenleiste anheften", "Copy": "Adresse in die Zwischenablage kopieren",
            "Share": "Diesen Ort mit anderen Personen teilen", "Add": "Neuen Ort hinzufügen"
        ][key] ?? key
    }

    @MainActor
    func measureTitles(_ window: NSWindow, _ bar: NSToolbar, _ folder: URL) async throws {
        func show(_ width: Int) async throws -> [String] {
            var rect = window.frame
            rect.size.width = CGFloat(width)
            window.setFrame(rect, display: true)
            try await Task.sleep(for: .milliseconds(12))
            guard window.frame.width == CGFloat(width), window.isKeyWindow else {
                throw ReplayError(message: "Unexpected toolbar window at \(width)")
            }
            return (bar.visibleItems ?? []).flatMap { item -> [String] in
                if item.itemIdentifier == .space || item.itemIdentifier == .flexibleSpace { return [] }
                if let group = item as? NSToolbarItemGroup { return group.subitems.map { $0.label } }
                return [item.label]
            }
        }
        var result = [[String: Any]]()
        let rtl = NSApp.userInterfaceLayoutDirection == .rightToLeft
        guard translatedTitles.isEmpty || rtl else {
            throw ReplayError(message: "Expected right-to-left toolbar")
        }
        let titles = translatedTitles.isEmpty ? ["I", "Places", "All Saved Places", "Favoriten und Sammlungen",
                      "Reiseziele für die nächsten Sommerferien", "現地で保存した場所", ""]
            : ["Places", "City", "Trip", "Mixed", "Dots"].map { caption($0) }
        for (index, title) in titles.enumerated() {
            _ = try await show(900)
            window.title = title
            try await Task.sleep(for: .milliseconds(160))
            var samples = [[String: Any]]()
            // Approach each sample from full width to avoid inheriting
            // the extra space needed to restore the last hidden command.
            func sample(_ width: Int) async throws -> [String] {
                _ = try await show(900)
                let labels = try await show(width)
                samples.append(["width": width, "inline": labels])
                return labels
            }
            var boundaries = [Int]()
            for count in [2, 5, 6] {
                var lo = 200, hi = 900
                while hi - lo > 1 {
                    let mid = (lo + hi) / 2
                    let visible = try await sample(mid)
                    if visible.count >= count { hi = mid } else { lo = mid }
                }
                boundaries.append(hi)
            }
            for width in [840, 540, 400, 360] {
                _ = try await sample(width)
                try await Task.sleep(for: .milliseconds(140))
                let capture = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                try await capture.capture(to: folder.appendingPathComponent("\(index)-\(width).png"))
            }
            guard window.title == title else { throw ReplayError(message: "Title changed during resize") }
            let font = NSFont.systemFont(ofSize: 13, weight: .semibold)
            let advance = (title as NSString).size(withAttributes: [.font: font]).width
            result.append(["title": title, "rtl": rtl, "advance": advance, "thresholds": boundaries, "samples": samples])
            try JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])
                .write(to: folder.appendingPathComponent("titles.json"))
        }
    }
}

extension AdaptiveToolbar {
    // Isolate a one-point walk from a direct jump to the same width.
    @MainActor
    func compareSteps(_ window: NSWindow, _ bar: NSToolbar, _ folder: URL) async throws {
        let full = [640, 540, 532, 520, 400, 360, 400, 520, 532, 540, 552]
        let fine = [640, 532] + Array(536...549) + [552]
        let jumps = (536...549).flatMap { [640, 532, $0] }
        let tests = [("coarse", full, 250), ("fine", fine, 250), ("jumps", jumps, 70),
                     ("fast", fine, 16), ("single", [640, 360, 540, 640], 250)]
        var rows = [[String: Any]]()
        for (name, widths, delay) in tests {
            for width in widths {
                var rect = window.frame
                rect.size.width = CGFloat(width)
                window.setFrame(rect, display: true)
                try await Task.sleep(for: .milliseconds(delay))
                guard window.isKeyWindow, window.frame.width == CGFloat(width) else {
                    throw ReplayError(message: "Invalid step at \(width)")
                }
                let labels = (bar.visibleItems ?? []).flatMap { item -> [String] in
                    if item.itemIdentifier == .space || item.itemIdentifier == .flexibleSpace { return [] }
                    if let group = item as? NSToolbarItemGroup { return group.subitems.map { $0.label } }
                    return [item.label]
                }
                rows.append(["mode": name, "ms": delay, "width": width, "inline": labels,
                             "keyboard": NSApp.isFullKeyboardAccessEnabled])
            }
        }
        try JSONSerialization.data(withJSONObject: rows, options: [.sortedKeys])
            .write(to: folder.appendingPathComponent("steps.json"))
    }
}
