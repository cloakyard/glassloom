import XCTest

final class MenuPairTests: XCTestCase {
    @MainActor
    func testMenuPair() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        func rect(_ r: CGRect) -> [CGFloat] { [r.minX, r.minY, r.width, r.height] }
        for bottom in [false, true] {
            for mirrored in [false, true] {
                app.launchArguments = (bottom ? ["-bottom"] : []) + (mirrored ? ["-mirror"] : [])
                app.launch()
                let edit = app.buttons["pair-Edit"]
                let view = app.buttons["pair-View"]
                XCTAssertTrue(edit.waitForExistence(timeout: 15))
                let first = edit.frame, next = view.frame
                let target = app.coordinate(withNormalizedOffset: .zero)
                    .withOffset(CGVector(dx: next.midX, dy: next.midY))
                edit.tap()
                let row = app.descendants(matching: .any).matching(
                    NSPredicate(format: "label == %@", "Apply Edit")).firstMatch
                XCTAssertTrue(row.waitForExistence(timeout: 4))
                Thread.sleep(forTimeInterval: 0.65)
                let bounds = row.frame
                target.tap()
                Thread.sleep(forTimeInterval: 0.7)
                let result = app.staticTexts["result"]
                let sample: [String: Any] = [
                    "bottom": bottom, "mirrored": mirrored, "viewport": rect(app.frame),
                    "edit": rect(first), "view": rect(next), "row": rect(bounds),
                    "action": result.exists ? result.label : "obscured",
                    "editOpen": row.exists,
                    "viewOpen": app.descendants(matching: .any).matching(
                        NSPredicate(format: "label == %@", "Apply View")).firstMatch.exists
                ]
                let data = try JSONSerialization.data(withJSONObject: sample, options: .sortedKeys)
                print("MENU_PAIR " + String(decoding: data, as: UTF8.self))
                app.terminate()
            }
        }
    }
}
