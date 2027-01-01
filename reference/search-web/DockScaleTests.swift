import XCTest

final class DockScaleTests: XCTestCase {
    @MainActor
    func testTabsAndPicker() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        func control(_ label: String) -> XCUIElement {
            web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
        }
        func drag(_ y: CGFloat, _ direction: CGFloat) {
            let center = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: y))
            let scale: CGFloat = app.frame.width < 700 ? 1.25 : 2
            let step = direction * scale * (288 - 8) / 3
            let start = center.withOffset(CGVector(dx: -step, dy: 0))
            #if OUTSIDE_TABS
            let drop: CGFloat = direction > 0 ? 65 : 0
            #else
            let drop: CGFloat = 0
            #endif
            let end = center.withOffset(CGVector(dx: step, dy: drop))
            start.press(forDuration: 0.4, thenDragTo: end, withVelocity: 300, thenHoldForDuration: 0.8)
            Thread.sleep(forTimeInterval: 1.1)
        }
        for next in ["Next package", "Finished"] {
            XCTAssertTrue(control("Glass ready").waitForExistence(timeout: 30))
            drag(0.28, 1)
            drag(0.56, -1)
            XCTAssertTrue(control(next).waitForExistence(timeout: 6))
            if next == "Next package" { control(next).tap() }
        }
    }
}
