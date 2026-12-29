import XCTest

final class SwipeSpeedTests: XCTestCase {
    @MainActor
    func testRow() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        #if SPEED_SUITE
        for layout in ["single", "wide", "paired"] {
            exercise(layout)
        }
        #elseif WIDE_ACTION
        exercise("wide")
        #elseif TWO_ACTIONS
        exercise("paired")
        #else
        exercise("single")
        #endif
    }

    @MainActor
    private func exercise(_ layout: String) {
        let app = XCUIApplication()
        #if SPEED_SUITE
        app.launchEnvironment["SWIPE_LAYOUT"] = layout
        #endif
        app.launch()
        #if SWIFTUI_LIST
        let row = app.staticTexts["Message"].firstMatch
        #else
        let row = app.webViews.firstMatch.buttons["Message"].firstMatch
        #endif
        XCTAssertTrue(row.waitForExistence(timeout: 15))
        let start = app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: 206, dy: row.frame.midY))
        let distances: [Int]
        switch layout {
        case "wide": distances = [-74, 71, -117, 111, -170, 158]
        case "paired": distances = [-61, 57, -142, 128]
        default: distances = [-43, 47, -91, 87, -153, 135]
        }
        var trials: [(XCUIGestureVelocity, Double, [Int])] = []
        if layout == "paired" {
            trials.append((.slow, 0.45, [-61, 57, -179, 179, -84, -75, 133]))
        }
        for speed in [XCUIGestureVelocity.slow, .default, .fast] {
            trials.append((speed, 0, distances))
        }
        for (speed, hold, travel) in trials {
            for dx in travel {
                start.press(forDuration: 0.12, thenDragTo: start.withOffset(CGVector(dx: dx, dy: 0)),
                            withVelocity: speed, thenHoldForDuration: hold)
                Thread.sleep(forTimeInterval: 1)
            }
        }
        #if SPEED_SUITE
        app.terminate()
        #endif
    }
}
