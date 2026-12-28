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
        let near = center.withOffset(CGVector(dx: -84, dy: 0))
        let far = center.withOffset(CGVector(dx: 84, dy: 0))
        var count = 0
        for speed: XCUIGestureVelocity in [140, 270, 420] {
            for (start, end) in [(near, far), (far, near)] {
                start.press(forDuration: 0.65, thenDragTo: end, withVelocity: speed, thenHoldForDuration: 0.5)
                count += 1
                XCTAssertTrue(state("Settled \(count)").waitForExistence(timeout: 6))
            }
        }
    }
}
