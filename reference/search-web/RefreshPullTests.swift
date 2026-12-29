import XCTest

final class RefreshPullTests: XCTestCase {
    @MainActor
    func testPullAndScroll() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        func waitFor(_ label: String) {
            let marker = web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
            XCTAssertTrue(marker.waitForExistence(timeout: 15), app.debugDescription)
        }
        waitFor("Pull ready")
        // Use the same contact and speed before, during and after the
        // cancellation. Keep the upward scroll last so it starts at zero.
        let start = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: 180, dy: 270))
        let distances: [CGFloat] = [108, 108, 108, 36, -112]
        for (i, distance) in distances.enumerated() {
            start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: 0, dy: distance)),
                        withVelocity: 260, thenHoldForDuration: 0.22)
            waitFor("Recorded \(i + 1)")
        }
    }
}
