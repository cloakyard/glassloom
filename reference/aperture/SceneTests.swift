import UIKit
import XCTest

// One continuous drag with a pause over the far scene and a reversal.
// Web and SwiftUI receive the same absolute points on the same simulator.
final class SceneTests: XCTestCase {
    @MainActor func testNative() throws { try turn(web: false) }
    @MainActor func testWeb() throws { try turn(web: true) }

    @MainActor func testPrevious() throws { try turn(web: true, previous: true) }

    @MainActor private func turn(web: Bool, previous: Bool = false) throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launchArguments = web ? ["-web"] : ["-rows"]
        if previous { app.launchArguments.append("-previous") }
        app.launch()
        let tablet = app.frame.width == 820
        XCTAssertTrue(tablet || app.frame.width == 402)
        let root: XCUIElement = web ? app.webViews.firstMatch : app
        XCTAssertTrue(root.buttons["Whitewater"].firstMatch.waitForExistence(timeout: 12), root.debugDescription)
        if web { XCTAssertTrue(root.staticTexts["Scene glass ready"].waitForExistence(timeout: 25)) }
        Thread.sleep(forTimeInterval: 1.0)
        let tabs = ["Whitewater", "Blue hour", "Spectrum"].map { root.buttons[$0].firstMatch }
        for tab in tabs { print("Scene tab", tab.label, tab.frame, tab.isSelected) }
        // A stationary contact at y=32 can start iPad window management.
        let y: CGFloat = tablet ? 46 : 822
        let xs: [CGFloat] = tablet ? [302,416,524] : [110,201,292]
        let points = xs.map { CGPoint(x:$0, y:y) }
        let path = try XCTUnwrap(XCPointerEventPath(forTouchAt: points[0], offset: 0))
        for (i, ms) in [(0,300), (2,620), (2,820), (1,980)] {
            path.move(to: points[i], atOffset: Double(ms)/1000)
        }
        path.liftUp(atOffset: 1.18)
        let record = try XCTUnwrap(XCSynthesizedEventRecord(name:"Scene turn", interfaceOrientation:1))
        record.add(path)
        let finished = expectation(description:"Scene drag ended")
        let request = sendSearchDrag(record) { success, error in
            XCTAssertTrue(success)
            XCTAssertNil(error)
            finished.fulfill()
        }
        XCTAssertNotNil(request)
        wait(for:[finished], timeout:10)
        Thread.sleep(forTimeInterval: 1.2)
        for tab in tabs { print("After turn", tab.label, tab.frame, tab.isSelected) }
        XCTAssertEqual(tabs.filter { $0.isSelected }.map { $0.label }, ["Blue hour"])
    }
}
