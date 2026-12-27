import UIKit
import XCTest

// Exercise a continuous turn. Two press-and-drag calls would commit a
// selection between the outward sweep and the return.
final class SearchDragTests: XCTestCase {
    @MainActor
    func testTurnWithoutEditing() throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        let labels = ["Listen", "Saved", "Places", "Search"]
        let tabs = labels.map { app.buttons[$0].firstMatch }
        let keyboard = app.keyboards.firstMatch
        // End hold, reach Places, end dwell, reach Saved, lift (ms).
        #if DRAG_DWELL
        // Swap just the dwell at Places. Keep both moving intervals,
        // the initial hold and the final hold at Saved identical.
        let timings = [[300, 620, 720, 880, 1080], [300, 460, 660, 740, 840]]
        #else
        let timings = [[300, 620, 820, 980, 1180], [300, 460, 560, 640, 740]]
        #endif
        for (take, time) in timings.enumerated() {
            app.launch()
            XCTAssertTrue(tabs[0].waitForExistence(timeout: 5))
            XCTAssertTrue(tabs[0].isSelected)
            tabs[3].tap()
            Thread.sleep(forTimeInterval: 0.8)
            XCTAssertFalse(keyboard.exists)
            XCTAssertTrue(app.navigationBars.buttons["Search"].firstMatch.isHittable)
            let points = tabs.prefix(3).map {
                $0.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).screenPoint
            }
            let path = try XCTUnwrap(XCPointerEventPath(forTouchAt: points[0], offset: 0))
            for (index, ms) in zip([0, 2, 2, 1], time) {
                path.move(to: points[index], atOffset: Double(ms) / 1000)
            }
            path.liftUp(atOffset: Double(time[4]) / 1000)
            let record = try XCTUnwrap(XCSynthesizedEventRecord(name: "Search turn", interfaceOrientation: 1))
            record.add(path)
            let finished = expectation(description: "Touch ended")
            let request = sendSearchDrag(record) { success, error in
                XCTAssertTrue(success)
                XCTAssertNil(error)
                finished.fulfill()
            }
            XCTAssertNotNil(request)
            wait(for: [finished], timeout: 10)
            Thread.sleep(forTimeInterval: 0.8)
            let selected = tabs.indices.filter { tabs[$0].isSelected }
            let editing = app.searchFields.firstMatch.exists
            let typing = keyboard.exists
            let payload: [String: Any] = [
                "take": take + 1, "points": points.map { [$0.x, $0.y] },
                "ms": time, "selected": selected.map { labels[$0] },
                "keyboard": typing, "field": editing,
            ]
            let json = try JSONSerialization.data(withJSONObject: payload, options: .sortedKeys)
            print("Search turn " + String(decoding: json, as: UTF8.self))
            XCTAssertEqual(selected, [1])
            XCTAssertFalse(editing)
            XCTAssertFalse(typing)
        }
    }
}
