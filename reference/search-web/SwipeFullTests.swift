import XCTest

final class SwipeFullTests: XCTestCase {
    @MainActor
    func testRow() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        #if BOUNDARY_ONLY
        app.launchEnvironment["SWIPE_OFFSET"] = "18"
        #endif
        app.launch()
        #if SWIFTUI_LIST
        let row = app.staticTexts["Message"].firstMatch
        #else
        let row = app.webViews.firstMatch.buttons["Message"].firstMatch
        #endif
        XCTAssertTrue(row.waitForExistence(timeout: 15))
        let center = app.frame.midX
        let y = row.frame.midY
        let point = app.coordinate(withNormalizedOffset: .zero)
        #if TWO_ACTIONS
        let holds = [-24, -61, -142, -174, -194, -206, -213, -214, -222, -239, -258, -278, -300, 166, 214, 259]
        let moving = [-61, -142, -194, -213, -214, -239, -278, 166, 259]
        for (velocity, hold, trials) in [(XCUIGestureVelocity.default, 0.45, holds),
                                         (.default, 0, moving), (.fast, 0, moving)] {
            for dx in trials {
                let start = point.withOffset(CGVector(dx: center - CGFloat(dx)/2, dy: y))
                start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: dx, dy: 0)),
                            withVelocity: velocity, thenHoldForDuration: hold)
                Thread.sleep(forTimeInterval: 1.1)
            }
        }
        #else
        let h = app.frame.width > 600 ? 270 : 150
        var pulls = [-24, -61, -124, -166, -196, -216, -234, -250, -258, -260, -278, -300,
                   61, 166, 216, 250, 260, 300]
        #if BOUNDARY_ONLY
        pulls.removeAll()
        #endif
        pulls += [-204,-205,-206,-210,-213,-214,-215,206]
        pulls += [-24,-h-22,-h-25,-h-26,-h-33,-h-42,-h-90,h+90]
        for dx in pulls {
            let start = point.withOffset(CGVector(dx: center - CGFloat(dx)/2, dy: y))
            start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: dx, dy: 0)),
                        withVelocity: .default, thenHoldForDuration: 0.45)
            Thread.sleep(forTimeInterval: 1.1)
        }
        #endif
    }
}
