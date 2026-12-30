import XCTest

final class StepperTests: XCTestCase {
    @MainActor
    func testHoldAndReverse() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        for build in ["Previous", "Current"] {
            let plus = web.buttons["\(build) increase"].firstMatch
            let minus = web.buttons["\(build) decrease"].firstMatch
            XCTAssertTrue(plus.waitForExistence(timeout: 20), app.debugDescription)
            XCTAssertTrue(plus.isHittable)
            XCTAssertTrue(minus.isHittable)
            let middle = CGVector(dx: 0.5, dy: 0.5)
            let right = plus.coordinate(withNormalizedOffset: middle)
            let left = minus.coordinate(withNormalizedOffset: middle)
            func recorded(_ count: Int, _ name: String? = nil) {
                let receipt = web.staticTexts["\(name ?? build) recorded \(count)"].firstMatch
                XCTAssertTrue(receipt.waitForExistence(timeout: 5))
            }
            right.tap()
            recorded(1)
            left.tap()
            recorded(2)
            // Reach the upper bound, cross the seam without lifting and
            // hold until the lower bound. A fresh tap must be accepted.
            right.press(forDuration: 1.4, thenDragTo: left, withVelocity: .slow, thenHoldForDuration: 2.8)
            recorded(3)
            right.tap()
            recorded(4)
            if build == "Current" {
                for i in 1...4 {
                    if i <= 2 { right.press(forDuration: 1.5) }
                    else { right.tap() }
                    recorded(i, "Covered")
                }
            }
        }
    }
}
