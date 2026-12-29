import XCTest

final class SwipeSpeedTests: XCTestCase {
    @MainActor
    func testRow() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        #if SWIFTUI_LIST
        let row = app.staticTexts["Message"].firstMatch
        #else
        let row = app.webViews.firstMatch.buttons["Message"].firstMatch
        #endif
        XCTAssertTrue(row.waitForExistence(timeout: 15))
        let start = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: 206, dy: row.frame.midY))
        #if TWO_ACTIONS
        let trials: [(XCUIGestureVelocity, Double, [Int])] = [
            (XCUIGestureVelocity.slow, 0.45, [-61, 57, -179, 179, -84, -75, 133]),
            (.slow, 0.0, [-61, 57, -142, 128]),
            (.default, 0.0, [-61, 57, -142, 128]),
            (.fast, 0.0, [-61, 57, -142, 128])
        ]
        #else
        // Different distances on the narrower single-action tray, including overtravel.
        let trials: [(XCUIGestureVelocity, Double, [Int])] = [
            (.slow, 0, [-43, 47, -91, 87, -153, 135]),
            (.default, 0, [-43, 47, -91, 87, -153, 135]),
            (.fast, 0, [-43, 47, -91, 87, -153, 135])
        ]
        #endif
        for (speed, hold, travel) in trials {
            for dx in travel {
                start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: dx, dy: 0)),
                            withVelocity: speed, thenHoldForDuration: hold)
                Thread.sleep(forTimeInterval: 1)
            }
        }
    }
}
