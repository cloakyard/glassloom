import XCTest

final class EditorTests: XCTestCase {
    @MainActor
    func testDraft() throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let web = app.webViews.firstMatch
        let title = web.textFields["Title"].firstMatch
        XCTAssertTrue(title.waitForExistence(timeout: 20))
        XCTAssertEqual(title.value as? String, "Above the tree line")
        let backend = web.staticTexts.matching(NSPredicate(format: "label IN %@", ["WebGL 2", "WebGPU"])).firstMatch
        XCTAssertTrue(backend.waitForExistence(timeout: 15), "The editor never reached a glass renderer")
        let renderer = backend.label
        title.tap()
        title.typeText("777")
        let draft = try XCTUnwrap(title.value as? String)
        XCTAssertTrue(draft.contains("777"))
        XCTAssertEqual(draft.replacingOccurrences(of: "777", with: ""), "Above the tree line")
        let keyboards = app.keyboards.count

        // The keyboard can leave the portrait iPad web view wider than tall.
        // Check the orientation of the full app and the web view's reflow.
        func waitForLayout(_ ready: () -> Bool) {
            // XCTest can report the new orientation while WebKit is still
            // animating the previous viewport and keyboard insets.
            let deadline = Date().addingTimeInterval(5)
            while !ready() && Date() < deadline {
                Thread.sleep(forTimeInterval: 0.1)
            }
        }
        let portraitWidth = web.frame.width
        XCTAssertGreaterThan(app.frame.height, app.frame.width)
        XCUIDevice.shared.orientation = .landscapeLeft
        waitForLayout { app.frame.width > app.frame.height && web.frame.width > portraitWidth }
        XCTAssertGreaterThan(app.frame.width, app.frame.height)
        let landscapeWidth = web.frame.width
        XCTAssertGreaterThan(landscapeWidth, portraitWidth)
        XCTAssertEqual(title.value as? String, draft)
        XCUIDevice.shared.orientation = .portrait
        waitForLayout { app.frame.height > app.frame.width && abs(web.frame.width - portraitWidth) < 1 }
        XCTAssertGreaterThan(app.frame.height, app.frame.width)
        XCTAssertEqual(web.frame.width, portraitWidth, accuracy: 1)
        XCTAssertEqual(title.value as? String, draft)
        title.typeText("\n")

        let solid = web.switches["Solid controls"].firstMatch
        XCTAssertTrue(solid.waitForExistence(timeout: 5))
        XCTAssertEqual(solid.value as? String, "0")
        solid.tap()
        XCTAssertEqual(solid.value as? String, "1")
        XCTAssertTrue(web.staticTexts["Solid"].waitForExistence(timeout: 5))
        XCTAssertEqual(title.value as? String, draft)
        solid.tap()
        XCTAssertEqual(solid.value as? String, "0")
        XCTAssertTrue(web.staticTexts[renderer].waitForExistence(timeout: 5))
        XCTAssertEqual(title.value as? String, draft)

        let slider = web.sliders["Title size (px)"].firstMatch
        let undo = web.buttons["Undo size"].firstMatch
        XCTAssertEqual(slider.value as? String, "36 px")
        XCTAssertFalse(undo.isEnabled)
        let start = slider.coordinate(withNormalizedOffset: CGVector(dx: 0.4, dy: 0.5))
        let end = slider.coordinate(withNormalizedOffset: CGVector(dx: 0.76, dy: 0.5))
        start.press(forDuration: 0.25, thenDragTo: end)
        let adjusted = try XCTUnwrap(slider.value as? String)
        XCTAssertNotEqual(adjusted, "36 px")
        XCTAssertTrue(undo.isEnabled)
        undo.tap()
        XCTAssertEqual(slider.value as? String, "36 px")
        XCTAssertFalse(undo.isEnabled, "One drag must create only one undo entry")
        XCTAssertEqual(title.value as? String, draft)
        print("Editor verified", renderer, "keyboards", keyboards, "widths", portraitWidth, landscapeWidth, "size", adjusted, "draft", draft)
    }
}
