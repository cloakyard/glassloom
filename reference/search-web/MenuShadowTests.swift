import XCTest

final class MenuShadowTests: XCTestCase {
    @MainActor
    func testCommandSelection() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        func control(_ label: String) -> XCUIElement {
            web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
        }
        let lake = control("Lake")
        XCTAssertTrue(control("Closed").waitForExistence(timeout: 20), app.debugDescription)
        var measurements = [String: [String: CGFloat]]()
        var misses: [String] = []
        #if MENU_REPEAT
        let documents = Array(repeating: "Document", count: 6)
        #else
        let documents = ["Document"]
        #endif
        for name in documents + ["Closed", "Previous"] {
            let trigger = control(name)
            if name == "Previous" && !trigger.exists { continue }
            XCTAssertTrue(trigger.isHittable)
            trigger.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
            // Wait for the touch reveal to expose the label before tapping.
            Thread.sleep(forTimeInterval: 0.7)
            if name == "Previous" && !lake.exists {
                measurements[name] = [:]
                continue
            }
            guard lake.waitForExistence(timeout: 4) else {
                misses.append(name + " opening")
                continue
            }
            XCTAssertTrue(lake.isHittable)
            let row = lake.frame
            XCTAssertGreaterThanOrEqual(row.height, 44)
            measurements[name] = ["height": row.height, "width": row.width]
            lake.tap()
            XCTAssertTrue(lake.waitForNonExistence(timeout: 4))
            trigger.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
            guard lake.waitForExistence(timeout: 4) else {
                misses.append(name + " reopening")
                continue
            }
            Thread.sleep(forTimeInterval: 0.7)
            let outside = web.coordinate(withNormalizedOffset: CGVector(dx: 0.85, dy: 0.86))
            XCTAssertFalse(lake.frame.contains(outside.screenPoint))
            outside.tap()
            XCTAssertTrue(lake.waitForNonExistence(timeout: 4))
            XCTAssertTrue(trigger.isHittable)
        }
        let json = try JSONSerialization.data(withJSONObject: measurements, options: .sortedKeys)
        print("Menu rows", String(decoding: json, as: UTF8.self))
        XCTAssertEqual(misses, [])
    }
}
