import XCTest

final class SheetEditingTests: XCTestCase {
    @MainActor
    func testEditAfterExpansion() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        let show = web.buttons["Show notes"].firstMatch
        XCTAssertTrue(show.waitForExistence(timeout: 15))
        show.tap()
        let grip = web.descendants(matching: .any).matching(
            NSPredicate(format: "label == 'Sheet height'")).firstMatch
        XCTAssertTrue(grip.waitForExistence(timeout: 6))
        Thread.sleep(forTimeInterval: 0.8)
        let start = grip.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        let end = start.withOffset(CGVector(dx: 0, dy: -0.55 * app.frame.height))
        start.press(forDuration: 0.4, thenDragTo: end, withVelocity: 240, thenHoldForDuration: 0.65)
        Thread.sleep(forTimeInterval: 0.8)
        let name = web.textFields["Name"].firstMatch
        XCTAssertTrue(name.isHittable, app.debugDescription)
        name.tap()
        let keyboard = app.keyboards.firstMatch
        XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
        let tips = app.buttons.matching(NSPredicate(format: "label == 'Continue'"))
        if tips.firstMatch.waitForExistence(timeout: 1) {
            for _ in 0..<3 {
                Thread.sleep(forTimeInterval: 0.6)
                guard let front = tips.allElementsBoundByIndex.last else { break }
                front.tap()
            }
            XCTAssertTrue(tips.firstMatch.waitForNonExistence(timeout: 4))
        }
        app.typeText("7")
        // A new simulator may offer a detected keyboard language after
        // the first character. Do not send Tab to that system prompt.
        let later = app.buttons["Not Now"].firstMatch
        if later.waitForExistence(timeout: 1.5) {
            later.tap()
            XCTAssertTrue(later.waitForNonExistence(timeout: 4))
        }
        XCTAssertEqual(name.value as? String, "7")
        app.typeKey(.tab, modifierFlags: [])
        // No tap or programmatic focus between edits. Tab must reach Caption.
        XCTAssertTrue(web.textViews["Active caption"].firstMatch.waitForExistence(timeout: 5), app.debugDescription)
        app.typeText("8")
        app.typeKey(.tab, modifierFlags: .shift)
        let close = web.buttons["Close edited notes"].firstMatch
        XCTAssertTrue(close.waitForExistence(timeout: 6), app.debugDescription)
        print("Close after typing", close.frame)
        close.tap()
        XCTAssertTrue(web.buttons["Recorded"].firstMatch.waitForExistence(timeout: 6), app.debugDescription)
    }
}
