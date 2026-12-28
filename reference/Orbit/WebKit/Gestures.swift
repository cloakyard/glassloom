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
        XCTAssertTrue(range.waitForExistence(timeout: 8))
        let initial = range.value as? String
        let origin = range.coordinate(withNormalizedOffset: CGVector(dx: 0.04, dy: 0.5))
        let end = range.coordinate(withNormalizedOffset: CGVector(dx: 0.68, dy: 0.5))
        origin.press(forDuration: 0.45, thenDragTo: end, withVelocity: 180, thenHoldForDuration: 0.35)
        record("SwiftUISeek")
        XCTAssertNotEqual(range.value as? String, initial)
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
        record("SwiftUILightQueue")
        app.buttons["Favorites"].firstMatch.tap()
        record("SwiftUILightSaved")
        XCTAssertTrue(app.staticTexts["Favorites"].firstMatch.exists)
        app.buttons["Playing"].firstMatch.tap()
        menu.tap()
        record("SwiftUILightMenu")
        let clear = app.descendants(matching: .any)["Clear"].firstMatch
        XCTAssertTrue(clear.waitForExistence(timeout: 8))
        clear.tap()
        record("SwiftUILightClear")
        app.buttons["Switch appearance"].firstMatch.tap()
        record("SwiftUIDarkClear")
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

    // Save native controls before the separate, potentially slow WebKit run.
    func testNativeSystemControls() {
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
        let playing = app.segmentedControls.buttons["Playing"].firstMatch
        let saved = app.segmentedControls.buttons["Favorites"].firstMatch
        // Inspect the system's own tracking, including whether the segment
        // under the finger is selected during the drag or only at release.
        let start = playing.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        let stop = saved.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        // Keep the remaining captures when one gesture misses its endpoint.
        continueAfterFailure = true
        start.press(forDuration: 0.45, thenDragTo: stop, withVelocity: 135, thenHoldForDuration: 0.5)
        record("PickerForward")
        XCTAssertTrue(saved.isSelected)
        stop.press(forDuration: 0.45, thenDragTo: start, withVelocity: 135, thenHoldForDuration: 0.5)
        record("PickerReturn")
        XCTAssertTrue(playing.isSelected)
        queue.tap()
        record("PickerTapped")
        toggle.tap()
        record("RepeatEnabled")
        let end = volume.coordinate(withNormalizedOffset: CGVector(dx: 0.78, dy: 0.5))
        volume.coordinate(withNormalizedOffset: CGVector(dx: 0.25, dy: 0.5))
            .press(forDuration: 0.45, thenDragTo: end, withVelocity: 180, thenHoldForDuration: 0.35)
        record("ControlsChanged")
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
        // Drag both ways across the thumb. A toggle can treat a short
        // stationary press differently from a horizontal contact.
        let left = toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.23, dy: 0.5))
        let right = toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.77, dy: 0.5))
        left.press(forDuration: 0.35, thenDragTo: right, withVelocity: 55, thenHoldForDuration: 0.45)
        record("RepeatForward")
        XCTAssertEqual(toggle.value as? String, "1")
        right.press(forDuration: 0.35, thenDragTo: left, withVelocity: 55, thenHoldForDuration: 0.45)
        record("RepeatReturn")
        XCTAssertEqual(toggle.value as? String, "0")
    }
    #endif

    func testOrbit() {
        orbit(readArtwork: true)
    }

    // Run the same gestures in a fresh process. Keep the WebGL panel
    // probe in place to isolate the cost of reading the source canvas.
    func testOrbitWithoutArtworkReadback() {
        orbit(readArtwork: false)
    }

    // Isolate a small initial allocation from retrying after WebGL has
    // already lost a larger frame. Keep both readbacks and every gesture.
    func testOrbitSingleScale() {
        orbit(readArtwork: true, singleScale: true)
    }

    func testOrbitMemoryRecovery() {
        orbit(readArtwork: true, fault: "Memory")
    }

    func testOrbitRejectedCopy() {
        orbit(readArtwork: true, fault: "RejectedCopy")
    }

    func testOrbitLostContext() {
        orbit(readArtwork: true, fault: "LostContext")
    }

    private func orbit(readArtwork: Bool, singleScale: Bool = false, fault: String? = nil) {
        continueAfterFailure = false
        let app = XCUIApplication()
        if !readArtwork { app.launchArguments.append("-skipArtworkReadback") }
        if singleScale { app.launchArguments.append("-singleScale") }
        if let fault { app.launchArguments.append("-" + fault) }
        let prefix = fault ?? (singleScale ? "Single" : (readArtwork ? "Orbit" : "Panel"))
        XCUIDevice.shared.orientation = .portrait
        defer { XCUIDevice.shared.orientation = .portrait }
        app.launch()
        func lookup(_ label: String) -> XCUIElement {
            app.webViews.firstMatch.descendants(matching: .any)
                .matching(NSPredicate(format: "label == %@", label)).firstMatch
        }
        func control(_ label: String) -> XCUIElement {
            let item = lookup(label)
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
            // During WebKit's first layout the 44 pt button can already
            // report hittable at 18 pt under a temporary page scale.
            // Wait for two matching full-size frames before aiming a tap.
            // Include first discovery in the layout wait. A cold WebKit
            // process may still be building its accessibility tree at 15 s.
            let button = lookup("Glass settings")
            let web = app.webViews.firstMatch
            var previous: CGRect?
            let settled = NSPredicate { _, _ in
                guard button.exists else {
                    previous = nil
                    return false
                }
                let viewport = web.frame
                let frame = button.frame
                guard (viewport.width > viewport.height) == (phase == "landscape"),
                      viewport.contains(frame), min(frame.width, frame.height) >= 43.5 else {
                    previous = nil
                    return false
                }
                defer { previous = frame }
                return frame == previous && button.isHittable
            }
            // On a cold hosted simulator a single XCUIElement diagnostic
            // snapshot can take 14 s. The closure already owns the query.
            wait(for: [XCTNSPredicateExpectation(predicate: settled, object: nil)], timeout: 45)
            let ready = XCTDarwinNotificationExpectation(notificationName: "org.cloakyard.glass.menu.\(phase)")
            button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
            wait(for: [ready], timeout: 45)
            center(finish).tap()
        }
        choose("Frosted", in: "portrait")
        record(prefix + "Frosted")
        let range = control("Playback position")
        drag(range.coordinate(withNormalizedOffset: CGVector(dx: 0.04, dy: 0.5)),
             range.coordinate(withNormalizedOffset: CGVector(dx: 0.68, dy: 0.5)))
        drag(center("Playing"), center("Queue"))
        center("Show now playing").tap()
        center("Use light appearance").tap()
        XCUIDevice.shared.orientation = .landscapeLeft
        choose("Clear", in: "landscape")
        record(prefix + "Clear")
        center("Favorite").tap()
        // This toggle keeps its accessible name. replay.py verifies the
        // pressed state after WebKit has saved the final settling frames.
        Thread.sleep(forTimeInterval: 2)
    }
}
