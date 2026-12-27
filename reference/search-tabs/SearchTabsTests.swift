import UIKit
import XCTest

final class SearchTabsTests: XCTestCase {
    func testExpansion() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        func capture(_ name: String) {
            Thread.sleep(forTimeInterval: 0.8)
            print("Captured", name, app.debugDescription)
            let snapshot = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
            snapshot.name = name
            snapshot.lifetime = .keepAlways
            add(snapshot)
        }
        capture("start")
        app.buttons["Search"].firstMatch.tap()
        capture("selected")
        let field = app.searchFields.firstMatch
        if UIDevice.current.userInterfaceIdiom == .pad {
            let control = app.navigationBars.buttons["Search"].firstMatch
            XCTAssertTrue(control.isHittable)
            control.tap()
            capture("searchButton")
        }
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        if !app.keyboards.firstMatch.exists { field.tap() }
        capture("focused")
        if UIDevice.current.userInterfaceIdiom == .pad {
            // iPad has no Close button. End editing by tapping the page.
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.2)).tap()
            capture("dismissed")
            app.buttons["Listen"].firstMatch.tap()
        } else {
            app.buttons["Close"].firstMatch.tap()
        }
        capture("returned")
        XCTAssertTrue(app.buttons["Listen"].firstMatch.isSelected)
        XCTAssertFalse(field.exists)
    }
}
