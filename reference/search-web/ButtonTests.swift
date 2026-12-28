import XCTest

final class ButtonTests: XCTestCase {
    @MainActor
    func testHoldExitAndRetap() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        for build in ["Previous", "Current", "Plain"] {
            let roles = build == "Plain" ? ["Button"] : ["Standalone", "Navigation"]
            for role in roles {
                let name = "\(build) \(role)"
                let button = web.buttons[name].firstMatch
                XCTAssertTrue(button.waitForExistence(timeout: 20), app.debugDescription)
                XCTAssertTrue(button.isHittable)
                let center = button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
                func recorded(_ count: Int) {
                    let receipt = web.staticTexts["\(name) recorded \(count)"].firstMatch
                    XCTAssertTrue(receipt.waitForExistence(timeout: 5), app.debugDescription)
                }
                center.tap()
                recorded(1)
                center.press(forDuration: 0.9)
                recorded(2)
                let outside = center.withOffset(CGVector(dx: 160, dy: 0))
                center.press(forDuration: 0.55, thenDragTo: outside, withVelocity: .slow,
                             thenHoldForDuration: 0.45)
                recorded(3)
                center.tap()
                recorded(4)
            }
        }
    }
}
