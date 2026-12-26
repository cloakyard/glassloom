// Exercise native controls through actual XCTest events. The app supplies
// visible binding summaries, never programmatic taps or fabricated gestures.
import XCTest

final class CatalogTests: XCTestCase {
    private func launch(_ page: String) -> XCUIApplication {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["CATALOG_PAGE"] = page
        app.launchEnvironment["CATALOG_INTERACTIONS"] = "1"
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        return app
    }

    private func require(_ element: XCUIElement, file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertTrue(element.waitForExistence(timeout: 6), "Missing \(element)", file: file, line: line)
    }

    func testGlassButton() {
        let app = launch("actions")
        let button = app.buttons["save"], disabled = app.buttons["disabled"]
        require(button)
        button.press(forDuration: 0.6)
        require(app.staticTexts["Saves 1"])
        let start = button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        start.press(forDuration: 0.6, thenDragTo: start.withOffset(CGVector(dx: 0, dy: 225)),
                    withVelocity: 180, thenHoldForDuration: 0.4)
        require(app.staticTexts["Saves 1"])
        button.tap()
        require(app.staticTexts["Saves 2"])
        button.doubleTap()
        require(app.staticTexts["Saves 4"])
        require(disabled)
        XCTAssertFalse(disabled.isEnabled)
        app.coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: disabled.frame.midX, dy: disabled.frame.midY)).tap()
        require(app.staticTexts["Saves 4"])
    }

    func testSearch() {
        let app = launch("search")
        let result = app.descendants(matching: .any)["link-Pine"].firstMatch
        let other = app.descendants(matching: .any)["link-Lagoon"].firstMatch
        require(result)
        require(other)
        let field = app.searchFields.firstMatch
        if !field.exists { app.buttons["Search"].firstMatch.tap() }
        require(field)
        field.tap()
        field.typeText("Pine")
        XCTAssertTrue(other.waitForNonExistence(timeout: 4))
        require(result)
    }

    func testNavigation() {
        let app = launch("search")
        let lagoon = app.descendants(matching: .any)["link-Lagoon"].firstMatch
        require(lagoon)
        lagoon.tap()
        require(app.staticTexts["15 m"])
        app.navigationBars.buttons.firstMatch.tap()
        require(lagoon)
    }

    func testRowActions() {
        let app = launch("list")
        let row = app.staticTexts["Lagoon"].firstMatch
        require(row)
        let saved = app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Saved'")).firstMatch
        require(saved)
        saved.tap()
        XCTAssertTrue(row.waitForNonExistence(timeout: 4))
        saved.tap()
        require(row)
        row.swipeLeft()
        let pin = app.buttons["Pin"].firstMatch
        require(pin)
        pin.tap()
        require(app.staticTexts["Pinned Lagoon"])
        require(row)
    }

    func testEditing() {
        let app = launch("writing")
        let fields = [app.textFields.firstMatch, app.secureTextFields.firstMatch, app.textViews.firstMatch]
        for (i, field) in fields.enumerated() {
            require(field)
            field.tap()
            field.typeText("a")
            require(app.staticTexts[["Lengths 1, 0, 0", "Lengths 1, 1, 0", "Lengths 1, 1, 1"][i]])
        }
    }

    func testValues() {
        let app = launch("values")
        let far = app.segmentedControls.buttons["Far"].firstMatch
        require(far)
        far.tap()
        XCTAssertTrue(far.isSelected)
        require(app.staticTexts["Range 2, stops 3, alerts 1"])
        app.steppers.firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 1, dy: 0.5))
            .withOffset(CGVector(dx: -22, dy: 0)).tap()
        require(app.staticTexts["Range 2, stops 4, alerts 1"])
        // A Form exposes the whole labelled row as a switch as well as the
        // actual track. A tap at the row centre lands outside the track.
        let row = app.switches["Depth alerts"].firstMatch
        let track = row.descendants(matching: .switch).firstMatch
        require(track)
        XCTAssertLessThan(track.frame.width, row.frame.width)
        XCTAssertEqual(track.value as? String, "1")
        track.tap()
        require(app.staticTexts["Range 2, stops 4, alerts 0"])
        XCTAssertEqual(track.value as? String, "0")
    }
}
