import XCTest

final class MenuSelectionTests: XCTestCase {
    @MainActor
    func testSelectionOnMenuReturn() throws {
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
            XCTAssertTrue(button.waitForExistence(timeout: 5), name)
            XCTAssertTrue(button.isHittable, name)
            XCTAssertGreaterThanOrEqual(button.frame.height, 44, name)
            button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        }
        XCTAssertTrue(control("Edit Closed textarea").waitForExistence(timeout: 20), app.debugDescription)
        for tree in ["Document", "Closed"] {
            for tag in ["input", "textarea"] {
                let name = tree + " " + tag
                tap("Select " + name)
                for action in ["Cut", "Undo"] {
                    tap("Edit " + name)
                    Thread.sleep(forTimeInterval: 0.7)
                    tap(action)
                    XCTAssertTrue(control(action).waitForNonExistence(timeout: 4), name)
                }
            }
        }
    }
}
