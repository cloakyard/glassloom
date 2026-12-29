import XCTest

final class LazyGridTests: XCTestCase {
    @MainActor
    func testEditWhileResizing() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        let keyboard = app.keyboards.firstMatch
        func waitFor(_ label: String) {
            let marker = web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
            XCTAssertTrue(marker.waitForExistence(timeout: 12), app.debugDescription)
        }
        for (i,axis) in ["vertical","horizontal"].enumerated() {
            if i == 1 { web.buttons["Next grid"].firstMatch.tap() }
            waitFor(axis + " ready")
            let name = web.textFields["Name"].firstMatch
            let city = web.textFields["City"].firstMatch
            XCTAssertTrue(name.isHittable && city.isHittable, app.debugDescription)
            name.tap()
            XCTAssertTrue(keyboard.waitForExistence(timeout: 8))
            // On this locale the bilingual introduction covers the swipe
            // keyboard tip. Both expose Continue even while one is covered.
            let tips = app.buttons.matching(NSPredicate(format: "label == 'Continue'"))
            if tips.firstMatch.waitForExistence(timeout: 1) {
                for _ in 0..<3 {
                    Thread.sleep(forTimeInterval: 0.6)
                    guard let front = tips.allElementsBoundByIndex.last else { break }
                    front.tap()
                }
                XCTAssertTrue(tips.firstMatch.waitForNonExistence(timeout: 4), app.debugDescription)
            }
            app.typeText("a")
            waitFor("Edit \(3*i+1)")
            XCTAssertTrue(keyboard.exists && name.isHittable && city.isHittable)
            // Do not tap Name again. The same input must receive the next character.
            app.typeText("b")
            waitFor("Edit \(3*i+2)")
            XCTAssertEqual(name.value as? String, "ab")
            city.tap()
            app.typeText("c")
            waitFor("Edit \(3*i+3)")
            XCTAssertTrue(keyboard.exists && name.isHittable && city.isHittable)
            XCTAssertEqual(city.value as? String, "c")
            XCTAssertEqual(name.value as? String, "ab")
            if i == 0 && app.buttons["Done"].firstMatch.exists && app.buttons["Done"].firstMatch.isHittable {
                app.buttons["Done"].firstMatch.tap()
            }
        }
    }
}
