import XCTest

final class SwipeContactTests: XCTestCase {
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
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let y = row.frame.midY
        // Stay on the moving face even when the trailing tray is open.
        #if SWIPE_HOLDS
        let trials: [(CGFloat, CGFloat, Double)] = [0.05, 0.10, 0.15].map { (100, 900, $0) }
        #else
        #if SWIPE_SWEEP
        let pulls: [(CGFloat, CGFloat)] = [
            (100, 900), (80, 600), (100, 1600), (120, 1100), (76, 1250), (128, 2000)
        ]
        #else
        let pulls: [(CGFloat, CGFloat)] = [(100, 500), (100, 900), (100, 1600)]
        #endif
        let trials = pulls.map { ($0.0, $0.1, 0.0) }
        #endif
        for (length, speed, hold) in trials + trials.reversed() {
            for dx in [-length, length] {
                let start = origin.withOffset(CGVector(dx: dx < 0 ? 195 : 95, dy: y))
                start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: dx, dy: 0)),
                            withVelocity: XCUIGestureVelocity(rawValue: speed), thenHoldForDuration: hold)
                Thread.sleep(forTimeInterval: 1)
            }
        }
    }
}
