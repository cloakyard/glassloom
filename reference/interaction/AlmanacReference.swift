import AppKit
import SwiftUI

// Use the system calendar's own layout. An explicit civil day at noon
// avoids a shift into the previous day on a host outside UTC.
private struct Month: View {
    let calendar: Calendar
    let selected: Date
    let limits: ClosedRange<Date>

    var body: some View {
        DatePicker("Arrival", selection: .constant(selected), in: limits, displayedComponents: .date)
            .labelsHidden()
            .datePickerStyle(.graphical)
            .environment(\.calendar, calendar)
            .environment(\.locale, Locale(identifier: "en_US"))
            .environment(\.timeZone, calendar.timeZone)
            .id(selected)
            .frame(width: 308, height: 328)
            .background(Color(nsColor: .windowBackgroundColor))
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum AlmanacReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(secondsFromGMT: 0)!
        calendar.firstWeekday = 1
        func day(_ month: Int, _ day: Int) -> Date {
            calendar.date(from: DateComponents(year: 2024, month: month, day: day, hour: 12))!
        }
        let samples = [("winter", day(1,31)), ("february", day(2,1)), ("earlier", day(2,27)),
                       ("leap", day(2,29)), ("first", day(3,1)), ("commit", day(3,15))]
        let limits = day(1,24)...day(3,15)
        func month(_ date: Date) -> Month {
            Month(calendar: calendar, selected: date, limits: limits)
        }
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 308, height: 328),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        let view = NSHostingView(rootView: month(samples[0].1))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                var dates = [String: String]()
                for (name, date) in samples {
                    view.rootView = month(date)
                    try await Task.sleep(for: .milliseconds(450))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive Almanac") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                    let values = calendar.dateComponents([.year, .month, .day], from: date)
                    dates[name] = String(format: "%04d-%02d-%02d", values.year!, values.month!, values.day!)
                }
                let workspace = NSWorkspace.shared
                let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow,
                    "calendar": "gregorian", "locale": "en_US", "timezone": "UTC", "dates": dates]
                try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("conditions.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
