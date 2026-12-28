import XCTest

final class MenuFocusTests: XCTestCase {
    @MainActor
    func testFocusDuringCommand() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        func control(_ name: String) -> XCUIElement {
            web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", name)).firstMatch
        }
        XCTAssertTrue(control("Current Closed Revoke").waitForExistence(timeout: 20), app.debugDescription)
        let versions = control("Previous Document Normal").exists ? ["Previous", "Current"] : ["Current"]
        for version in versions {
            for tree in ["Document", "Closed"] {
                for mode in ["Normal", "Revoke"] {
                    let name = "\(version) \(tree) \(mode)"
                    let trigger = control(name)
                    XCTAssertTrue(trigger.isHittable, name)
                    trigger.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
                    let row = control("Edit")
                    XCTAssertTrue(row.waitForExistence(timeout: 4), name)
                    // Wait for the touch reveal before selecting the row.
                    Thread.sleep(forTimeInterval: 0.7)
                    XCTAssertTrue(row.isHittable, name)
                    XCTAssertGreaterThanOrEqual(row.frame.height, 44, name)
                    row.tap()
                    XCTAssertTrue(row.waitForNonExistence(timeout: 4), name)
                }
            }
        }
    }
}
