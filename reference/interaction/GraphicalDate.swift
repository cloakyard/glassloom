import AppKit
import SwiftUI

@MainActor final class Selection: ObservableObject {
    @Published var value: Date
    @Published var limits: ClosedRange<Date>
    init(value: Date, limits: ClosedRange<Date>) { self.value = value; self.limits = limits }
}

struct Month: View {
    let calendar: Calendar
    @ObservedObject var selected: Selection
    var body: some View {
        DatePicker("Arrival", selection: $selected.value, in: selected.limits, displayedComponents: .date)
            .labelsHidden()
            .datePickerStyle(.graphical)
            .environment(\.calendar, calendar)
            .environment(\.locale, Locale(identifier: "en_US"))
            .environment(\.timeZone, calendar.timeZone)
            .frame(width: 308, height: 328)
            .background(Color(nsColor: .windowBackgroundColor))
    }
}

@main enum DateStudy {
    @MainActor static func main() throws {
        NSApplication.shared.setActivationPolicy(.prohibited)
        NSApp.finishLaunching()
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(secondsFromGMT: 0)!
        calendar.firstWeekday = 1
        func day(_ month: Int, _ day: Int) -> Date {
            calendar.date(from: DateComponents(year: 2024, month: month, day: day, hour: 12))!
        }
        let selected = Selection(value: day(2,28), limits: day(1,24)...day(3,15))
        let window = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 308, height: 328),
                              styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        let view = NSHostingView(rootView: Month(calendar: calendar, selected: selected))
        window.contentView = view
        func settle() {
            view.layoutSubtreeIfNeeded()
            RunLoop.main.run(until: Date(timeIntervalSinceNow: 0.12))
        }
        settle()
        func sub(_ v: NSView) -> [NSView] { [v] + v.subviews.flatMap(sub) }
        let picker = sub(view).compactMap({ $0 as? NSDatePicker }).first!
        precondition(window.makeFirstResponder(picker))
        let folder = URL(fileURLWithPath: CommandLine.arguments[1])
        let format = ISO8601DateFormatter()
        format.formatOptions = [.withFullDate]
        func iso(_ d: Date) -> String { format.string(from: d) }
        var rows = [[String: Any]]()
        func capture(_ name: String, move: Bool = false) throws {
            settle()
            let before = iso(picker.dateValue)
            var immediate = before
            if move {
                // NSApplication does not dispatch events into an unordered window.
                // Send the key and the corresponding target action explicitly.
                for type in [NSEvent.EventType.keyDown, .keyUp] {
                    let event = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [.numericPad,.function],
                        timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
                        context: nil, characters: "\u{f703}", charactersIgnoringModifiers: "\u{f703}",
                        isARepeat: false, keyCode: 124)!
                    if type == .keyDown {
                        picker.keyDown(with: event)
                        immediate = iso(picker.dateValue)
                    } else {
                        picker.keyUp(with: event)
                    }
                }
                precondition(picker.sendAction(picker.action, to: picker.target))
                settle()
            }
            let cell = picker.accessibilityChildren()!.first as! NSAccessibilityProtocol
            let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds)!
            view.cacheDisplay(in: view.bounds, to: rep)
            try rep.representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(name + ".png"))
            rows.append(["name": name, "right": move, "before": before, "immediate": immediate,
                         "binding": iso(selected.value), "control": iso(picker.dateValue),
                         "min": iso(picker.minDate!), "max": iso(picker.maxDate!),
                         "size": [picker.frame.width, picker.frame.height],
                         "role": cell.accessibilityRole()!.rawValue, "accessible": iso(cell.accessibilityValue() as! Date),
                         "focused": window.firstResponder === picker])
        }
        for (name, value) in [("winter", day(1,31)), ("february", day(2,1)),
                              ("earlier", day(2,27)), ("eve", day(2,28))] {
            selected.value = value
            try capture(name)
        }
        try capture("leap", move: true)
        try capture("first", move: true)
        selected.value = day(3,15)
        try capture("commit")
        try capture("limit", move: true)
        selected.limits = day(2,5)...day(2,24)
        selected.value = day(2,5)
        try capture("narrow")
        let workspace = NSWorkspace.shared
        let result: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "visible": window.isVisible, "scale": window.backingScaleFactor,
            "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
            "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
            "appearance": window.effectiveAppearance.name.rawValue, "rows": rows]
        try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
            .write(to: folder.appendingPathComponent("conditions.json"))
    }
}
