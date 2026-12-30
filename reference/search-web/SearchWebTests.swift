import XCTest

final class SearchWebTests: XCTestCase {
    @MainActor
    func testExpansion() throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        #if SEARCH_STARTUP
        app.launchEnvironment["SEARCH_STARTUP_TEST"] = "expansion"
        #endif
        app.launch()
        let web = app.webViews.firstMatch
        let search = web.buttons["Search"].firstMatch
        let back = web.buttons["Back to tabs"].firstMatch
        let close = web.buttons["Close"].firstMatch
        let field = web.descendants(matching: .any).matching(NSPredicate(
            format: "label == %@ AND elementType IN %@", "Find places",
            [XCUIElement.ElementType.searchField.rawValue, XCUIElement.ElementType.textField.rawValue]
        )).firstMatch
        let keyboard = app.keyboards.firstMatch
        let toolbar = app.toolbars["Toolbar"].firstMatch
        let keyboardTip = app.buttons["Continue"].firstMatch
        let empty = web.staticTexts["No places found"].firstMatch
        var frames = [String: [String: [CGFloat]]]()
        #if SEARCH_STARTUP
        var snapshots = [String: [Int64]]()
        #endif
        func capture(_ name: String) {
            // Allow the spring and software keyboard to settle before measuring.
            Thread.sleep(forTimeInterval: 0.8)
            print("Search scene", name, app.debugDescription)
            var rects = [String: [CGFloat]]()
            for (key, element) in [("window", app), ("web", web), ("search", search),
                                   ("back", back), ("field", field), ("close", close),
                                   ("keyboard", keyboard), ("toolbar", toolbar), ("empty", empty)]
                where element.exists {
                let rect = element.frame
                rects[key] = [rect.minX, rect.minY, rect.width, rect.height]
            }
            frames[name] = rects
            // Bracket the screenshot request itself. Attachment export and
            // the accessibility queries above can take multiple frames.
            #if SEARCH_STARTUP
            let start = Date().timeIntervalSince1970
            #endif
            let image = XCUIScreen.main.screenshot()
            #if SEARCH_STARTUP
            let end = Date().timeIntervalSince1970
            snapshots[name] = [Int64(start * 1000), Int64(ceil(end * 1000))]
            #endif
            let screen = XCTAttachment(screenshot: image)
            screen.name = name
            screen.lifetime = .keepAlways
            add(screen)
        }
        XCTAssertTrue(search.waitForExistence(timeout: 20))
        capture("start")
        let initial = search.frame
        XCTAssertTrue(search.isHittable)
        XCTAssertFalse(field.exists)
        XCTAssertFalse(keyboard.exists)
        search.tap()
        capture("selected")
        XCTAssertTrue(field.isHittable)
        XCTAssertFalse(keyboard.exists)
        let selected = field.frame
        let tablet = app.frame.width >= 700
        if tablet {
            XCTAssertGreaterThan(selected.minX, initial.maxX)
        } else {
            XCTAssertGreaterThan(selected.width, initial.width)
        }
        field.tap()
        XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
        // A fresh, multilingual simulator can show keyboard onboarding.
        if keyboardTip.waitForExistence(timeout: 1) {
            keyboardTip.tap()
            XCTAssertTrue(keyboardTip.waitForNonExistence(timeout: 4))
        }
        capture("editing")
        XCTAssertGreaterThan(field.frame.width, selected.width)
        XCTAssertLessThanOrEqual(field.frame.maxY, keyboard.frame.minY + 1)
        if tablet {
            XCTAssertFalse(close.exists)
        } else {
            XCTAssertTrue(close.isHittable)
            XCTAssertLessThanOrEqual(close.frame.maxY, keyboard.frame.minY + 1)
        }
        field.typeText("77")
        XCTAssertEqual(field.value as? String, "77")
        capture("typed")
        XCTAssertTrue(empty.exists)
        XCTAssertTrue(app.frame.contains(empty.frame))
        XCTAssertLessThan(empty.frame.maxY, keyboard.frame.minY)
        if tablet {
            let outside = web.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
            outside.tap()
            capture("outside")
            XCTAssertFalse(keyboard.exists)
            XCTAssertFalse(close.exists)
            XCTAssertTrue(field.isHittable)
            XCTAssertEqual(field.value as? String, "77")
            XCTAssertEqual(field.frame.width, selected.width, accuracy: 1)
            field.tap()
            XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
            XCTAssertFalse(close.exists)
            outside.tap()
            XCTAssertTrue(keyboard.waitForNonExistence(timeout: 5))
            XCTAssertTrue(back.isHittable)
            back.tap()
        } else {
            close.tap()
        }
        capture("returned")
        XCTAssertTrue(search.isHittable)
        XCTAssertFalse(close.exists)
        XCTAssertFalse(keyboard.exists)
        XCTAssertFalse(field.exists)
        XCTAssertEqual(search.frame.minX, initial.minX, accuracy: 1)
        XCTAssertEqual(search.frame.minY, initial.minY, accuracy: 1)
        let json = try JSONSerialization.data(withJSONObject: frames, options: .sortedKeys)
        print("Search verified", String(decoding: json, as: UTF8.self))
        #if SEARCH_STARTUP
        let timing = try JSONSerialization.data(withJSONObject: snapshots, options: .sortedKeys)
        print("Search snapshots", String(decoding: timing, as: UTF8.self))
        #endif
    }

    @MainActor
    func testSubmit() {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        #if SEARCH_STARTUP
        app.launchEnvironment["SEARCH_STARTUP_TEST"] = "submission"
        #endif
        app.launch()
        let web = app.webViews.firstMatch
        let search = web.buttons["Search"].firstMatch
        let field = web.searchFields["Find places"].firstMatch
        let keyboard = app.keyboards.firstMatch
        XCTAssertTrue(search.waitForExistence(timeout: 20))
        XCTAssertTrue(web.staticTexts["North Pier"].firstMatch.exists)
        search.tap()
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.tap()
        XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
        let tip = app.buttons["Continue"].firstMatch
        if tip.waitForExistence(timeout: 1) {
            tip.tap()
            XCTAssertTrue(tip.waitForNonExistence(timeout: 4))
        }
        field.typeText("Lake")
        XCTAssertTrue(web.buttons["Lake Cove"].firstMatch.waitForExistence(timeout: 3))
        XCTAssertFalse(web.buttons["North Pier"].firstMatch.exists)
        // Tap the system Return key (labelled Search), never the Web button.
        let submit = keyboard.buttons["Search"].firstMatch
        XCTAssertTrue(submit.isHittable)
        submit.tap()
        XCTAssertTrue(keyboard.waitForNonExistence(timeout: 5))
        XCTAssertTrue(search.waitForExistence(timeout: 5))
        XCTAssertFalse(field.exists)
        XCTAssertFalse(web.buttons["Lake Cove"].firstMatch.exists)
        let destination = web.staticTexts["Lake Cove"].firstMatch
        XCTAssertTrue(destination.exists)
        XCTAssertTrue(web.staticTexts["Lake district"].firstMatch.exists)
        print("Submit verified", destination.label)
    }
}
