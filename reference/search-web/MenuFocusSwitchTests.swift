import XCTest

final class MenuFocusSwitchTests: XCTestCase {
    @MainActor
    func testSwitchDuringRestoration() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        func control(_ name: String) -> XCUIElement {
            web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", name)).firstMatch
        }
        func tap(_ name: String) {
            let button = control(name)
            XCTAssertTrue(button.isHittable, name)
            XCTAssertGreaterThanOrEqual(button.frame.height, 44, name)
            button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        }
        XCTAssertTrue(control("View Closed Remove").waitForExistence(timeout: 20), app.debugDescription)
        for tree in ["Document", "Closed"] {
            for mode in ["Rebind", "Disable", "Hide", "Remove"] {
                let name = tree + " " + mode
                tap("Edit " + name)
                XCTAssertTrue(control("Apply Edit").waitForExistence(timeout: 4), name)
                Thread.sleep(forTimeInterval: 0.7)
                tap("View " + name)
                XCTAssertTrue(control("Apply Edit").waitForNonExistence(timeout: 4), name)
                Thread.sleep(forTimeInterval: 0.7)
                if mode == "Rebind" {
                    tap("Apply View")
                    XCTAssertTrue(control("Apply View").waitForNonExistence(timeout: 4), name)
                } else {
                    XCTAssertFalse(control("Apply View").exists, name)
                }
            }
        }
    }
}
