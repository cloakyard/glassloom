import XCTest

final class PickerTravelTests: XCTestCase {
    @MainActor
    func testTravel() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        func state(_ label: String) -> XCUIElement {
            web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
        }
        XCTAssertTrue(state("Glass ready").waitForExistence(timeout: 30))
        let center = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        var count = 0
        func drag(_ offset: CGFloat, _ speed: XCUIGestureVelocity) {
            let start = center.withOffset(CGVector(dx: offset, dy: 0))
            let end = center.withOffset(CGVector(dx: -offset, dy: 0))
            start.press(forDuration: 0.65, thenDragTo: end, withVelocity: speed, thenHoldForDuration: 0.5)
            count += 1
            XCTAssertTrue(state("Settled \(count)").waitForExistence(timeout: 6))
        }
        for speed: XCUIGestureVelocity in [140, 270, 420] {
            drag(-84, speed)
            drag(84, speed)
        }
        // Same two endpoints under a scaled ancestor, at about 270 local pt/s.
        drag(-42, 135)
        drag(105, 338)
        // Hide the middle segment. The outer stops keep their original
        // binding values but now sit at the quarter points of the strip.
        drag(-63, 270)
        drag(63, 270)
    }
}
