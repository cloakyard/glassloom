import AppKit
import ScreenCaptureKit

struct ReplayError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

@available(macOS 26, *)
struct ControlRecording {
    let windowID: Int
    let height: CGFloat
    let filter: SCContentFilter
    let config: SCStreamConfiguration

    init(windowID: Int, scale: CGFloat) async throws {
        self.windowID = windowID
        guard let source = try await SCShareableContent.currentProcess.windows.first(where: { $0.windowID == CGWindowID(windowID) }) else {
            throw ReplayError(message: "Cannot find the fixture window")
        }
        filter = SCContentFilter(desktopIndependentWindow: source)
        config = SCStreamConfiguration()
        config.width = Int(source.frame.width * scale)
        config.height = Int(source.frame.height * scale)
        config.showsCursor = false
        config.ignoreShadowsSingleWindow = true
        height = source.frame.height
    }

    // Common run-loop modes also receive input inside AppKit's modal button tracking loop.
    func post(_ event: NSEvent) {
        let loop = CFRunLoopGetMain()
        CFRunLoopPerformBlock(loop, CFRunLoopMode.commonModes.rawValue) {
            MainActor.assumeIsolated { NSApp.postEvent(event, atStart: false) }
        }
        CFRunLoopWakeUp(loop)
    }
    func mouse(_ type: NSEvent.EventType, _ x: CGFloat, _ y: CGFloat) {
        post(NSEvent.mouseEvent(with: type, location: CGPoint(x: x, y: height-y), modifierFlags: [],
            timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: windowID, context: nil,
            eventNumber: 0, clickCount: 1, pressure: type == .leftMouseUp ? 0 : 1)!)
    }
    func key(_ down: Bool, _ character: String, _ code: UInt16, repeatEvent: Bool = false, modifiers: NSEvent.ModifierFlags = []) {
        post(NSEvent.keyEvent(with: down ? .keyDown : .keyUp, location: .zero, modifierFlags: modifiers,
            timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: windowID, context: nil,
            characters: character, charactersIgnoringModifiers: character, isARepeat: repeatEvent, keyCode: code)!)
    }

    func capture(to destination: URL) async throws {
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
        try png.write(to: destination)
    }
}
