import XCTest

final class SwipeTravelTests: XCTestCase {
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
        for delta in [-60, 56, -24, -40, -50, -54, -58, -80, 48, 56, -120, 104, -165, 112, -83, 80, -26, -30, -34, -36, 30, 36, 40, 80] {
            start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: delta, dy: 0)),
                        withVelocity: .slow, thenHoldForDuration: 0.45)
            Thread.sleep(forTimeInterval: 1)
        }
    }
}
