import XCTest

final class DisabledExitTests: XCTestCase {
    @MainActor
    func testDisabledWhileEditing() throws {
        try checkExit(native: false)
    }

    @MainActor
    func testNativeDisableWithoutOutsideTap() throws {
        try checkExit(native: true)
    }

    @MainActor
    private func checkExit(native: Bool) throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        if native { app.launchArguments.append("--native-disable") }
        app.launch()
        let web = app.webViews.firstMatch
        let search = web.buttons["Search"].firstMatch
        let field = web.searchFields["Find places"].firstMatch
        let route = web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", "Route")).firstMatch
        let keyboard = app.keyboards.firstMatch
        XCTAssertTrue(search.waitForExistence(timeout: 20))
        XCTAssertGreaterThanOrEqual(app.frame.width, 700)
        search.tap()
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        // WKWebView can expose the input while the Search cap is travelling.
        Thread.sleep(forTimeInterval: 0.8)
        XCTAssertFalse(keyboard.exists)
        let selected = field.frame
        field.tap()
        XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
        let tip = app.buttons["Continue"].firstMatch
        if tip.waitForExistence(timeout: 1) {
            tip.tap()
            XCTAssertTrue(tip.waitForNonExistence(timeout: 4))
        }
        // Measure the expanded field before typing can disable it.
        Thread.sleep(forTimeInterval: 0.8)
        XCTAssertTrue(keyboard.exists)
        let editing = field.frame
        XCTAssertGreaterThan(editing.width, selected.width)
        XCTAssertFalse(route.exists, app.debugDescription)

        field.typeText("77")
        XCTAssertTrue(web.staticTexts["No places found"].firstMatch.waitForExistence(timeout: 4))
        if !native {
            XCTAssertTrue(keyboard.exists)
            web.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        }
        XCTAssertTrue(keyboard.waitForNonExistence(timeout: 5))
        XCTAssertTrue(route.waitForExistence(timeout: 5), app.debugDescription)
        XCTAssertTrue(route.isHittable)
        XCTAssertEqual(field.value as? String, "77")
        Thread.sleep(forTimeInterval: 0.8)
        let returned = field.frame
        XCTAssertEqual(returned.width, selected.width, accuracy: 1)
        XCTAssertEqual(returned.minX, selected.minX, accuracy: 1)
        route.tap()
        XCTAssertTrue(web.staticTexts["North Pier"].firstMatch.waitForExistence(timeout: 5))
        XCTAssertTrue(search.isHittable)
        XCTAssertFalse(keyboard.exists)
        let widths = ["selected": selected.width, "editing": editing.width, "returned": returned.width]
        let data = try JSONSerialization.data(withJSONObject: widths, options: .sortedKeys)
        print(native ? "Native exit verified" : "Disabled exit verified", String(decoding: data, as: UTF8.self))
    }
}
