import XCTest

final class HelpRouteTests: XCTestCase {
    @MainActor
    func testHelpTargets() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        let guide = web.links["Calendar guide"].firstMatch
        let local = web.descendants(matching: .any).matching(
            NSPredicate(format: "label == %@", "Calendar help")).firstMatch
        let back = web.links["Back to guide"].firstMatch
        let toggle = web.buttons["Toggle guide"].firstMatch
        func wait(_ text: String) {
            XCTAssertTrue(web.staticTexts[text].firstMatch.waitForExistence(timeout: 18), app.debugDescription)
        }
        func tap(_ item: XCUIElement, _ step: Int) {
            XCTAssertTrue(item.waitForExistence(timeout: 6), app.debugDescription)
            XCTAssertTrue(item.isHittable && item.isEnabled, app.debugDescription)
            item.tap()
            wait("Recorded \(step)")
        }
        wait("Help ready")
        XCTAssertTrue(guide.waitForExistence(timeout: 5), app.debugDescription)
        // Record WebKit's accessible frame independently from the measured
        // CSS target. A glyph-only accessibility frame can still take taps
        // in the surrounding anchor padding.
        for item in [guide, local] {
            XCTAssertTrue(item.waitForExistence(timeout: 5), app.debugDescription)
            print("Help AX \(item.label) \(item.frame) \(item.elementType.rawValue)")
            XCTAssertTrue(item.isHittable && item.isEnabled)
        }
        let center = app.coordinate(withNormalizedOffset: .zero).withOffset(
            CGVector(dx: guide.frame.midX, dy: guide.frame.midY))
        tap(guide, 1)
        tap(back, 2)
        tap(toggle, 3)
        center.tap()
        wait("Recorded 4")
        tap(toggle, 5)
        // The anchor begins at x = 24. Tap its leading padding.
        app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: 28, dy: 162)).tap()
        wait("Recorded 6")
        tap(back, 7)
        tap(local, 8)
        tap(web.buttons["Done"].firstMatch, 9)
    }
}
