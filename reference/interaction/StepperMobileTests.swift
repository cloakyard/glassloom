import XCTest

@MainActor
final class StepperMobileTests: XCTestCase {
    func testRest() throws {
        for theme in ["light", "dark"] {
            let app = XCUIApplication()
            app.launchArguments = ["--" + theme]
            app.launch()
            let control = app.steppers.firstMatch
            XCTAssertTrue(control.waitForExistence(timeout: 10))
            let up = control.buttons["Increment"]
            let down = control.buttons["Decrement"]
            XCTAssertTrue(up.isHittable && down.isHittable)
            func bounds(_ r: CGRect) -> [CGFloat] { [r.minX, r.minY, r.width, r.height] }
            func read(_ item: XCUIElement) -> [String: Any] {
                ["label": item.label, "bounds": bounds(item.frame), "value": item.value as? String ?? "",
                 "enabled": item.isEnabled, "hittable": item.isHittable]
            }
            let screen = XCUIScreen.main.screenshot()
            let source = try XCTUnwrap(screen.image.cgImage)
            let factor = screen.image.scale
            let frame = control.frame.insetBy(dx: -12, dy: -12).integral
            let area = frame.applying(CGAffineTransform(scaleX: factor, y: factor))
            let image = try XCTUnwrap(source.cropping(to: area))
            let png = try XCTUnwrap(UIImage(cgImage: image).pngData())
            var sample: [String: Any] = [
                "appearance": theme, "os": ProcessInfo.processInfo.operatingSystemVersionString,
                "screenPixels": [source.width, source.height], "scale": factor, "crop": bounds(frame),
                "stepper": read(control), "decrement": read(down), "increment": read(up),
                "reduceMotion": UIAccessibility.isReduceMotionEnabled,
                "reduceTransparency": UIAccessibility.isReduceTransparencyEnabled,
                "png": png.base64EncodedString()
            ]
            up.tap()
            sample["afterIncrement"] = control.value as? String
            down.tap()
            sample["afterDecrement"] = control.value as? String
            let encoded = try JSONSerialization.data(withJSONObject: sample, options: [.sortedKeys])
            print("StepperSample " + String(decoding: encoded, as: UTF8.self))
            app.terminate()
        }
    }
}
