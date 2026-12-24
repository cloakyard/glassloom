import XCTest

final class Gestures: XCTestCase {
    private func record(_ name: String) {
        Thread.sleep(forTimeInterval: 0.6)
        let image = XCTAttachment(data: XCUIScreen.main.screenshot().pngRepresentation,
                                  uniformTypeIdentifier: "public.png")
        image.name = name
        image.lifetime = .keepAlways
        add(image)
    }

    // Run only on replay.py's disposable simulator. A delivered gesture
    // doesn't prove the OS accepted it. Inspect the movie and both stills.
    #if targetEnvironment(simulator)
    // A separate launch keeps the SwiftUI reference independent of
    // WebGL, the document observer and the Web player's verification.
    func testNativeOrbit() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launchArguments.append("-nativeOrbit")
        app.launch()
        defer { app.terminate() }
        let menu = app.descendants(matching: .any)["OrbitGlassMenu"].firstMatch
        XCTAssertTrue(menu.waitForExistence(timeout: 25))
        record("SwiftUIRegular")
        let range = app.sliders["Playback position"].firstMatch
        if range.exists {
            let origin = range.coordinate(withNormalizedOffset: CGVector(dx: 0.04, dy: 0.5))
            let end = range.coordinate(withNormalizedOffset: CGVector(dx: 0.68, dy: 0.5))
            origin.press(forDuration: 0.45, thenDragTo: end, withVelocity: 180, thenHoldForDuration: 0.35)
            record("SwiftUISeek")
        }
        menu.tap()
        record("SwiftUIMenu")
        let frosted = app.descendants(matching: .any)["Frosted"].firstMatch
        XCTAssertTrue(frosted.waitForExistence(timeout: 8))
        frosted.tap()
        let favorite = app.buttons["Add favorite"].firstMatch
        XCTAssertTrue(favorite.waitForExistence(timeout: 8))
        favorite.tap()
        XCTAssertTrue(app.buttons["Remove favorite"].firstMatch.waitForExistence(timeout: 8))
        record("SwiftUIFavorite")
        // iPad puts these destinations above the player. Use their real
        // accessibility frames instead of assuming a bottom tab bar.
        let queue = app.buttons["Queue"].firstMatch
        XCTAssertTrue(queue.waitForExistence(timeout: 8))
        queue.tap()
        record("SwiftUIQueue")
        app.buttons["Switch appearance"].firstMatch.tap()
        app.buttons["Favorites"].firstMatch.tap()
        record("SwiftUILightSaved")
        XCTAssertTrue(app.staticTexts["Favorites"].firstMatch.exists)
    }

    func testEdgePull() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        app.launchArguments.append("-opticsChart")
        app.launch()
        defer {
            XCUIDevice.shared.press(.home)
            app.terminate()
        }
        guard app.descendants(matching: .any)["OpticsChart"].waitForExistence(timeout: 15)
        else { return XCTFail("Missing optical reference") }
        record("BeforePull")
        let top = app.coordinate(withNormalizedOffset: CGVector(dx: 0.22, dy: 0))
            .withOffset(CGVector(dx: 0, dy: 1))
        let bottom = app.coordinate(withNormalizedOffset: CGVector(dx: 0.22, dy: 0.78))
        top.press(forDuration: 0.08, thenDragTo: bottom, withVelocity: 96, thenHoldForDuration: 0.6)
        record("AfterPull")
    }

    func testSystemControls() {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launchArguments.append("-controlChart")
        app.launch()
        defer { app.terminate() }
        let appearance = app.buttons["ChartAppearance"].firstMatch
        XCTAssertTrue(appearance.waitForExistence(timeout: 25))
        let toggle = app.switches["ChartRepeat"].firstMatch
        let volume = app.sliders["ChartVolume"].firstMatch
        let queue = app.segmentedControls.buttons["Queue"].firstMatch
        let initial = volume.value as? String
        XCTAssertNotNil(initial)
        record("ControlsLight")
        queue.tap()
        toggle.tap()
        let end = volume.coordinate(withNormalizedOffset: CGVector(dx: 0.78, dy: 0.5))
        volume.coordinate(withNormalizedOffset: CGVector(dx: 0.25, dy: 0.5))
            .press(forDuration: 0.45, thenDragTo: end, withVelocity: 180, thenHoldForDuration: 0.35)
        record("ControlsChanged")
        // Keep the dark and reset references even if an earlier input
        // missed. Still fail the test for each incorrect state.
        continueAfterFailure = true
        XCTAssertTrue(queue.isSelected)
        XCTAssertEqual(toggle.value as? String, "1")
        XCTAssertNotEqual(volume.value as? String, initial)
        appearance.tap()
        record("ControlsDark")
        let reset = app.buttons["ChartReset"].firstMatch
        reset.press(forDuration: 0.4)
        record("ControlsReset")
        XCTAssertEqual(toggle.value as? String, "0")
        XCTAssertEqual(volume.value as? String, initial)
        XCTAssertTrue(app.segmentedControls.buttons["Playing"].firstMatch.isSelected)
    }
    #endif

    func testOrbit() {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        defer { XCUIDevice.shared.orientation = .portrait }
        app.launch()
        func control(_ label: String) -> XCUIElement {
            let item = app.webViews.firstMatch.descendants(matching: .any)
                .matching(NSPredicate(format: "label == %@", label)).firstMatch
            XCTAssertTrue(item.waitForExistence(timeout: 15), label)
            return item
        }
        func center(_ label: String) -> XCUICoordinate {
            control(label).coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        }
        func drag(_ from: XCUICoordinate, _ to: XCUICoordinate) {
            from.press(forDuration: 0.45, thenDragTo: to, withVelocity: 180, thenHoldForDuration: 0.35)
        }
        func choose(_ finish: String, in phase: String) {
            let ready = XCTDarwinNotificationExpectation(notificationName: "org.cloakyard.glass.menu.\(phase)")
            center("Glass settings").tap()
            wait(for: [ready], timeout: 45)
            center(finish).tap()
        }
        choose("Frosted", in: "portrait")
        record("OrbitFrosted")
        let range = control("Playback position")
        drag(range.coordinate(withNormalizedOffset: CGVector(dx: 0.04, dy: 0.5)),
             range.coordinate(withNormalizedOffset: CGVector(dx: 0.68, dy: 0.5)))
        drag(center("Playing"), center("Queue"))
        center("Show now playing").tap()
        center("Use light appearance").tap()
        XCUIDevice.shared.orientation = .landscapeLeft
        choose("Clear", in: "landscape")
        record("OrbitClear")
        center("Favorite").tap()
        // This toggle keeps its accessible name. replay.py verifies the
        // pressed state after WebKit has saved the final settling frames.
        Thread.sleep(forTimeInterval: 2)
    }
}
