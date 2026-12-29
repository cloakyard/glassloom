import XCTest

final class RefreshProbeTests: XCTestCase {
    @MainActor
    func testRefresh() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let start = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: 180, dy: 270))
        #if REFRESH_RETURN
        let distances: [CGFloat] = [36, 64, 90, 94, 96, 98, 100, 102, 108, 120, 150, 220, 290,
                                    80, 100, 190, 100, 0, -112]
        #else
        let distances: [CGFloat] = [36, 64, 80, 90, 100, 108, 120, 150, 220, 290, 0, -112]
        #endif
        for (i, distance) in distances.enumerated() {
            let button = app.buttons["Record \(i)"].firstMatch
            XCTAssertTrue(button.waitForExistence(timeout: 12), app.debugDescription)
            if distance == 0 {
                let refresh = app.buttons["Refresh"].firstMatch
                XCTAssertTrue(refresh.isEnabled && refresh.isHittable, app.debugDescription)
                refresh.tap()
            } else {
                #if REFRESH_RETURN
                let speed: XCUIGestureVelocity = i == 16 ? 140 : (13...15).contains(i) ? 480 : 260
                #else
                let speed: XCUIGestureVelocity = 260
                #endif
                start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: 0, dy: distance)),
                            withVelocity: speed, thenHoldForDuration: 0.22)
            }
            Thread.sleep(forTimeInterval: 0.75)
            button.tap()
        }
        XCTAssertTrue(app.buttons["Record \(distances.count)"].firstMatch.waitForExistence(timeout: 8))
    }
}
