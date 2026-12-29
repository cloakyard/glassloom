import XCTest

final class TableScrollTests: XCTestCase {
    @MainActor
    func testScrollDuringDrag() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        XCTAssertTrue(app.webViews.firstMatch.staticTexts["Track 0"].waitForExistence(timeout: 15), app.debugDescription)
        let origin = app.coordinate(withNormalizedOffset: .zero)
        // First row's 44 pt grip, followed by a stationary hold in the
        // middle of the viewport and then a separate hold at its lower edge.
        let start = origin.withOffset(CGVector(dx: 303, dy: 171))
        for y in [291, 436] {
            let destination = origin.withOffset(CGVector(dx: 303, dy: y))
            start.press(forDuration: 0.2, thenDragTo: destination, withVelocity: .fast, thenHoldForDuration: 1.1)
            Thread.sleep(forTimeInterval: 0.4)
        }
    }
}
