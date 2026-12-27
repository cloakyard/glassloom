import UIKit
import XCTest

// The capture script uses this test only for the pre-keyboard return.
final class SearchBackTests: XCTestCase {
    @MainActor
    func testBackWithoutEditing() {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        let tablet = UIDevice.current.userInterfaceIdiom == .pad
        let field = app.searchFields.firstMatch
        let listen = app.buttons["Listen"].firstMatch
        let search = app.buttons["Search"].firstMatch
        let keyboard = app.keyboards.firstMatch
        for i in 1...3 {
            // A second Search tap in one phone process can show the
            // keyboard. On iPad the tab selection stays separate.
            if i == 1 || !tablet {
                app.launch()
                XCTAssertTrue(listen.waitForExistence(timeout: 5))
            }
            XCTAssertTrue(listen.isSelected)
            search.tap()
            Thread.sleep(forTimeInterval: 0.8)
            XCTAssertFalse(keyboard.exists)
            let back: XCUICoordinate
            if tablet {
                XCTAssertTrue(app.navigationBars.buttons["Search"].firstMatch.isHittable)
                back = listen.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
            } else {
                XCTAssertTrue(field.isHittable)
                // The leading symbol is not a separate accessibility button.
                let midpoint = field.coordinate(withNormalizedOffset: CGVector(dx: 0, dy: 0.5))
                back = midpoint.withOffset(CGVector(dx: -36, dy: 0))
            }
            print("Back target", i, back.screenPoint)
            if i == 3 {
                back.press(forDuration: 0.3)
            } else {
                back.tap()
            }
            Thread.sleep(forTimeInterval: 0.8)
            XCTAssertFalse(keyboard.exists)
            XCTAssertFalse(field.exists)
            XCTAssertTrue(listen.isSelected)
            print("Back verified", i)
        }
    }
}
