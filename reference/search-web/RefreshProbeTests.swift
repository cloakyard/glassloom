import XCTest

final class RefreshProbeTests: XCTestCase {
    @MainActor
    func testRefresh() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let start = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: 180, dy: 270))
        let distances: [CGFloat] = [36, 64, 80, 90, 100, 108, 120, 150, 220, 290, 0, -112]
        for (i, distance) in distances.enumerated() {
            let button = app.buttons["Record \(i)"].firstMatch
            XCTAssertTrue(button.waitForExistence(timeout: 12), app.debugDescription)
            if distance == 0 {
                let refresh = app.buttons["Refresh"].firstMatch
                XCTAssertTrue(refresh.isEnabled && refresh.isHittable, app.debugDescription)
                refresh.tap()
            } else {
                start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: 0, dy: distance)),
                            withVelocity: 260, thenHoldForDuration: 0.22)
            }
            Thread.sleep(forTimeInterval: 0.75)
            button.tap()
        }
        XCTAssertTrue(app.buttons["Record \(distances.count)"].firstMatch.waitForExistence(timeout: 8))
    }
}
