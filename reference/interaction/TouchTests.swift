import XCTest

final class TouchTests: XCTestCase {
    func testNativeGestures() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let button = app.buttons["Soundings"]
        XCTAssertTrue(button.waitForExistence(timeout: 10))
        let center = button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        func drag(_ from: XCUICoordinate, _ to: XCUICoordinate) {
            from.press(forDuration: 0.65, thenDragTo: to, withVelocity: 180, thenHoldForDuration: 0.5)
        }
        drag(center, center.withOffset(CGVector(dx: 18, dy: 0)))
        XCTAssertTrue(app.staticTexts["Actions 1, selection 0, value 25"].exists)
        drag(center, center.withOffset(CGVector(dx: 100, dy: -45)))
        XCTAssertTrue(app.staticTexts["Actions 2, selection 0, value 25"].exists)

        let near = app.buttons["Near"].coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        let far = app.buttons["Far"].coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        drag(near, far)
        XCTAssertTrue(app.staticTexts["Actions 2, selection 2, value 25"].exists)

        let thumb = app.sliders["Distance"]
        let from = thumb.coordinate(withNormalizedOffset: CGVector(dx: 0.27, dy: 0.5))
        let to = thumb.coordinate(withNormalizedOffset: CGVector(dx: 0.77, dy: 0.5))
        drag(from, to)
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label MATCHES %@", "Actions 2, selection 2, value 7[0-9]")).firstMatch.exists)
        XCTAssertTrue(app.buttons["Far"].isSelected)
        let toggle = app.switches["Depth alerts"]
        XCTAssertTrue(toggle.waitForExistence(timeout: 3))
        let left = toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.5))
        let right = toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.7, dy: 0.5))
        XCTAssertEqual(toggle.value as? String, "0")
        drag(left, right.withOffset(CGVector(dx: 18, dy: 0)))
        XCTAssertEqual(toggle.value as? String, "1")
        drag(right, left.withOffset(CGVector(dx: -18, dy: 0)))
        XCTAssertEqual(toggle.value as? String, "0")
        Thread.sleep(forTimeInterval: 0.8)
    }
}
