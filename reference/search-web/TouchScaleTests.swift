import XCTest

final class TouchScaleTests: XCTestCase {
    @MainActor
    func testScaledDragAndExpansion() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        func control(_ name: String) -> XCUIElement {
            web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", name)).firstMatch
        }
        func drag(_ element: XCUIElement, _ dx: CGFloat, _ dy: CGFloat) {
            XCTAssertTrue(element.waitForExistence(timeout: 8))
            Thread.sleep(forTimeInterval: 0.8)
            XCTAssertTrue(element.isHittable)
            let start = element.coordinate(withNormalizedOffset: CGVector(dx: dx == 0 ? 0.5 : 0.32, dy: 0.5))
            let end = start.withOffset(CGVector(dx: dx, dy: dy))
            start.press(forDuration: 0.4, thenDragTo: end, withVelocity: 240, thenHoldForDuration: 0.65)
        }
        for next in ["Next package", "Finished"] {
            XCTAssertTrue(control("Show sheet").waitForExistence(timeout: 20))
            drag(control("Short drag"), 16, 0)
            drag(control("Long drag"), 32, 0)
            control("Show sheet").tap()
            let handle = control("Sheet height")
            drag(handle, 0, 42)
            drag(handle, 0, -0.55 * app.frame.height)
            Thread.sleep(forTimeInterval: 0.8)
            control("Close sheet").tap()
            XCTAssertTrue(handle.waitForNonExistence(timeout: 4))
            XCTAssertTrue(control(next).waitForExistence(timeout: 5))
            if next == "Next package" { control(next).tap() }
        }
    }
}
