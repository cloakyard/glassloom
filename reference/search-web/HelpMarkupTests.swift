import XCTest

final class PlainTests: XCTestCase {
    @MainActor
    func testButtons() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        XCTAssertTrue(web.staticTexts["Plain ready"].firstMatch.waitForExistence(timeout: 15), app.debugDescription)
        for label in ["Plain button", "Dialog button", "Expanded button", "Full button", "Plain guide", "Hidden guide"] {
            let item = web.descendants(matching: .any).matching(NSPredicate(format:"label == %@", label)).firstMatch
            XCTAssertTrue(item.exists, app.debugDescription)
            print("Help AX \(item.label) \(item.frame) \(item.elementType.rawValue)")
        }
    }
}
