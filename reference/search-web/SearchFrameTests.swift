import XCTest

final class SearchFrameTests: XCTestCase {
    @MainActor
    func testSearchFrames() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        let keyboard = app.keyboards.firstMatch
        let search = web.buttons["Search"].firstMatch
        let field = web.descendants(matching: .any).matching(NSPredicate(
            format: "label == %@ AND elementType IN %@", "Find places",
            [XCUIElement.ElementType.searchField.rawValue, XCUIElement.ElementType.textField.rawValue]
        )).firstMatch
        func rect(_ node: XCUIElement) -> [CGFloat] {
            let f = node.frame
            return [f.minX, f.minY, f.width, f.height]
        }
        var frames: [[CGFloat]] = []
        #if SEARCH_ISOLATE
        let count = 12
        #else
        let count = 9
        #endif
        var returned: [CGFloat] = []
        for i in 0..<count {
            let advance = web.buttons["Host \(i)"].firstMatch
            XCTAssertTrue(advance.waitForExistence(timeout: 25))
            XCTAssertTrue(search.exists)
            frames.append(rect(search))
            #if !SEARCH_ISOLATE
            if i == 0 {
                let origin = search.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
                let away = web.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
                origin.press(forDuration: 0.32, thenDragTo: away)
                Thread.sleep(forTimeInterval: 1.1)
                returned = rect(search)
            }
            #endif
            if i + 1 < count { advance.tap() } else { search.tap() }
        }
        XCTAssertTrue(web.buttons["Selected"].firstMatch.waitForExistence(timeout: 5))
        XCTAssertTrue(field.isHittable)
        XCTAssertFalse(keyboard.exists)
        var editor = ["selected":rect(field)]
        field.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
        let tip = app.buttons["Continue"].firstMatch
        if tip.waitForExistence(timeout: 1) {
            tip.tap()
            XCTAssertTrue(tip.waitForNonExistence(timeout: 4))
        }
        Thread.sleep(forTimeInterval: 1)
        editor["focused"] = rect(field)
        app.typeText("lake")
        Thread.sleep(forTimeInterval: 0.5)
        editor["typed"] = rect(field)
        editor["keyboard"] = rect(keyboard)
        let submit = keyboard.buttons["Search"].firstMatch
        XCTAssertTrue(submit.isHittable)
        submit.tap()
        XCTAssertTrue(keyboard.waitForNonExistence(timeout: 6))
        XCTAssertTrue(web.buttons["Finished"].firstMatch.waitForExistence(timeout: 6))
        XCTAssertTrue(search.isHittable)
        editor["restored"] = rect(search)
        let report: [String: Any] = ["frames":frames, "editor":editor, "returned":returned]
        let json = try JSONSerialization.data(withJSONObject: report, options: .sortedKeys)
        print("Search frames", String(decoding: json, as: UTF8.self))
    }
}
