import XCTest

final class SearchRotationTests: XCTestCase {
    @MainActor
    func testRotation() throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let web = app.webViews.firstMatch
        let search = web.buttons["Search"].firstMatch
        let field = web.searchFields["Find places"].firstMatch
        let keyboard = app.keyboards.firstMatch
        let result = web.buttons["Lake Cove"].firstMatch
        let close = web.buttons["Close"].firstMatch
        let toolbar = app.toolbars["Toolbar"].firstMatch
        let destination = web.staticTexts["Lake Cove"].firstMatch
        var frames = [String: [String: [CGFloat]]]()

        func capture(_ name: String, query: String? = nil) throws {
            // Measure settled rectangles. The simulator can issue several
            // layout and visual viewport updates for a single rotation.
            Thread.sleep(forTimeInterval: 0.8)
            print("Search scene", name, app.debugDescription)
            var rects = [String: [CGFloat]]()
            for (key, element) in [("window", app), ("web", web), ("search", search),
                                   ("field", field), ("close", close), ("keyboard", keyboard),
                                   ("toolbar", toolbar), ("result", result), ("destination", destination)]
                where element.exists {
                let rect = element.frame
                rects[key] = [rect.minX, rect.minY, rect.width, rect.height]
            }
            frames[name] = rects
            let image = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
            image.name = name
            image.lifetime = .keepAlways
            add(image)
            let json = try JSONSerialization.data(withJSONObject: rects, options: .sortedKeys)
            print("Rotation state", name, String(decoding: json, as: UTF8.self))
            if let query {
                XCTAssertEqual(field.value as? String, query)
                XCTAssertTrue(keyboard.exists)
                XCTAssertTrue(field.isHittable)
                XCTAssertTrue(result.isHittable)
                if close.exists { XCTAssertTrue(close.isHittable) }
            }
        }

        XCTAssertTrue(search.waitForExistence(timeout: 20))
        search.tap()
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.tap()
        XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
        let tip = app.buttons["Continue"].firstMatch
        if tip.waitForExistence(timeout: 1) {
            tip.tap()
            XCTAssertTrue(tip.waitForNonExistence(timeout: 4))
        }
        field.typeText("La")
        XCTAssertTrue(result.waitForExistence(timeout: 5))
        try capture("portrait", query: "La")
        for (name, orientation, suffix, query) in [
            ("left", UIDeviceOrientation.landscapeLeft, "k", "Lak"),
            ("upright", .portrait, "e", "Lake"),
            ("right", .landscapeRight, "", "Lake")
        ] {
            XCUIDevice.shared.orientation = orientation
            Thread.sleep(forTimeInterval: 0.8)
            XCTAssertTrue(keyboard.exists)
            if !suffix.isEmpty { field.typeText(suffix) }
            try capture(name, query: query)
        }
        result.tap()
        XCTAssertTrue(keyboard.waitForNonExistence(timeout: 5))
        guard destination.waitForExistence(timeout: 5) else {
            try capture("unresolved")
            XCTFail("The tapped result did not open after rotation")
            return
        }
        XCTAssertTrue(search.isHittable)
        try capture("chosen")
        XCUIDevice.shared.orientation = .portrait
        try capture("returned")
        XCTAssertTrue(search.isHittable)
        XCTAssertTrue(destination.exists)
        XCTAssertFalse(field.exists)
        XCTAssertFalse(keyboard.exists)
        let json = try JSONSerialization.data(withJSONObject: frames, options: .sortedKeys)
        print("Search verified", String(decoding: json, as: UTF8.self))
        print("Submit verified", destination.label)
    }
}
