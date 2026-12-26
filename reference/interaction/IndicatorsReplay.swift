import AppKit
import ScreenCaptureKit

@available(macOS 26, *)
@MainActor func startIndicatorsReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    Task {
        do {
            let mode = ProcessInfo.processInfo.environment["GLASS_INDICATOR_ACTIVITY"]
            let background = mode == "timed" && ProcessInfo.processInfo.environment["GLASS_TIMER_BACKGROUND"] == "1"
            try await Task.sleep(for: .milliseconds(400))
            if background { NSApp.deactivate() }
            try await Task.sleep(for: .milliseconds(300))
            guard window.isKeyWindow != background else { throw ReplayError(message: "Unexpected indicator window activation") }
            let scale = window.backingScaleFactor
            let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
            if mode == "1" || mode == "timed" {
                try await recordActivity(recording, window: window, directory: directory, scale: scale, timed: mode == "timed", command: command)
                _ = command(9)
                NSApp.terminate(nil)
                return
            }
            var levels = [Int32]()
            var steps = mode == "compact" ? [0, 25, 75, 100, 0] : [0, 1, 25, 50, 73, 99, 100, 37, 0, 73, 25, 0]
            // Compare hue independently of the end caps. Keep the original
            // sequence intact for the standalone accessibility study.
            let tints: [Int32] = ProcessInfo.processInfo.environment["GLASS_CONTROL_TRACKING"] == "1"
                ? [0x007aff, 0x34c759, 0xaf52de, 0x808080] : []
            let firstTint = steps.count
            let followUpMS = 1200
            steps += Array(repeating: 73, count: tints.count)
            let trace = tints.isEmpty ? nil : ControlTrace(recording, scale: scale, progress: true)
            for (index, percent) in steps.enumerated() {
                // 0% and 1% both show the minimum cap. Capture a baseline
                // before the first visible change, from 1% to 25%.
                if index == 1 { try await trace?.start() }
                if index == 2 { trace?.mark("start") }
                // 100...200 selects amber. 300...400 selects rose.
                let base = (9...10).contains(index) ? 300 : 100
                _ = command(Int32(base + percent))
                if index >= firstTint { _ = command(0x01000000 | tints[index - firstTint]) }
                // The standalone accessibility comparison needs a settled
                // edge. Tracking keeps both its early and late samples.
                try await Task.sleep(for: .milliseconds(tints.isEmpty ? 700 : 450))
                try await recording.capture(to: directory.appendingPathComponent("frame-\(index).png"))
                levels.append(command(0))
                if !tints.isEmpty {
                    // The 26.7.3 linear bar can still be moving at 450 ms,
                    // even when the other three controls are at the target.
                    try await Task.sleep(for: .milliseconds(followUpMS))
                    try await recording.capture(to: directory.appendingPathComponent("late-\(index).png"))
                    if index == 2 { try await trace?.finish(directory) }
                    guard command(0) == Int32(percent) else {
                        throw ReplayError(message: "Indicator value changed during the hold")
                    }
                }
                if let client = ProcessInfo.processInfo.environment["GLASS_INDICATORS_AX_CLIENT"] {
                    let process = Process()
                    process.executableURL = URL(fileURLWithPath: client)
                    process.arguments = [String(getpid()), directory.appendingPathComponent("ax-\(index).json").path]
                    try process.run()
                    process.waitUntilExit()
                    guard process.terminationStatus == 0 else { throw ReplayError(message: "Indicator AX failed") }
                }
            }
            guard window.isKeyWindow else { throw ReplayError(message: "Indicator window lost focus") }
            let ws = NSWorkspace.shared
            var data: [String: Any] = ["levels": levels, "scale": scale,
                "os": ProcessInfo.processInfo.operatingSystemVersionString,
                "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
                "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
                "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
            if !tints.isEmpty {
                data["tints"] = tints
                data["followUpMS"] = followUpMS
            }
            try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
                .write(to: directory.appendingPathComponent("input.json"))
            _ = command(9)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}
@MainActor @_cdecl("probe_start_indicators_replay")
public func startGPUIIndicatorsReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer, _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Requires macOS 26") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startIndicatorsReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) { op in
        command(context, op)
    }
}
