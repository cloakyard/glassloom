import XCTest

final class SliderProjectionTests: XCTestCase {
    @MainActor
    func testSlider() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        let center = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        for index in 0...4 {
            let ready = web.descendants(matching: .any)
                .matching(NSPredicate(format: "label == %@", "Slider ready \(index)")).firstMatch
            XCTAssertTrue(ready.waitForExistence(timeout: 30))
            if index == 4 { break }
            let direction: CGFloat = index.isMultiple(of: 2) ? 1 : -1
            let grip = center.withOffset(CGVector(dx: -63 * direction, dy: 0))
            let end = center.withOffset(CGVector(dx: 63 * direction, dy: 0))
            grip.press(forDuration: 0.3, thenDragTo: end, withVelocity: 300, thenHoldForDuration: 0.5)
        }
    }
}
