import XCTest

final class SearchScaleTests: XCTestCase {
    @MainActor
    func testSearchKeyboard() throws {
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
        var frames: [[String: [CGFloat]]] = []
        func rect(_ node: XCUIElement) -> [CGFloat] {
            let f = node.frame
            return [f.minX, f.minY, f.width, f.height]
        }
        for next in ["Next package", "Finished"] {
            XCTAssertTrue(web.buttons["Glass ready"].firstMatch.waitForExistence(timeout: 30))
            XCTAssertFalse(keyboard.exists)
            // A transformed button's WebKit AX frame can include ink from
            // the dock behind it. Press the center of its actual round face.
            let phone = app.frame.width < 700
            let scale: CGFloat = phone ? 1.25 : 2
            let bottom = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 1))
            let opener = rect(search)
            let y = -32 - 31 * scale
            bottom.withOffset(CGVector(dx: (phone ? 100 : 128) * scale, dy: y)).tap()
            XCTAssertTrue(field.waitForExistence(timeout: 6))
            Thread.sleep(forTimeInterval: 0.9)
            let initial = rect(field)
            bottom.withOffset(CGVector(dx: 30 * scale, dy: y)).tap()
            XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
            let tip = app.buttons["Continue"].firstMatch
            if tip.waitForExistence(timeout: 1) {
                tip.tap()
                XCTAssertTrue(tip.waitForNonExistence(timeout: 4))
            }
            Thread.sleep(forTimeInterval: 1)
            let before = rect(field)
            app.typeText("lake")
            Thread.sleep(forTimeInterval: 0.5)
            frames.append(["button":opener, "selected":initial, "focused":before, "typed":rect(field),
                           "keyboard":rect(keyboard)])
            let submit = keyboard.buttons["Search"].firstMatch
            XCTAssertTrue(submit.isHittable)
            submit.tap()
            XCTAssertTrue(keyboard.waitForNonExistence(timeout: 6))
            XCTAssertTrue(web.buttons[next].firstMatch.waitForExistence(timeout: 6))
            XCTAssertTrue(search.exists)
            if next == "Next package" { web.buttons[next].firstMatch.tap() }
        }
        let json = try JSONSerialization.data(withJSONObject: frames, options: .sortedKeys)
        print("Search scale verified", String(decoding: json, as: UTF8.self))
    }
}
