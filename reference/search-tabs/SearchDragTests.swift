import UIKit
import XCTest

// Exercise a continuous turn. Two press-and-drag calls would commit a
// selection between the outward sweep and the return.
final class SearchDragTests: XCTestCase {
    #if PAIRED
    @MainActor func testWeb() throws { try runTurns(web: true, dwell: false) }
    @MainActor func testNative() throws { try runTurns(web: false, dwell: false) }
    @MainActor func testWebDwell() throws { try runTurns(web: true, dwell: true) }
    @MainActor func testNativeDwell() throws { try runTurns(web: false, dwell: true) }
    @MainActor func testWebTaps() throws { try runTurns(web: true, taps: true) }
    @MainActor func testNativeTaps() throws { try runTurns(web: false, taps: true) }
    @MainActor func testNativeRepeat() throws { try runTurns(web: false, taps: true) }
    @MainActor func testWebRepeat() throws { try runTurns(web: true, taps: true) }
    #else
    @MainActor func testTurnWithoutEditing() throws {
        #if DRAG_DWELL
        try runTurns(web: false, dwell: true)
        #else
        try runTurns(web: false, dwell: false)
        #endif
    }
    #endif

    @MainActor
    private func runTurns(web: Bool, dwell: Bool = false, taps: Bool = false) throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        if web { app.launchArguments.append("-web") }
        let labels = web ? ["Guide", "Route", "Saved", "Search"] : ["Listen", "Saved", "Places", "Search"]
        let tabs = labels.map { app.buttons[$0].firstMatch }
        let keyboard = app.keyboards.firstMatch
        // End hold, reach Places, end dwell, reach Saved, lift (ms).
        // Swap just the dwell at Places. Keep both moving intervals,
        // the initial hold and the final hold at Saved identical.
        let timings = dwell
            ? [[300, 620, 720, 880, 1080], [300, 460, 660, 740, 840]]
            : [[300, 620, 820, 980, 1180], [300, 460, 560, 640, 740]]
        for (take, time) in timings.enumerated() {
            app.launch()
            let points: [CGPoint]
            if web {
                let page = app.webViews.firstMatch
                let search = page.buttons["Search"].firstMatch
                XCTAssertTrue(search.waitForExistence(timeout: 20))
                Thread.sleep(forTimeInterval: 0.8)
                search.tap()
                XCTAssertTrue(page.buttons["Back to tabs"].firstMatch.waitForExistence(timeout: 10))
                Thread.sleep(forTimeInterval: 1)
                XCTAssertFalse(keyboard.exists)
                // Use identical physical points on both bars, including the
                // small differences between native and Web slot centers.
                points = [303.75, 383.5, 465.25].map { CGPoint(x: $0, y: 54) }
            } else {
                XCTAssertTrue(tabs[0].waitForExistence(timeout: 5))
                XCTAssertTrue(tabs[0].isSelected)
                tabs[3].tap()
                Thread.sleep(forTimeInterval: 0.8)
                XCTAssertFalse(keyboard.exists)
                XCTAssertTrue(app.navigationBars.buttons["Search"].firstMatch.isHittable)
                points = tabs.prefix(3).map {
                    $0.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).screenPoint
                }
            }
            if taps {
                // Use the same screen point even when the two slot centers differ.
                let target = app.coordinate(withNormalizedOffset: .zero)
                    .withOffset(CGVector(dx: 303.75, dy: 54))
                if take == 0 { target.tap() } else { target.press(forDuration: 0.3) }
                Thread.sleep(forTimeInterval: 1.2)
                XCTAssertFalse(keyboard.exists)
                XCTAssertFalse(app.searchFields.firstMatch.exists)
                if web {
                    let page = app.webViews.firstMatch
                    XCTAssertFalse(page.textFields["Find places"].firstMatch.exists)
                    XCTAssertTrue(page.buttons["Search"].firstMatch.isHittable)
                    // The Guide panel and the page receipt independently identify the selected tab.
                    XCTAssertTrue(page.staticTexts["A walk along the water"].firstMatch.exists)
                    print("Web tap", take + 1)
                } else {
                    XCTAssertEqual(tabs.indices.filter { tabs[$0].isSelected }, [0])
                    print("Native tap", take + 1)
                }
                continue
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
            if web {
                Thread.sleep(forTimeInterval: 1.2)
                XCTAssertFalse(keyboard.exists)
                XCTAssertTrue(app.webViews.firstMatch.buttons["Search"].firstMatch.isHittable)
                // The page observer independently reports the selected slot.
                print("Web turn", take + 1, time)
                continue
            }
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
