import UIKit
import XCTest

final class TouchTests: XCTestCase {
    func testSwitchBoundary() {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = "light"
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let toggle = app.switches.firstMatch
        guard toggle.waitForExistence(timeout: 15) else { return XCTFail("Missing switch") }
        let center = toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        var index = 0
        for distance: CGFloat in [9, 10, 8] {
            for on in [false, true] {
                let initial = on ? "1" : "0"
                if toggle.value as? String != initial {
                    toggle.tap()
                    index += 1
                    Thread.sleep(forTimeInterval: 0.65)
                }
                XCTAssertEqual(toggle.value as? String, initial)
                let start = center.withOffset(CGVector(dx: on ? 12 : -12, dy: 0))
                let dx = on ? -distance : distance
                start.press(forDuration: 0.5,
                            thenDragTo: start.withOffset(CGVector(dx: dx, dy: 0)),
                            withVelocity: 80, thenHoldForDuration: 0.5)
                index += 1
                Thread.sleep(forTimeInterval: 0.65)
                let final = toggle.value as? String ?? "missing"
                print("BOUNDARY", index, Int(dx), initial, final)
                XCTAssertTrue(final == "1" || final == "0")
            }
        }
    }
}
