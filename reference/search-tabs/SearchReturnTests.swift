import XCTest

// Use two separate contacts. Calling tap() twice would wait for the animation
// to settle between them and never exercise a returning Search bar.
final class SearchReturnTests: XCTestCase {
    @MainActor func testNativeReturn() throws { try replay(web: false) }
    @MainActor func testWebReturn() throws { try replay(web: true) }

    @MainActor
    private func replay(web: Bool) throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        if web { app.launchArguments.append("-web") }
        let page = app.webViews.firstMatch
        let tab = web ? page.buttons["Search"].firstMatch : app.buttons["Search"].firstMatch
        let edit = web ? page.descendants(matching: .any).matching(NSPredicate(
            format: "label == %@ AND elementType IN %@", "Find places",
            [XCUIElement.ElementType.searchField.rawValue, XCUIElement.ElementType.textField.rawValue]
        )).firstMatch : app.navigationBars.buttons["Search"].firstMatch
        let keyboard = app.keyboards.firstMatch
        app.launch()
        XCTAssertTrue(tab.waitForExistence(timeout: 20))
        XCTAssertEqual(app.frame.width, 820)
        XCTAssertEqual(app.frame.height, 1180)
        Thread.sleep(forTimeInterval: 0.8)
        tab.tap()
        // Cross the original Search slot, the first tab, the old field
        // center and the final magnifier. A late press is a positive control.
        for (x, delay) in [(531.5,0), (303.75,0), (670,0), (788,0),
                           (531.5,65), (303.75,65), (670,65), (788,65),
                           (303.75,600), (788,600)] {
            if !keyboard.exists {
                if !edit.exists {
                    XCTAssertTrue(tab.isHittable)
                    tab.tap()
                }
                Thread.sleep(forTimeInterval: 0.8)
                XCTAssertTrue(edit.isHittable)
                edit.tap()
                XCTAssertTrue(keyboard.waitForExistence(timeout: 5))
            }
            let tip = app.buttons["Continue"].firstMatch
            if tip.exists { tip.tap() }
            Thread.sleep(forTimeInterval: 0.8)
            XCTAssertTrue(keyboard.exists)
            func tap(_ point: CGPoint) throws {
                let record = try XCTUnwrap(XCSynthesizedEventRecord(name: "Search return", interfaceOrientation: 1))
                let touch = try XCTUnwrap(XCPointerEventPath(forTouchAt: point, offset: 0))
                touch.liftUp(atOffset: 0.065)
                record.add(touch)
                let finished = expectation(description: "Tap ended")
                let request = sendSearchDrag(record) { success, error in
                    XCTAssertTrue(success)
                    XCTAssertNil(error)
                    finished.fulfill()
                }
                XCTAssertNotNil(request)
                wait(for: [finished], timeout: 10)
            }
            // XCUI serializes touch requests. Read actual gaps from
            // ReturnProbe, including the time spent waiting for completion.
            try tap(CGPoint(x: 246, y: 540))
            Thread.sleep(forTimeInterval: Double(delay) / 1000)
            try tap(CGPoint(x: x, y: 54))
            Thread.sleep(forTimeInterval: 1)
            let typing = keyboard.exists
            let selected = !typing && (web ? page.buttons["Back to tabs"].firstMatch.exists : edit.exists)
            let listen = app.buttons["Listen"].firstMatch
            let first = web ? page.staticTexts["North Pier"].firstMatch.exists : listen.exists && listen.isSelected
            let row: [String: Any] = ["x": x, "pauseMs": delay, "keyboard": typing, "selected": selected, "first": first]
            let json = try JSONSerialization.data(withJSONObject: row, options: .sortedKeys)
            print("Return probe " + String(decoding: json, as: UTF8.self))
        }
    }
}
