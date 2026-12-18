import AppKit
import ScreenCaptureKit

// Separate from the fixture so that a modal AppKit tracking loop cannot
// block mouse-up or a screenshot. The driver owns a disposable Mac desktop.
@main
struct ToolbarEdge {
    @MainActor
    static func main() async throws {
        let pid = pid_t(CommandLine.arguments[1])!
        let dir = URL(fileURLWithPath: CommandLine.arguments[2])
        let original = CGEvent(source: nil)?.location
        var down = false
        var point = CGPoint.zero
        func post(_ type: CGEventType) {
            let event = CGEvent(mouseEventSource: nil, mouseType: type,
                                mouseCursorPosition: point, mouseButton: .left)!
            event.setIntegerValueField(.mouseEventClickState, value: 1)
            event.post(tap: .cghidEventTap)
        }
        defer {
            if down { post(.leftMouseUp) }
            if let original { CGWarpMouseCursorPosition(original) }
        }
        func target() async throws -> SCWindow {
            let visible = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
            guard let window = visible.windows.first(where: {
                $0.owningApplication?.processID == pid && $0.windowLayer == 0 && $0.frame.height > 200
            }) else { throw ReplayError(message: "Missing toolbar window") }
            return window
        }
        let initial = try await target()
        let rect = initial.frame
        guard rect.width == 640, CGPreflightPostEventAccess() else {
            throw ReplayError(message: "Check initial bounds and pointer access: \(rect)")
        }
        print("ready")
        fflush(stdout)
        while let line = readLine() {
            let args = line.split(separator: " ").map(String.init)
            guard NSRunningApplication(processIdentifier: pid)?.isActive == true else {
                throw ReplayError(message: "Lost foreground window")
            }
            switch args[0] {
            case "move":
                point = CGPoint(x: rect.minX + CGFloat(Int(args[1])!), y: rect.midY)
                post(down ? .leftMouseDragged : .mouseMoved)
            case "press":
                let w = try await target()
                guard abs(point.x - w.frame.maxX) <= 2, w.windowID == initial.windowID else {
                    throw ReplayError(message: "Pointer is away from right edge")
                }
                down = true
                post(.leftMouseDown)
            case "release":
                post(.leftMouseUp)
                down = false
            case "capture":
                let w = try await target()
                guard w.windowID == initial.windowID, w.frame.origin == rect.origin, w.frame.height == rect.height else {
                    throw ReplayError(message: "Window moved during edge drag")
                }
                let filter = SCContentFilter(desktopIndependentWindow: w)
                let config = SCStreamConfiguration()
                config.width = Int(w.frame.width)
                config.height = Int(w.frame.height)
                config.ignoreShadowsSingleWindow = true
                config.showsCursor = false
                let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
                let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
                try png.write(to: dir.appendingPathComponent(args[1] + ".png"))
            default: throw ReplayError(message: "Unknown edge command")
            }
            print("ok")
            fflush(stdout)
        }
    }
}
