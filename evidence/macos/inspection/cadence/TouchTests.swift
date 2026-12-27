import UIKit
import XCTest

final class TouchTests: XCTestCase {
    func testSliderCadence() {
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        for trial in 1...4 {
            for mode in trial.isMultiple(of: 2) ? ["dark", "light"] : ["light", "dark"] {
                let name = "\(trial)-\(mode)"
                app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = mode
                app.launchEnvironment["GLASS_CADENCE_RUN"] = name
                app.launch()
                let slider = app.sliders.firstMatch
                guard slider.waitForExistence(timeout: 15) else { return XCTFail("Missing slider") }
                for speed: XCUIGestureVelocity in [120, 320] {
                    for dx: CGFloat in [66, -66] {
                        guard let label = slider.value as? String, label.hasSuffix("%"),
                              let percent = Double(label.dropLast()) else { return XCTFail("Missing grip") }
                        let x = (18.5 + 215 * CGFloat(percent) / 100) / 252
                        let start = slider.coordinate(withNormalizedOffset: CGVector(dx: x, dy: 0.5))
                        start.press(forDuration: 0.5, thenDragTo: start.withOffset(CGVector(dx: dx, dy: 0)),
                                    withVelocity: speed, thenHoldForDuration: 0)
                        Thread.sleep(forTimeInterval: 0.85)
                        XCTAssertNotEqual(slider.value as? String, label)
                    }
                }
                print("CADENCE", name)
                app.terminate()
            }
        }
    }
}
