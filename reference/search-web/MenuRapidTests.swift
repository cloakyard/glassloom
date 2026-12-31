import XCTest

final class MenuRapidTests: XCTestCase {
    @MainActor
    func testRapidReopen() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        func control(_ label: String) -> XCUIElement {
            web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
        }
        XCTAssertTrue(control("Closed").waitForExistence(timeout: 20))
        let origin = web.coordinate(withNormalizedOffset: .zero)
        let outside = web.coordinate(withNormalizedOffset: CGVector(dx: 0.85, dy: 0.86))
        var measurements = [String: [String: CGFloat]]()
        for name in ["Document", "Closed"] {
            let button = control(name).frame
            // Keep the contact at the same physical point whether the
            // menu is still visible or the trigger has already returned.
            let point = origin.withOffset(CGVector(dx: button.midX, dy: button.midY))
            let lake = point.withOffset(CGVector(dx: 0, dy: 46))
            measurements[name] = ["x": button.midX, "y": button.midY]
            #if MENU_LOAD || MENU_CONSECUTIVE
            for _ in 0..<4 {
                point.press(forDuration: 0.55, thenDragTo: lake, withVelocity: 140, thenHoldForDuration: 0.35)
                Thread.sleep(forTimeInterval: 0.5)
                // Back-to-back XCTest drags can lose pointerup even on a
                // plain button. Keep that sequence separately reproducible.
                #if MENU_LOAD
                outside.tap()
                #endif
            }
            #else
            #if MENU_ACTIONS
            let pairs = 6
            #else
            #if MENU_RELEASE
            // Exercise the same host after an outside dismissal, including
            // the short return window observed in the touch-action study.
            for _ in 0..<8 {
                point.tap()
                outside.tap()
            }
            #endif
            let pairs = 3
            for _ in 0..<2 {
                point.tap()
                Thread.sleep(forTimeInterval: 0.5)
                lake.tap()
                point.tap()
                outside.tap()
            }
            #endif
            for _ in 0..<pairs {
                point.tap()
                Thread.sleep(forTimeInterval: 0.5)
                // Coast lies over the opener. Record which control
                // actually receives the second touch.
                point.doubleTap()
                Thread.sleep(forTimeInterval: 0.5)
                outside.tap()
            }
            #if !MENU_ACTIONS
            point.press(forDuration: 0.55, thenDragTo: lake, withVelocity: 140, thenHoldForDuration: 0.35)
            Thread.sleep(forTimeInterval: 0.5)
            outside.tap()
            #endif
            #endif
        }
        let json = try JSONSerialization.data(withJSONObject: measurements, options: .sortedKeys)
        print("Menu rows", String(decoding: json, as: UTF8.self))
    }
}
