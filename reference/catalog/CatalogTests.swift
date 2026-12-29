// Exercise native controls through actual XCTest events. The app supplies
// visible binding summaries, never programmatic taps or fabricated gestures.
import XCTest
import UIKit

final class CatalogTests: XCTestCase {
    private func launch(_ page: String, test: String = #function, omitToolbar: Bool = false) -> XCUIApplication {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["CATALOG_PAGE"] = page
        if omitToolbar { app.launchEnvironment["CATALOG_OMIT_TOOLBAR"] = "1" }
        app.launchEnvironment["CATALOG_TEST_CASE"] = String(test.prefix { $0 != "(" })
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        return app
    }

    private func require(_ element: XCUIElement, file: StaticString = #filePath, line: UInt = #line) {
        if element.exists { return }
        XCTAssertTrue(element.waitForExistence(timeout: 6), "Missing \(element)", file: file, line: line)
    }

    func testUnsupportedPaste() {
        let app = launch("unsupportedPaste")
        let paste = app.buttons["paste-route"].firstMatch
        require(paste)
        require(app.staticTexts["Pastes 0, saves 0"])
        print("Unsupported paste AX enabled=\(paste.isEnabled), frame=\(paste.frame)")
        XCTAssertGreaterThan(paste.frame.width, 0)
        XCTAssertGreaterThan(paste.frame.height, 0)
        capture("Unsupported content")
        // Verify delivery directly. AX may report enabled even on a muted button.
        let point = app.coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: paste.frame.midX, dy: paste.frame.midY))
        point.tap()
        require(app.staticTexts["Pastes 0, saves 0"])
        point.press(forDuration: 0.6)
        require(app.staticTexts["Pastes 0, saves 0"])
        app.buttons["Save route"].tap()
        require(app.staticTexts["Pastes 0, saves 1"])
        capture("After unsupported contacts")
    }

    func testAcceptedPaste() {
        let app = launch("acceptedPaste")
        let paste = app.buttons["paste-route"].firstMatch
        require(paste)
        require(app.staticTexts["Pastes 0, matches 0"])
        XCTAssertTrue(paste.isHittable)
        print("Supported paste AX enabled=\(paste.isEnabled), frame=\(paste.frame)")
        capture("Text ready")
        paste.tap()
        require(app.staticTexts["Pastes 1, matches 1"])
        capture("First delivery")
        // Read settled counts after an asynchronous provider has had time
        // to finish. A cancelled drag must not deliver a second value.
        let center = paste.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        center.press(forDuration: 0.6, thenDragTo: center.withOffset(CGVector(dx: 0, dy: 182)),
                     withVelocity: 180, thenHoldForDuration: 0.2)
        Thread.sleep(forTimeInterval: 1)
        require(app.staticTexts["Pastes 1, matches 1"])
        capture("Released outside")
        // A long hold is a separate observation. Record whether it
        // delivered, rejecting multiple deliveries or mismatched text.
        paste.press(forDuration: 0.6)
        Thread.sleep(forTimeInterval: 1.5)
        let afterHold = app.staticTexts["Pastes 2, matches 2"].exists ? 2 : 1
        require(app.staticTexts["Pastes \(afterHold), matches \(afterHold)"])
        print("Paste deliveries after hold: \(afterHold)")
        capture("Held inside")
        paste.tap()
        let expected = afterHold + 1
        require(app.staticTexts["Pastes \(expected), matches \(expected)"])
        Thread.sleep(forTimeInterval: 1)
        require(app.staticTexts["Pastes \(expected), matches \(expected)"])
        print("Paste deliveries after repeat: \(expected)")
        capture("Repeated delivery")
    }

    func testGlassButton() {
        let app = launch("actions")
        let button = app.buttons["save"], disabled = app.buttons["disabled"]
        require(button)
        button.press(forDuration: 0.6)
        require(app.staticTexts["Saves 1"])
        let start = button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        start.press(forDuration: 0.6, thenDragTo: start.withOffset(CGVector(dx: 0, dy: 225)),
                    withVelocity: 180, thenHoldForDuration: 0.4)
        require(app.staticTexts["Saves 1"])
        button.tap()
        require(app.staticTexts["Saves 2"])
        button.doubleTap()
        require(app.staticTexts["Saves 4"])
        require(disabled)
        XCTAssertFalse(disabled.isEnabled)
        app.coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: disabled.frame.midX, dy: disabled.frame.midY)).tap()
        require(app.staticTexts["Saves 4"])
    }

    func testSearch() {
        let app = launch("search")
        let result = app.descendants(matching: .any)["link-Pine"].firstMatch
        let other = app.descendants(matching: .any)["link-Lagoon"].firstMatch
        require(result)
        require(other)
        let field = app.searchFields.firstMatch
        if !field.exists { app.buttons["Search"].firstMatch.tap() }
        require(field)
        field.tap()
        field.typeText("Pine")
        XCTAssertTrue(other.waitForNonExistence(timeout: 4))
        require(result)
    }

    func testNavigation() {
        let app = launch("search")
        let lagoon = app.descendants(matching: .any)["link-Lagoon"].firstMatch
        require(lagoon)
        lagoon.tap()
        require(app.staticTexts["15 m"])
        app.navigationBars.buttons.firstMatch.tap()
        require(lagoon)
    }

    func testRowActions() {
        let app = launch("list")
        let row = app.staticTexts["Lagoon"].firstMatch
        require(row)
        let saved = app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Saved'")).firstMatch
        require(saved)
        saved.tap()
        XCTAssertTrue(row.waitForNonExistence(timeout: 4))
        saved.tap()
        require(row)
        row.swipeLeft()
        let pin = app.buttons["Pin"].firstMatch
        require(pin)
        pin.tap()
        require(app.staticTexts["Pinned Lagoon"])
        require(row)
    }

    func testEditing() {
        let app = launch("writing")
        let fields = [app.textFields.firstMatch, app.secureTextFields.firstMatch, app.textViews.firstMatch]
        for (i, field) in fields.enumerated() {
            require(field)
            field.tap()
            field.typeText("a")
            require(app.staticTexts[["Lengths 1, 0, 0", "Lengths 1, 1, 0", "Lengths 1, 1, 1"][i]])
        }
    }

    func testValues() {
        let app = launch("values")
        let far = app.segmentedControls.buttons["Far"].firstMatch
        require(far)
        far.tap()
        XCTAssertTrue(far.isSelected)
        require(app.staticTexts["Range 2, stops 3, alerts 1"])
        let stepper = app.steppers.firstMatch
        func point(_ action: String) -> XCUICoordinate {
            let frame = stepper.buttons[action].frame
            return app.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: frame.midX, dy: frame.midY))
        }
        let plus = point("Increment"), minus = point("Decrement")
        plus.tap()
        require(app.staticTexts["Range 2, stops 4, alerts 1"])
        // A Form exposes the whole labelled row as a switch as well as the
        // actual track. A tap at the row centre lands outside the track.
        let row = app.switches["Depth alerts"].firstMatch
        let track = row.descendants(matching: .switch).firstMatch
        require(track)
        XCTAssertLessThan(track.frame.width, row.frame.width)
        XCTAssertEqual(track.value as? String, "1")
        track.tap()
        require(app.staticTexts["Range 2, stops 4, alerts 0"])
        XCTAssertEqual(track.value as? String, "0")
        // A single decrement cannot reach the lower bound from four.
        minus.press(forDuration: 3.2)
        require(app.staticTexts["Range 2, stops 0, alerts 0"])
        minus.tap()
        require(app.staticTexts["Range 2, stops 0, alerts 0"])
        plus.press(forDuration: 3.2)
        require(app.staticTexts["Range 2, stops 5, alerts 0"])
        plus.tap()
        require(app.staticTexts["Range 2, stops 5, alerts 0"])
        capture("Stepper at upper limit")
    }

    func testScrollTracking() throws { try track(sweep: false) }
    func testScrollTiming() throws { try track(sweep: true) }

    private func track(sweep: Bool, test: String = #function) throws {
        let app = launch("tracking", test: test)
        let bindings = app.staticTexts["bindings"], transitions = app.staticTexts["transitions"]
        let title = app.staticTexts["Route controls"]
        for label in [bindings, transitions, title] { require(label) }
        let original = "Alerts 0, range 1, level 50"
        XCTAssertEqual(bindings.label, original)
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let top = title.frame.midY
        var controls: [(String, XCUIElement, CGFloat, CGFloat, String)] = [
            ("Toggle", app.switches.firstMatch, 0.25, 0.75, "Alerts 1, range 1, level 50"),
            ("Picker", app.segmentedControls.firstMatch, 0.5, 5.0/6, "Alerts 0, range 2, level 50"),
            ("Slider", app.sliders.firstMatch, 0.5, 0.93, "Alerts 0, range 1, level 100"),
        ]
        if sweep {
            controls.insert(contentsOf: Array(controls.prefix(2)), at: 2)
            controls.append(("SliderTrack", app.sliders.firstMatch, 0.75, 0.5, "Alerts 0, range 1, level 75"))
        }
        for (index, item) in controls.enumerated() {
            let (name, control, from, to, changed) = item
            require(control)
            XCTAssertTrue(control.isHittable)
            let frame = control.frame
            func point(_ fraction: CGFloat) -> XCUICoordinate {
                origin.withOffset(CGVector(dx: frame.minX + frame.width * fraction, dy: frame.midY))
            }
            let start = point(from), end = point(to)
            func drag(_ phase: String, _ a: XCUICoordinate, _ b: XCUICoordinate, _ holdMs: Int) throws -> CGFloat {
                let before = bindings.label, counters = transitions.label
                a.press(forDuration: Double(holdMs) / 1000, thenDragTo: b,
                        withVelocity: 300, thenHoldForDuration: 0.55)
                let moved = top - title.frame.midY
                var row: [String: Any] = [
                    "control": name, "phase": phase, "holdMs": holdMs, "scrollPt": moved,
                    "frame": [frame.minX, frame.minY, frame.width, frame.height],
                    "from": [a.screenPoint.x, a.screenPoint.y], "to": [b.screenPoint.x, b.screenPoint.y],
                    "before": before, "after": bindings.label,
                    "initialCounts": counters, "finalCounts": transitions.label,
                ]
                if sweep {
                    let raw = try XCTUnwrap(transitions.value as? String)
                    let contact = try JSONDecoder().decode([String: Double].self, from: Data(raw.utf8))
                    row["contact"] = contact
                    XCTAssertEqual(try XCTUnwrap(contact["travelPt"]), 148, accuracy: 1)
                }
                let data = try JSONSerialization.data(withJSONObject: row, options: [.sortedKeys])
                print("ScrollTracking " + String(decoding: data, as: UTF8.self))
                return moved
            }
            let middle = [150, 250, 350, 500]
            let refine = [80, 100, 120, 135, 175, 200, 225, 720]
            let holds = index < 2 ? middle : index < 4 ? refine : [80] + middle + [720]
            for hold in sweep ? holds : [80, 720] {
                let baseline = transitions.label
                let lift = start.withOffset(CGVector(dx: 0, dy: -148))
                let moved = try drag("up", start, lift, hold)
                capture("\(name) up \(hold) ms")
                if sweep {
                    // Measure intermediate holds without assuming a timing
                    // threshold. An effective scroll keeps all three values.
                    if moved > 20 || name == "Picker" || name == "Slider" {
                        XCTAssertEqual(bindings.label, original)
                        XCTAssertEqual(transitions.label, baseline)
                    } else if bindings.label != original {
                        XCTAssertEqual(bindings.label, changed)
                        if name == "Toggle" {
                            control.tap()
                        } else {
                            start.press(forDuration: 0.45, thenDragTo: end,
                                        withVelocity: 300, thenHoldForDuration: 0.55)
                        }
                    }
                } else if name == "Toggle" && hold == 720 {
                    XCTAssertEqual(bindings.label, changed)
                    control.tap()
                } else {
                    XCTAssertEqual(bindings.label, original)
                    XCTAssertEqual(transitions.label, baseline)
                }
                // Starting on the slider thumb also prevents scrolling
                // during the shorter contact, without starting an edit.
                if sweep ? moved > 20 : (hold == 80 && name != "Slider") {
                    XCTAssertGreaterThan(moved, 100)
                    XCTAssertLessThanOrEqual(moved, 148)
                    // Restore the top using the empty leading gutter.
                    let blank = origin.withOffset(CGVector(dx: 32, dy: top))
                    blank.press(forDuration: 0.1, thenDragTo: blank.withOffset(CGVector(dx: 0, dy: 208)),
                                withVelocity: 450, thenHoldForDuration: 0.35)
                } else {
                    XCTAssertEqual(moved, 0, accuracy: 1)
                }
                XCTAssertEqual(title.frame.midY, top, accuracy: 1)
                XCTAssertEqual(bindings.label, original)
            }
            if sweep { continue }
            let right = try drag("right", start, end, 450)
            XCTAssertEqual(right, 0, accuracy: 1)
            XCTAssertEqual(bindings.label, changed)
            if name == "Slider" { XCTAssertTrue(transitions.label.hasSuffix("edits 1/1")) }
            capture("\(name) changed")
            let left = try drag("left", end, start, 450)
            XCTAssertEqual(left, 0, accuracy: 1)
            XCTAssertEqual(bindings.label, original)
            if name == "Slider" { XCTAssertTrue(transitions.label.hasSuffix("edits 2/2")) }
        }
        if !sweep { capture("All values restored") }
    }

    func testScrollOrigins() throws { try compareStarts(distance: false) }
    func testScrollDistance() throws { try compareStarts(distance: true) }

    private func compareStarts(distance: Bool, test: String = #function) throws {
        let app = launch("tracking", test: test)
        let bindings = app.staticTexts["bindings"], counts = app.staticTexts["transitions"]
        let title = app.staticTexts["Route controls"]
        let toggle = app.switches.firstMatch, picker = app.segmentedControls.firstMatch
        for item in [bindings, counts, title, toggle, picker] { require(item) }
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let top = title.frame.midY
        let original = "Alerts 0, range 1, level 50", checked = "Alerts 1, range 1, level 50"
        func changes() -> [String] {
            (bindings.value as? String ?? "").split(separator: " ").map(String.init)
        }

        // Hold the starting value constant within a comparison. Restore
        // the position and every binding with real touch between trials.
        func run(_ zone: String, _ fraction: CGFloat, checkedStart: Bool = false,
                 diagonal: CGFloat? = nil) throws {
            let isSwitch = zone.hasPrefix("Off") || zone.hasPrefix("On")
            let control = isSwitch ? toggle : picker
            let frame = control.frame
            let x = frame.minX + fraction * frame.width
            let start = origin.withOffset(CGVector(dx: x, dy: frame.midY))
            let across = (1 - 2 * fraction) * frame.width
            let direction = across < 0 ? "left" : "right"
            let sign: CGFloat = across < 0 ? -1 : 1
            let trials: [(String, Int, CGFloat, CGFloat)]
            if let diagonal {
                trials = [(diagonal < 0 ? "diagonalLeft" : "diagonalRight", 450, diagonal, -148)]
            } else if distance {
                let local: [(String, Int, CGFloat, CGFloat)] = isSwitch
                    ? [("edge", 450, sign * 0.7 * frame.width, 0), ("beyond", 450, sign * 96, 0)]
                    : [("within", 80, sign * 20, 0), ("within", 450, sign * 20, 0)]
                trials = [(direction, 80, across, 0)] + local + [("tap", 0, 0, 0)]
            } else {
                trials = [("up", 80, 0, -148), ("up", 720, 0, -148), (direction, 450, across, 0)]
            }
            for (phase, hold, dx, dy) in trials {
                XCTAssertEqual(bindings.label, original)
                let prior = changes().count
                if checkedStart { toggle.tap() }
                let before = bindings.label, initialCounts = counts.label
                XCTAssertEqual(before, checkedStart ? checked : original)
                XCTAssertEqual(control.frame, frame)
                let initial = changes()
                let end = start.withOffset(CGVector(dx: dx, dy: dy))
                if phase == "tap" {
                    start.tap()
                } else {
                    start.press(forDuration: Double(hold) / 1000, thenDragTo: end,
                                withVelocity: 300, thenHoldForDuration: 0.55)
                }
                let raw = try XCTUnwrap(counts.value as? String)
                let contact = try JSONDecoder().decode([String: Double].self, from: Data(raw.utf8))
                XCTAssertEqual(try XCTUnwrap(contact["dxPt"]), dx, accuracy: 1)
                XCTAssertEqual(try XCTUnwrap(contact["travelPt"]), -dy, accuracy: 1)
                let scroll = top - title.frame.midY
                let after = bindings.label, finalCounts = counts.label, final = changes()
                if phase == "tap" { XCTAssertNotEqual(after, before) }
                let shot = "\(zone) \(phase) \(hold) ms"
                capture(shot)
                var reset = [String]()
                if scroll > 20 {
                    XCTAssertGreaterThan(scroll, 100)
                    XCTAssertEqual(before, after)
                    XCTAssertEqual(initialCounts, finalCounts)
                    let blank = origin.withOffset(CGVector(dx: 32, dy: top))
                    blank.press(forDuration: 0.1, thenDragTo: blank.withOffset(CGVector(dx: 0, dy: 208)),
                                withVelocity: 450, thenHoldForDuration: 0.35)
                    reset.append("Scroll to top")
                } else {
                    XCTAssertEqual(scroll, 0, accuracy: 1)
                }
                if after != original {
                    if isSwitch {
                        XCTAssertEqual(after, checked)
                        toggle.tap()
                        reset.append("Tap switch")
                    } else {
                        XCTAssertTrue(["Alerts 0, range 0, level 50", "Alerts 0, range 2, level 50"].contains(after))
                        picker.buttons["Mid"].tap()
                        reset.append("Tap Mid")
                    }
                }
                XCTAssertEqual(title.frame.midY, top, accuracy: 1)
                XCTAssertEqual(bindings.label, original)
                let row: [String: Any] = [
                    "control": isSwitch ? "Toggle" : "Picker", "zone": zone, "phase": phase,
                    "holdMs": hold, "scrollPt": scroll, "contact": contact, "attachment": shot,
                    "frame": [frame.minX, frame.minY, frame.width, frame.height],
                    "from": [start.screenPoint.x, start.screenPoint.y], "to": [end.screenPoint.x, end.screenPoint.y],
                    "setup": Array(initial.dropFirst(prior)), "before": before, "after": after,
                    "initialCounts": initialCounts, "events": Array(final.dropFirst(initial.count)),
                    "finalCounts": finalCounts, "reset": reset, "resetEvents": Array(changes().dropFirst(final.count)),
                    "afterReset": bindings.label, "resetCounts": counts.label,
                ]
                let data = try JSONSerialization.data(withJSONObject: row, options: [.sortedKeys])
                print("ScrollTracking " + String(decoding: data, as: UTF8.self))
            }
        }
        try run("OffRail", 0.75)
        try run("Near", 1.0/6)
        try run("OnRail", 0.25, checkedStart: true)
        try run("Far", 5.0/6)
        if distance { return }
        try run("OffThumb", 0.25, diagonal: 96)
        try run("OnThumb", 0.75, checkedStart: true, diagonal: -96)
        try run("Mid", 0.5, diagonal: -96)
        try run("Mid", 0.5, diagonal: 96)
    }

    private func tap(_ element: XCUIElement, file: StaticString = #filePath, line: UInt = #line) {
        require(element, file: file, line: line)
        element.tap()
    }

    @discardableResult private func capture(_ name: String) -> XCUIScreenshot {
        let image = XCUIScreen.main.screenshot()
        attach(image, name)
        return image
    }

    private func attach(_ image: XCUIScreenshot, _ name: String) {
        let shot = XCTAttachment(screenshot: image)
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    // Sample the same 2 pt square of the fixed backdrop between the two
    // buttons. A layout-only change leaves that square uncovered throughout.
    private func sample(_ screenshot: XCUIScreenshot, at point: CGPoint, width: CGFloat) throws -> Double {
        let pixels = try XCTUnwrap(screenshot.image.cgImage)
        let scale = CGFloat(pixels.width) / width
        let area = CGRect(x: (point.x - 1) * scale, y: (point.y - 1) * scale,
                          width: 2 * scale, height: 2 * scale)
        let patch = try XCTUnwrap(pixels.cropping(to: area))
        let space = try XCTUnwrap(CGColorSpace(name: CGColorSpace.sRGB))
        let context = try XCTUnwrap(CGContext(data: nil, width: 1, height: 1, bitsPerComponent: 8,
                                              bytesPerRow: 4, space: space,
                                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.interpolationQuality = .high
        context.draw(patch, in: CGRect(x: 0, y: 0, width: 1, height: 1))
        let rgba = try XCTUnwrap(context.data).assumingMemoryBound(to: UInt8.self)
        return withExtendedLifetime(context) {
            (Double(rgba[0]) + Double(rgba[1]) + Double(rgba[2])) / 3
        }
    }

    func testJoinedGlass() throws {
        let app = launch("joined")
        let terrain = app.buttons["Terrain"], water = app.buttons["Water"]
        require(terrain)
        let gap = water.frame.minX - terrain.frame.maxX
        // Equal-size circles are centered in the window. The accessibility
        // frames enclose unequal symbol glyphs, so their edges bias the sample.
        let point = CGPoint(x: app.frame.midX, y: terrain.frame.midY)
        let width = app.frame.width
        let joined = try sample(capture("Joined glass"), at: point, width: width)
        terrain.press(forDuration: 0.65)
        require(app.staticTexts["Terrain 1"])
        let from = terrain.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        from.press(forDuration: 0.5, thenDragTo: from.withOffset(CGVector(dx: 0, dy: 190)),
                   withVelocity: 240, thenHoldForDuration: 0.4)
        require(app.staticTexts["Terrain 1"])
        tap(water)
        require(app.staticTexts["Water 2"])
        tap(app.buttons["Separate"])
        require(app.buttons["Join"])
        XCTAssertGreaterThan(water.frame.minX - terrain.frame.maxX, gap + 30)
        let separate = try sample(capture("Separated glass"), at: point, width: width)
        tap(app.buttons["Join"])
        XCTAssertEqual(water.frame.minX - terrain.frame.maxX, gap, accuracy: 1)
        let restored = try sample(capture("Rejoined glass"), at: point, width: width)
        print("Glass midpoint sRGB channel means at \(point) joined \(joined), apart \(separate), rejoined \(restored)")
        // Resist one-code-value rounding in either capture. The sign of the
        // change can reverse across appearances.
        XCTAssertGreaterThan(abs(joined - separate), 2)
        XCTAssertLessThan(abs(restored - joined), abs(restored - separate))
        tap(app.buttons["Zoom in"])
        require(app.staticTexts["In 3"])
        tap(app.buttons["Zoom out"])
        require(app.staticTexts["Out 4"])
    }

    func testLocalCommands() {
        let app = launch("commands")
        tap(app.descendants(matching: .any)["Details"].firstMatch)
        require(app.staticTexts["lagoon 1"])
        tap(app.buttons["Edit"])
        require(app.staticTexts["Editing"])
        tap(app.buttons["Done"])
        require(app.staticTexts["Viewing"])
        tap(app.buttons["Rename"])
        require(app.staticTexts["Rename 2"])
        capture("Local commands")
    }

    func testContextMenu() {
        let app = launch("commands")
        tap(app.buttons["Choose layer"])
        let locked = app.buttons["Locked"].firstMatch
        require(locked)
        XCTAssertFalse(locked.isEnabled)
        tap(app.buttons["Contours"].firstMatch)
        require(app.staticTexts["Contours 1"])
        let place = app.staticTexts["Lagoon"]
        place.press(forDuration: 0.85)
        let pin = app.buttons["Pin place"].firstMatch
        require(pin)
        capture("Long press menu")
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.1, dy: 0.15)).tap()
        XCTAssertTrue(pin.waitForNonExistence(timeout: 4))
        require(app.staticTexts["Contours 1"])
        place.press(forDuration: 0.85)
        tap(pin)
        require(app.staticTexts["Pin 2"])
    }

    func testToolbar() {
        let app = launch("chrome")
        tap(app.buttons["Save"])
        require(app.staticTexts["Save 1"])
        let add = app.buttons["Add stop"]
        require(add)
        let from = add.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        from.press(forDuration: 0.55, thenDragTo: from.withOffset(CGVector(dx: 0, dy: -220)),
                   withVelocity: 240, thenHoldForDuration: 0.3)
        require(app.staticTexts["Save 1"])
        tap(add)
        require(app.staticTexts["Add 2"])
        tap(app.buttons["Remove stop"])
        require(app.staticTexts["Remove 3"])
        tap(app.buttons["Preview trip"])
        require(app.staticTexts["Preview 4"])
        capture("Toolbar receipts")
    }

    func testDialogs() {
        let app = launch("dialogs")
        tap(app.buttons["Clear stops"])
        tap(app.buttons["Keep stops"])
        require(app.staticTexts["Idle"])
        tap(app.buttons["Clear stops"])
        tap(app.buttons["Clear"])
        require(app.staticTexts["Clear 1"])
        tap(app.buttons["Remove trip"])
        require(app.buttons["Remove"])
        capture("Confirmation dialog")
        tap(app.buttons["Remove"])
        require(app.staticTexts["Remove 2"])
        tap(app.buttons["Choose detail"])
        require(app.buttons["Show hills"])
        capture("Detail popover")
        tap(app.buttons["Show hills"])
        require(app.staticTexts["Hills 3"])
    }

    func testPanels() {
        let app = launch("panels")
        tap(app.buttons["Show inspector"])
        require(app.buttons["Close inspector"])
        capture("Inspector opened")
        tap(app.buttons["Close inspector"])
        require(app.staticTexts["Inspector 1"])
        tap(app.buttons["Show sheet"])
        let details = app.staticTexts["Details"]
        require(details)
        let y = details.frame.midY
        let start = details.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        start.press(forDuration: 0.4, thenDragTo: start.withOffset(CGVector(dx: 0, dy: 42)),
                    withVelocity: 85, thenHoldForDuration: 0.45)
        require(details)
        XCTAssertEqual(details.frame.midY, y, accuracy: 2)
        capture("Sheet after partial pull")
        let end = start.withOffset(CGVector(dx: 0, dy: -app.frame.height * 0.55))
        start.press(forDuration: 0.3, thenDragTo: end, withVelocity: 650, thenHoldForDuration: 0.2)
        let expanded = app.staticTexts["Expanded details"]
        require(expanded)
        XCTAssertLessThan(expanded.frame.midY, y - 100)
        capture("Expanded sheet")
        tap(app.buttons["Close sheet"])
        require(app.staticTexts["Sheet 2"])
        tap(app.buttons["Show map"])
        tap(app.buttons["Close map"])
        require(app.staticTexts["Map 3"])
    }

    func testScrollAndRefresh() {
        let app = launch("travel")
        let first = app.staticTexts["Mile 0"], last = app.staticTexts["Mile 39"]
        require(first)
        XCTAssertTrue(first.isHittable)
        let scroll = app.scrollViews["miles"].firstMatch
        scroll.swipeUp()
        XCTAssertFalse(first.isHittable)
        tap(app.buttons["End"])
        require(last)
        XCTAssertTrue(last.isHittable)
        tap(app.buttons["Top"])
        require(first)
        XCTAssertTrue(first.isHittable)
        let start = scroll.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.2))
        start.press(forDuration: 0.05, thenDragTo: start.withOffset(CGVector(dx: 0, dy: scroll.frame.height * 0.55)),
                    withVelocity: 410, thenHoldForDuration: 0.25)
        require(app.staticTexts["Refresh 1"])
        capture("Refreshed scroll view")
    }

    func testSplitNavigation() {
        let app = launch("outline")
        let trails = app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Trails'")).firstMatch
        tap(trails)
        let shore = app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Shore'")).firstMatch
        tap(shore)
        require(app.staticTexts["Shore details"])
        capture("Selected split destination")
    }

    private func labeled(_ name: String, in app: XCUIApplication) -> XCUIElement {
        app.descendants(matching: .any).matching(NSPredicate(format: "label == %@", name)).firstMatch
    }

    func testTableSelection() {
        let app = launch("tableActions")
        let shore = labeled("Shore", in: app)
        tap(shore)
        require(app.staticTexts["Selected Shore"])
        tap(labeled("Pine", in: app))
        require(app.staticTexts["Selected Pine"])
        let disclosure = app.images["expanded"].firstMatch
        require(disclosure)
        let chevron = app.coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: disclosure.frame.midX, dy: disclosure.frame.midY))
        chevron.tap()
        XCTAssertTrue(shore.waitForNonExistence(timeout: 4))
        chevron.tap()
        require(shore)
        capture("Expanded table")
    }

    func testSearchOptions() {
        let app = launch("searchOptions")
        let field = app.searchFields.firstMatch
        if !field.exists { tap(app.buttons["Search"].firstMatch) }
        tap(field)
        field.typeText("La")
        capture("Suggested completion")
        tap(labeled("Lagoon suggestion", in: app))
        require(app.staticTexts["Scope 0, query Lagoon"])
        require(app.staticTexts["Lagoon route"])
        tap(labeled("Nearby", in: app))
        require(app.staticTexts["Scope 1, query Lagoon"])
        XCTAssertTrue(app.staticTexts["Lagoon route"].waitForNonExistence(timeout: 4))
        require(app.staticTexts["Local route"])
        capture("Scoped search")
    }

    func testDates() {
        let app = launch("dates")
        let now = Date()
        let day = Calendar.current.component(.day, from: now) == 15 ? 16 : 15
        // Day and month order varies with the simulator region.
        let month = now.formatted(.dateTime.month(.wide))
        let date = app.buttons.matching(NSPredicate(format: "label CONTAINS %@ AND label CONTAINS %@",
                                                    month, String(day))).firstMatch
        tap(date)
        require(app.staticTexts["Day \(day)"])
        capture("Picked date")
        tap(app.buttons["Choose dates"])
        tap(date)
        require(app.staticTexts["Selected days 1"])
        capture("Picked multiple dates")
        tap(date)
        require(app.staticTexts["Selected days 0"])
    }

    func testTabActions() {
        let app = launch("tabActions")
        require(app.staticTexts["Map panel"])
        let saved = labeled("Saved", in: app)
        // Regular-width tabs expose the section title and select its first tab.
        tap(saved.exists ? saved : labeled("Library", in: app))
        require(app.staticTexts["Saved panel"])
        tap(app.buttons["Mark destination"])
        require(app.staticTexts["Tab 1 1"])
        capture("Selected library tab")
        tap(labeled("Map", in: app))
        require(app.staticTexts["Map panel"])
        tap(app.buttons["Mark destination"])
        require(app.staticTexts["Tab 0 2"])
    }

    func testFormAndColorPicker() {
        let app = launch("formActions")
        let marker = app.buttons["Marker"]
        require(marker)
        // The form row is a single accessibility element. Only the trailing
        // color well opens the picker.
        marker.coordinate(withNormalizedOffset: CGVector(dx: 1, dy: 0.5))
            .withOffset(CGVector(dx: -14, dy: 0)).tap()
        let palette = app.otherElements["UIColorPicker"].firstMatch
        let white = app.otherElements["white 100"].firstMatch
        require(palette)
        require(white)
        // On iPad the system picker reports swatches relative to its popover.
        let frame = white.frame
        let origin = palette.frame.contains(frame) ? CGPoint.zero : palette.frame.origin
        app.coordinate(withNormalizedOffset: .zero)
            .withOffset(CGVector(dx: origin.x + frame.midX, dy: origin.y + frame.midY)).tap()
        capture("Color picker")
        let close = app.buttons["close"].firstMatch
        if close.exists {
            close.tap()
        } else {
            app.coordinate(withNormalizedOffset: CGVector(dx: 0.1, dy: 0.8)).tap()
        }
        XCTAssertTrue(palette.waitForNonExistence(timeout: 4))
        require(app.staticTexts["Color changed"])
        let first = app.staticTexts["Site 0"]
        XCTAssertTrue(first.isHittable)
        app.staticTexts["Site 6"].swipeUp()
        XCTAssertFalse(first.isHittable)
    }

    func testFileImporter() throws {
        let app = launch("formActions")
        tap(app.buttons["Import notes"])
        // First launch starts the system file provider in a fresh simulator.
        let cancel = app.buttons["Cancel"].firstMatch
        XCTAssertTrue(cancel.waitForExistence(timeout: 25))
        try captureSettled("File picker", checking: (cancel, app.frame.width))
        cancel.tap()
        require(app.staticTexts["Cancelled 1"])
        XCTAssertTrue(cancel.waitForNonExistence(timeout: 4))
    }

    func testToolbarMenus() {
        let app = launch("chrome")
        tap(app.buttons["More"].firstMatch)
        tap(app.buttons["Duplicate trip"].firstMatch)
        require(app.staticTexts["Copy 1"])
        tap(labeled("Trip", in: app))
        require(app.buttons["Rename trip"].firstMatch)
        capture("Title menu")
        tap(app.buttons["Rename trip"].firstMatch)
        require(app.staticTexts["Rename 2"])
    }

    func testToolbarSearch() {
        let app = launch("toolbar")
        let list = app.staticTexts["Stop 1"]
        require(list)
        list.swipeUp()
        XCTAssertFalse(list.isHittable)
        capture("Scrolled beneath toolbar")
        let field = app.searchFields.firstMatch
        if !field.exists { tap(app.buttons["Search"].firstMatch) }
        tap(field)
        field.typeText("Trip")
        XCTAssertEqual(field.value as? String, "Trip")
        capture("Toolbar search active")
    }

    func testIndicatorUpdates() throws {
        let app = launch("indicators")
        let distance = app.descendants(matching: .any)["distance"].firstMatch
        let fuel = app.descendants(matching: .any)["fuel"].firstMatch
        let title = app.staticTexts["Trip readings"]
        // LabeledContent exposes one combined accessibility label. Its
        // narrower child holds only the name and has no separate value.
        let oldValue = app.staticTexts["Remaining, 75 km"]
        for item in [distance, fuel, oldValue, title] { require(item) }
        let before = try [distance, fuel].map { try XCTUnwrap($0.value as? String) }
        let height = app.buttons["Change"].frame.minY - title.frame.minY
        capture("Quarter complete")
        tap(app.buttons["Change"])
        require(app.staticTexts["Destination in range"])
        let after = try [distance, fuel].map { try XCTUnwrap($0.value as? String) }
        print("Native progress and gauge", before, after)
        for i in 0..<2 {
            XCTAssertTrue(before[i].contains("25"))
            XCTAssertTrue(after[i].contains("75"))
        }
        require(app.staticTexts["Remaining, 25 km"])
        XCTAssertFalse(oldValue.exists)
        XCTAssertGreaterThan(app.buttons["Restore"].frame.minY - title.frame.minY, height + 50)
        capture("Three quarters complete")
    }

    func testAdaptiveLayout() {
        let app = launch("fitting")
        let region = app.staticTexts["Region"]
        let text = app.staticTexts["directions"]
        let divider = labeled("Route divider", in: app)
        func gap(_ width: Int) -> CGFloat {
            let label = app.staticTexts["\(width) pt"]
            require(label)
            XCTAssertEqual(region.frame.midY, label.frame.midY, accuracy: 1)
            XCTAssertEqual(divider.frame.width, CGFloat(width), accuracy: 1)
            XCTAssertGreaterThan(divider.frame.minY, label.frame.maxY)
            return label.frame.minX - region.frame.maxX
        }
        require(app.staticTexts["Departure from the northern shore"])
        require(divider)
        let wideGap = gap(320)
        let height = text.frame.height
        let bottom = text.frame.maxY - region.frame.minY
        capture("Wide proposal")
        tap(app.buttons["Change"])
        require(app.staticTexts["Departure"])
        XCTAssertFalse(app.staticTexts["Departure from the northern shore"].exists)
        XCTAssertEqual(wideGap - gap(160), 160, accuracy: 2)
        XCTAssertGreaterThan(text.frame.height, height + 10)
        XCTAssertGreaterThan(text.frame.maxY - region.frame.minY, bottom + 10)
        capture("Narrow proposal")
        tap(app.buttons["Restore"])
        XCTAssertEqual(gap(320), wideGap, accuracy: 1)
    }

    func testRowIdentity() {
        let app = launch("rows")
        let reverse = app.buttons["Reverse"], remove = app.buttons["Remove all"]
        require(app.staticTexts["Destinations"])
        require(app.staticTexts["Stops 2"])
        tap(app.buttons["Shore visits 0"])
        let shore = app.buttons["Shore visits 1"], pine = app.buttons["Pine visits 0"]
        require(shore)
        XCTAssertLessThan(shore.frame.midY, pine.frame.midY)
        tap(reverse)
        require(shore)
        XCTAssertGreaterThan(shore.frame.midY, pine.frame.midY)
        capture("Reordered visits")
        tap(remove)
        require(app.staticTexts["No waypoints"])
        for item in [reverse, remove] {
            require(item)
            XCTAssertFalse(item.isEnabled)
        }
        capture("Empty collection")
        tap(app.buttons["Add shore"])
        require(app.staticTexts["Stops 1"])
        require(app.buttons["Shore visits 0"])
        XCTAssertTrue(reverse.isEnabled && remove.isEnabled)
    }

    func testSymbolLayout() {
        let app = launch("symbols")
        let symbol = app.images["Terrain symbol"].firstMatch
        let label = labeled("Terrain layer", in: app)
        require(symbol)
        require(label)
        let icon = symbol.frame, width = label.frame.width
        capture("Title and icon")
        tap(app.buttons["Change"])
        require(label)
        XCTAssertLessThan(label.frame.width, width - 30)
        XCTAssertEqual(symbol.frame.width, icon.width * 2, accuracy: 2)
        XCTAssertEqual(symbol.frame.height, icon.height * 2, accuracy: 2)
        capture("Icon with accessible name")
    }

    func testGridTracks() {
        let app = launch("tracks")
        func box(_ label: String) -> CGRect { app.staticTexts[label].frame }
        require(app.staticTexts["Place"])
        let space = box("Height").minX - box("Place").minX
        XCTAssertEqual(box("North 0").midY, box("North 3").midY, accuracy: 1)
        XCTAssertEqual(box("East 0").midX, box("East 2").midX, accuracy: 1)
        capture("Adaptive tracks")
        tap(app.buttons["Change"])
        require(app.staticTexts["Northern shoreline"])
        XCTAssertGreaterThan(box("Height").minX - box("Place").minX, space + 40)
        XCTAssertEqual(box("Height").minX, box("15 m").minX, accuracy: 1)
        XCTAssertEqual(box("15 m").midY, box("Northern shoreline").midY, accuracy: 1)
        XCTAssertGreaterThan(box("North 3").minY, box("North 0").maxY)
        XCTAssertGreaterThan(box("East 2").minX, box("East 0").maxX)
        capture("Inserted row and reflowed tracks")
    }

    func testShapeProfiles() throws {
        let app = launch("profiles")
        let width = app.frame.width
        require(labeled("Square edges", in: app))
        let first = capture("White fills")
        tap(app.buttons["Change"])
        let second = capture("Black fills")
        // Changing white to black distinguishes painted points from exposed
        // backdrop. Test the opposite change at the center of the overlay.
        func check(_ name: String, _ x: CGFloat, _ y: CGFloat, _ direction: Int) throws {
            let box = labeled(name, in: app).frame
            // The circle exposes its inscribed square as its native frame.
            // Anchor every probe to the same centered 96 × 60 pt proposal.
            let point = CGPoint(x: box.midX - 48 + x, y: box.midY - 30 + y)
            let change = try sample(first, at: point, width: width) - sample(second, at: point, width: width)
            if direction == 0 {
                XCTAssertLessThan(abs(change), 5, name)
            } else {
                XCTAssertGreaterThan(change * Double(direction), 220, name)
            }
        }
        for shape in ["Square edges", "Round edges", "One round edge", "Circle", "Ellipse",
                      "Capsule", "Inherited", "Concentric", "Canvas ellipse", "Reference"] {
            try check(shape, 48, 30, 1)
            try check(shape, 4, 4, ["Square edges", "Reference"].contains(shape) ? 1 : 0)
        }
        try check("One round edge", 92, 4, 1)
        try check("Circle", 9, 30, 0)
        try check("Ellipse", 9, 30, 1)
        try check("Capsule", 9, 30, 1)
        try check("Triangle", 20, 42, 1)
        try check("Triangle", 76, 18, 0)
        try check("Layers", 48, 30, -1)
        try check("Layers", 8, 30, 1)
    }

    func testGradientReversal() throws {
        let app = launch("ramp")
        let width = app.frame.width
        require(labeled("Linear", in: app))
        let first = capture("Dark to light")
        tap(app.buttons["Change"])
        let second = capture("Light to dark")
        for name in ["Linear", "Radial", "Angular", "Mesh"] {
            let box = labeled(name, in: app).frame
            let a = CGPoint(x: name == "Radial" ? box.midX : box.minX + 18,
                            y: name == "Angular" ? box.midY - 30 : box.midY)
            let b = CGPoint(x: name == "Radial" ? box.midX + 45 : box.maxX - 18,
                            y: name == "Angular" ? box.midY + 30 : box.midY)
            let origin = name == "Angular" ? CGPoint(x: b.x, y: a.y) : a
            let before = try sample(first, at: origin, width: width) - sample(first, at: b, width: width)
            let after = try sample(second, at: origin, width: width) - sample(second, at: b, width: width)
            XCTAssertGreaterThan(abs(before), 120, name)
            XCTAssertGreaterThan(abs(after), 120, name)
            XCTAssertLessThan(before * after, 0, name)
        }
    }

    func testTimelinePause() {
        let app = launch("ticker")
        let tick = app.staticTexts["tick"]
        require(tick)
        tap(app.buttons["Resume"])
        let start = tick.label
        let advance = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label != %@", start), object: tick)
        wait(for: [advance], timeout: 3)
        tap(app.buttons["Pause"])
        let paused = tick.label
        XCTAssertNotEqual(paused, start)
        capture("Paused timeline")
        Thread.sleep(forTimeInterval: 0.45)
        XCTAssertEqual(tick.label, paused)
    }

    func testMaterialBackdrop() throws {
        let app = launch("layers")
        let width = app.frame.width
        require(labeled("Backdrop Regular", in: app))
        let bare = capture("Exposed stripes")
        tap(app.buttons["Change"])
        let covered = capture("Five materials and glass")
        for name in ["Ultra thin", "Thin", "Regular", "Thick", "Ultra thick", "Default glass"] {
            let frame = labeled("Backdrop " + name, in: app).frame
            func contrast(_ screenshot: XCUIScreenshot) throws -> Double {
                let white = CGPoint(x: frame.midX - 6, y: frame.midY)
                let black = CGPoint(x: frame.midX + 6, y: frame.midY)
                return try abs(sample(screenshot, at: white, width: width)
                               - sample(screenshot, at: black, width: width))
            }
            let before = try contrast(bare), after = try contrast(covered)
            print("Stripe contrast", name, before, after)
            XCTAssertGreaterThan(before, 235, name)
            XCTAssertLessThan(after, before - 35, name)
            if name == "Default glass" {
                let corner = CGPoint(x: frame.minX + 4, y: frame.minY + 4)
                XCTAssertEqual(try sample(bare, at: corner, width: width),
                               try sample(covered, at: corner, width: width), accuracy: 10)
            }
        }
    }

    func testLazyAxes() {
        let app = launch("lazyAxes")
        func endpoints(_ visible: Int, _ hidden: Int) {
            for axis in ["East", "South"] {
                let end = app.staticTexts["\(axis) \(visible)"]
                require(end)
                XCTAssertTrue(end.isHittable)
                XCTAssertFalse(app.staticTexts["\(axis) \(hidden)"].isHittable)
            }
        }
        endpoints(0, 59)
        tap(app.buttons["Last stops"])
        endpoints(59, 0)
        capture("Far lazy stack endpoints")
        tap(app.buttons["First stops"])
        endpoints(0, 59)
    }

    func testSceneReturn() {
        let app = launch("lifecycle")
        require(app.staticTexts["First visit"])
        tap(app.buttons["Pin"])
        require(app.buttons["Unpin"])
        XCUIDevice.shared.press(.home)
        app.activate()
        require(app.staticTexts["Active again"])
        require(app.buttons["Unpin"])
        capture("Reactivated scene")
    }

    func testAnimationResponses() {
        let app = launch("animations")
        require(app.staticTexts["Highest phase 0"])
        require(app.staticTexts["Waiting for return"])
        tap(app.buttons["Animate"])
        require(app.staticTexts["Highest phase 2"])
        require(app.staticTexts["Returned from peak"])
        capture("Phase and keyframe completion")
    }

    func testArrangement() {
        let app = launch("arrangement")
        let first = app.staticTexts["Primary"], second = app.staticTexts["Companion"]
        require(first)
        let center = first.frame.midX
        XCTAssertFalse(second.exists)
        capture("Compact proposal")
        tap(app.buttons["Change"])
        require(second)
        capture("Regular proposal")
        // 310 pt of available width splits into two panels, each 155 pt wide.
        XCTAssertEqual(first.frame.midX, center - 77.5, accuracy: 1)
        XCTAssertEqual(second.frame.midX, center + 77.5, accuracy: 1)
        XCTAssertEqual(first.frame.midY, second.frame.midY, accuracy: 1)
        tap(app.buttons["Restore"])
        XCTAssertTrue(second.waitForNonExistence(timeout: 4))
        XCTAssertEqual(first.frame.midX, center, accuracy: 1)
    }

    func testColumns() {
        let app = launch("columns")
        let name = labeled("Shore", in: app), height = labeled("42 m", in: app)
        require(name)
        let left = name.frame
        let tablet = UIDevice.current.userInterfaceIdiom == .pad
        if tablet {
            require(height)
            XCTAssertGreaterThan(height.frame.minX, left.maxX)
        } else {
            XCTAssertFalse(height.exists)
        }
        capture("Place first")
        tap(app.buttons["Change"])
        require(height)
        XCTAssertEqual(height.frame.minX, left.minX, accuracy: 1)
        XCTAssertEqual(height.frame.midY, left.midY, accuracy: 1)
        if tablet {
            require(name)
            XCTAssertGreaterThan(name.frame.minX, height.frame.maxX)
        } else {
            XCTAssertFalse(name.exists)
        }
        capture("Height first")
    }

    func testBadges() {
        let app = launch("badges")
        let trails = app.staticTexts["Trails"], reports = app.staticTexts["Reports"]
        require(trails)
        require(reports)
        XCTAssertEqual(trails.value as? String, "Reviewed")
        XCTAssertEqual(reports.value as? String, "")
        capture("Reviewed and zero")
        tap(app.buttons["Change"])
        XCTAssertEqual(trails.value as? String, "Pending")
        XCTAssertEqual(reports.value as? String, "7")
        capture("Pending and seven")
        tap(app.buttons["Restore"])
        XCTAssertEqual(reports.value as? String, "")
        XCTAssertEqual(trails.value as? String, "Reviewed")
    }

    func testLocalImage() throws {
        let app = launch("arriving")
        require(app.staticTexts["Waiting for content"])
        tap(app.buttons["Try invalid data"])
        require(app.staticTexts["Image unavailable"])
        capture("Decoding failed")
        tap(app.buttons["Load locally"])
        let image = labeled("Two tones", in: app)
        require(image)
        XCTAssertFalse(app.staticTexts["Image unavailable"].exists)
        let photo = capture("Decoded locally")
        let frame = image.frame
        let left = try sample(photo, at: CGPoint(x: frame.midX - 40, y: frame.midY), width: app.frame.width)
        let right = try sample(photo, at: CGPoint(x: frame.midX + 40, y: frame.midY), width: app.frame.width)
        XCTAssertGreaterThan(right - left, 240)
    }

    func testInputBorder() throws {
        let app = launch("border")
        let field = app.textFields.firstMatch
        let shape = labeled("Input outline", in: app)
        require(shape)
        let frame = shape.frame
        let first = capture("Capsule input")
        tap(app.buttons["Change"])
        let second = capture("Rounded input")
        XCTAssertEqual(shape.frame, frame)
        let corner = CGPoint(x: frame.minX + 16, y: frame.minY + 5)
        let center = CGPoint(x: frame.midX, y: frame.midY)
        XCTAssertLessThan(try sample(first, at: corner, width: app.frame.width), 5)
        XCTAssertGreaterThan(try sample(second, at: corner, width: app.frame.width), 250)
        for shot in [first, second] {
            XCTAssertGreaterThan(try sample(shot, at: center, width: app.frame.width), 250)
        }
        tap(field)
        field.typeText("Hill")
        XCTAssertEqual(field.value as? String, "Hill")
    }

    func testToolbarSpacing() {
        let app = launch("spacing")
        let start = app.buttons["Begin"], finish = app.buttons["Finish"]
        tap(start)
        require(app.staticTexts["Last action play"])
        let inset = finish.frame.midX - start.frame.midX
        capture("Fixed toolbar gap")
        tap(app.buttons["Change"])
        tap(finish)
        require(app.staticTexts["Last action stop"])
        let distance = finish.frame.midX - start.frame.midX
        capture("Flexible toolbar gap")
        print("Toolbar centers", inset, distance)
        XCTAssertGreaterThan(distance, inset + 40)
    }

    func testEdgeStyles() throws {
        let app = launch("edges")
        let origin = app.staticTexts["Origin"]
        require(origin)
        let screen = app.frame
        app.scrollViews.firstMatch.swipeUp()
        XCTAssertFalse(origin.isHittable)
        let soft = capture("Soft edge")
        tap(app.buttons["Change edge"])
        let hard = capture("Hard edge")
        let bar = app.navigationBars.firstMatch.frame
        func difference(at y: CGFloat) throws -> Double {
            var total = 0.0
            let xs = Array(stride(from: CGFloat(40), through: CGFloat(120), by: 2))
            for x in xs {
                let point = CGPoint(x: x, y: y)
                let difference = try sample(soft, at: point, width: screen.width)
                    - sample(hard, at: point, width: screen.width)
                total += abs(difference)
            }
            return total / Double(xs.count)
        }
        // Sample just below the border, avoiding the single separator row.
        let edge = try difference(at: bar.maxY + 2)
        let interior = try difference(at: bar.maxY + 64)
        print("Mean edge difference", edge, "interior", interior)
        XCTAssertGreaterThan(edge, 15)
        XCTAssertLessThan(interior, 2)
    }

    func testSharePreview() throws {
        let app = launch("sharing")
        for (button, name, title) in [
            ("Share route", "Local preview", "Blue inlet"),
            ("Share icon", "Icon preview", "West jetty"),
            ("Share both", "Combined preview", "Evening on the bay"),
            ("Share text", "Text fallback", ""),
            ("Share URL", "URL fallback", "")
        ] {
            let source = app.buttons[button]
            tap(source)
            // SwiftUI chooses its own title for items without a SharePreview.
            let preview = title.isEmpty ? app.navigationBars.firstMatch : app.navigationBars[title].firstMatch
            XCTAssertTrue(preview.waitForExistence(timeout: 20))
            if !title.isEmpty { require(labeled(title, in: app)) }
            let outside = app.otherElements["PopoverDismissRegion"].firstMatch
            require(outside)
            if title.isEmpty {
                // An untitled header has only two secondary glyphs. The
                // picker close-button threshold is for primary ink. Check
                // both regions independently at native resolution below.
                try captureSettled(name)
                let header = preview.screenshot()
                let pixels = try XCTUnwrap(header.image.cgImage)
                for (x, width) in [(0.05, 0.2), (0.27, 0.55)] {
                    let rect = CGRect(x: CGFloat(pixels.width)*x, y: CGFloat(pixels.height)*0.3,
                                      width: CGFloat(pixels.width)*width, height: CGFloat(pixels.height)*0.5)
                    let crop = try XCTUnwrap(pixels.cropping(to: rect))
                    let stride = crop.width
                    let ctx = try XCTUnwrap(CGContext(data: nil, width: stride, height: crop.height,
                        bitsPerComponent: 8, bytesPerRow: stride, space: CGColorSpaceCreateDeviceGray(),
                        bitmapInfo: CGImageAlphaInfo.none.rawValue))
                    ctx.draw(crop, in: CGRect(origin: .zero, size: rect.size))
                    let ptr = try XCTUnwrap(ctx.data).assumingMemoryBound(to: UInt8.self)
                    let values = UnsafeBufferPointer(start: ptr, count: stride * crop.height)
                    let background = Int(values[0])
                    XCTAssertGreaterThan(values.filter { abs(Int($0) - background) > 72 }.count, values.count / 200)
                }
            } else {
                try captureSettled(name, checking: (preview, app.frame.width))
            }
            print("Share bounds \(name) \(preview.frame)")
            print("Share sheet \(name) navigation label \(preview.label), identifier \(preview.identifier)")
            outside.coordinate(withNormalizedOffset: CGVector(dx: 0.15, dy: 0.15)).tap()
            XCTAssertTrue(outside.waitForNonExistence(timeout: 5))
            XCTAssertTrue(source.isHittable)
        }
    }

    func testFileTransfers() {
        let app = launch("transfers")
        for (name, result) in [("Export route", "Export cancelled"),
                               ("Move route", "Move cancelled and source intact")] {
            tap(app.buttons[name])
            let cancel = app.buttons["Cancel"].firstMatch
            XCTAssertTrue(cancel.waitForExistence(timeout: 20))
            capture(name)
            cancel.tap()
            require(app.staticTexts[result])
            XCTAssertTrue(cancel.waitForNonExistence(timeout: 4))
        }
    }

    // The accessibility tree can precede presentation by several frames.
    // Require two stable, nonblank previews for these untimed stills. A
    // sheet also needs visible ink in its own header or button, since the
    // presenting view alone can already have substantial contrast.
    private func captureSettled(_ name: String,
                                checking landmark: (element: XCUIElement, screenWidth: CGFloat)? = nil) throws {
        let context = try XCTUnwrap(CGContext(data: nil, width: 128, height: 160,
                                              bitsPerComponent: 8, bytesPerRow: 128,
                                              space: CGColorSpaceCreateDeviceGray(),
                                              bitmapInfo: CGImageAlphaInfo.none.rawValue))
        context.interpolationQuality = .high
        func sample(_ image: CGImage) throws -> [UInt8] {
            context.draw(image, in: CGRect(x: 0, y: 0, width: 128, height: 160))
            let data = try XCTUnwrap(context.data).assumingMemoryBound(to: UInt8.self)
            return Array(UnsafeBufferPointer(start: data, count: 128 * 160))
        }
        func contrast(_ values: [UInt8]) -> Int {
            Int(values.max() ?? 0) - Int(values.min() ?? 0)
        }
        let deadline = ProcessInfo.processInfo.systemUptime + 5
        var previous: [UInt8]?
        var skipped = 0
        repeat {
            let image = XCUIScreen.main.screenshot()
            let pixels = try XCTUnwrap(image.image.cgImage)
            let bounds = CGRect(x: 0, y: 0, width: pixels.width, height: pixels.height)
            let body = try XCTUnwrap(pixels.cropping(to: bounds.insetBy(dx: 0, dy: bounds.height * 0.1)))
            let values = try sample(body)
            var visible = contrast(values) >= 20
            if let landmark {
                let scale = bounds.width / landmark.screenWidth
                let frame = landmark.element.frame.applying(CGAffineTransform(scaleX: scale, y: scale))
                let patch = bounds.contains(frame) && !frame.isEmpty ? pixels.cropping(to: frame) : nil
                let span = try patch.map { try contrast(sample($0)) } ?? 0
                print("Presentation \(name) frame \(frame), contrast \(span)")
                // The presenting form alone reached 86 levels under the picker
                // close button. Its settled glyph exceeded 220 in both themes.
                visible = visible && span >= 128
            }
            if visible {
                if let previous, zip(values, previous).allSatisfy({ abs(Int($0) - Int($1)) <= 6 }) {
                    let kind = landmark == nil ? "Document" : "Presentation"
                    print("\(kind) capture \(name) skipped \(skipped) frames")
                    attach(image, name)
                    return
                }
                previous = values
            } else {
                previous = nil
            }
            skipped += 1
            Thread.sleep(forTimeInterval: 0.08)
        } while ProcessInfo.processInfo.systemUptime < deadline
        XCTFail("No stable visible content for \(name)")
    }

    func testDocumentScene() throws {
        let app = launch("documentGroup")
        XCTAssertTrue(app.staticTexts["Route notes"].firstMatch.waitForExistence(timeout: 20))
        try captureSettled("Document browser")
        let candidates = app.buttons.matching(NSPredicate(format: "label == 'Create route'"))
        // Ignore the narrow duplicate outside the active browser.
        let action = try XCTUnwrap(candidates.allElementsBoundByIndex.first { $0.frame.width > app.frame.width / 2 })
        let point = CGVector(dx: action.frame.midX, dy: action.frame.midY)
        app.coordinate(withNormalizedOffset: .zero).withOffset(point).tap()
        XCTAssertTrue(app.staticTexts["Route Lagoon"].waitForExistence(timeout: 20))
        try captureSettled("Initial document")
        tap(app.buttons["Change route"])
        require(app.staticTexts["Route Pine"])
        XCTAssertFalse(app.staticTexts["Route Lagoon"].exists)
        try captureSettled("Changed document")
    }

    func testDocumentPreparation() throws {
        let app = launch("creation")
        // A second, narrow accessibility element exists before the browser
        // appears. Only the visible full-width action starts preparation.
        XCTAssertTrue(app.staticTexts["Trips"].firstMatch.waitForExistence(timeout: 20))
        let candidates = app.buttons.matching(NSPredicate(format: "label == 'New trip'"))
        let action = try XCTUnwrap(candidates.allElementsBoundByIndex.first { $0.frame.width > app.frame.width / 2 })
        require(app.staticTexts["Attempts 0"])
        try captureSettled("Document launch")
        let point = CGVector(dx: action.frame.midX, dy: action.frame.midY)
        app.coordinate(withNormalizedOffset: .zero).withOffset(point).tap()
        require(app.staticTexts["Attempts 1"])
        XCTAssertFalse(app.staticTexts["Unexpected document"].exists)
        XCTAssertTrue(action.isHittable)
        try captureSettled("Cancelled preparation")
    }

    func testShortcuts() {
        let app = launch("shortcuts")
        require(app.staticTexts["No command"])
        app.typeKey("j", modifierFlags: [.command, .shift])
        require(app.staticTexts["Place command"])
        app.typeKey("k", modifierFlags: [.command, .shift])
        require(app.staticTexts["Route command"])
        capture("Menu command")
    }

    func testBoundedSlider() {
        let app = launch("adjustment")
        let slider = app.sliders.firstMatch
        require(slider)
        require(app.staticTexts["Level 50"])
        let center = slider.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        let end = center.withOffset(CGVector(dx: 176, dy: 0))
        center.press(forDuration: 0.45, thenDragTo: end, withVelocity: 300, thenHoldForDuration: 0.3)
        require(app.staticTexts["Level 100"])
        capture("Upper limit")
        let thumb = slider.coordinate(withNormalizedOffset: CGVector(dx: 0.93, dy: 0.5))
        thumb.press(forDuration: 0.45, thenDragTo: center.withOffset(CGVector(dx: -176, dy: 0)),
                    withVelocity: 300, thenHoldForDuration: 0.3)
        require(app.staticTexts["Level 0"])
        capture("Lower limit")
    }

    // The first measured shortcut is never retried.
    private func prepareKeyboard(_ target: XCUIElement) {
        target.typeKey(.rightArrow, modifierFlags: [])
        guard UIDevice.current.userInterfaceIdiom == .pad else { return }
        // On a new iPad the hardware-keyboard prompt can cover the first tap.
        // Do not configure a keyboard or dismiss other system dialogs.
        let system = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let prompt = system.staticTexts["English (United States) Keyboard Detected"]
        if prompt.waitForExistence(timeout: 2) {
            print("Catalog declining the iPad keyboard setup prompt")
            tap(system.buttons["Not Now"])
            XCTAssertTrue(prompt.waitForNonExistence(timeout: 4))
        }
    }

    private func focusCommandEditor(_ editor: XCUIElement, in app: XCUIApplication) {
        // On iPad, focusing before keyboard attachment can open the animated
        // multilingual keyboard introduction. On iPhone, attaching before
        // the opening tap can leave the field unfocused.
        let tablet = UIDevice.current.userInterfaceIdiom == .pad
        if tablet { prepareKeyboard(app) }
        tap(editor)
        require(app.staticTexts["Editing"])
        if !tablet { prepareKeyboard(editor) }
    }

    func testEditingCommands() {
        let app = launch("editingCommands")
        let field = app.textFields.firstMatch
        require(app.staticTexts["Unfocused"])
        focusCommandEditor(field, in: app)
        field.typeKey(.rightArrow, modifierFlags: .command)
        field.typeText("X")
        require(app.staticTexts["Name ShoreX"])
        field.typeKey("z", modifierFlags: .command)
        require(app.staticTexts["Name Shore"])
        capture("Undo in the active field")
        field.typeKey("z", modifierFlags: [.command, .shift])
        require(app.staticTexts["Name ShoreX"])
        tap(app.buttons["Done"].firstMatch)
        require(app.staticTexts["Unfocused"])
        XCTAssertEqual(field.value as? String, "ShoreX")
        capture("Redo after ending focus")
    }

    func testTextCommands() {
        let app = launch("textCommands")
        let editor = app.textViews.firstMatch
        require(app.staticTexts["Plain"])
        focusCommandEditor(editor, in: app)
        editor.typeText("Shore")
        require(app.staticTexts["Content Shore"])
        editor.typeKey(.rightArrow, modifierFlags: .command)
        editor.typeKey("a", modifierFlags: .command)
        require(app.staticTexts["All selected"])
        editor.typeKey("u", modifierFlags: .command)
        require(app.staticTexts["Underlined"])
        require(app.staticTexts["Content Shore"])
        capture("Underlined selection")
        editor.typeKey("u", modifierFlags: .command)
        require(app.staticTexts["Plain"])
        require(app.staticTexts["All selected"])
        editor.typeText("Hill")
        require(app.staticTexts["Content Hill"])
        XCTAssertFalse(app.staticTexts["All selected"].exists)
        capture("Replaced selection")
    }

    func testCommandPanels() {
        let initial = ProcessInfo.processInfo.environment["CATALOG_FIRST_SHORTCUT"] == "1"
        let app = launch("panelCommands")
        if initial { print("Catalog first shortcut without preparatory key") }
        let tablet = UIDevice.current.userInterfaceIdiom == .pad
        let pin = app.buttons["Pin stop"]
        let close = app.buttons["Close options"]
        if !tablet { tap(app.buttons["Open detail"]) }
        let reset = app.buttons["Reset layout"]
        // Wait for the detail destination before attaching the keyboard.
        // On iPad this pane is already visible. Reset and pin also separate
        // attachment from the first measured shortcut.
        require(reset)
        if !initial { prepareKeyboard(app) }
        tap(reset)
        let routes = app.staticTexts["Routes"]
        let show = app.buttons["Show Sidebar"].firstMatch
        if tablet {
            // A restored scene can still have a collapsed sidebar. Establish
            // the starting state using the actual navigation control.
            if show.exists { tap(show) }
            require(routes)
            XCTAssertTrue(routes.isHittable)
        }
        require(app.staticTexts["Options hidden"])
        tap(pin)
        require(app.staticTexts["Pins 1"])
        app.typeKey("s", modifierFlags: [.command, .control])
        if initial { capture("First sidebar shortcut") }
        if tablet {
            require(show)
            XCTAssertFalse(routes.isHittable)
        } else {
            require(app.staticTexts["All columns"])
            require(app.navigationBars.buttons.firstMatch)
            XCTAssertFalse(app.buttons["Open detail"].isHittable)
        }
        capture("After sidebar shortcut")
        app.typeKey("i", modifierFlags: [.command, .control])
        require(close)
        capture("Inspector via shortcut")
        app.typeKey("i", modifierFlags: [.command, .control])
        XCTAssertTrue(close.waitForNonExistence(timeout: 5))
        require(app.staticTexts["Options hidden"])
        if tablet {
            app.typeKey("s", modifierFlags: [.command, .control])
            require(routes)
            XCTAssertTrue(routes.isHittable)
        }
        // A downward drag from the top toolbar can move the whole iPad
        // window. Use the bottom action and check that the window stays put.
        let frame = app.frame
        let options = app.buttons["More options"]
        let from = options.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        from.press(forDuration: 0.45, thenDragTo: from.withOffset(CGVector(dx: 0, dy: -180)),
                   withVelocity: 260, thenHoldForDuration: 0.25)
        XCTAssertEqual(app.frame, frame)
        require(app.staticTexts["Options hidden"])
        XCTAssertFalse(close.exists)
        tap(options)
        tap(close)
        require(app.staticTexts["Options hidden"])
        require(app.staticTexts["Pins 1"])
        capture("Restored after dismissal")
    }

    func testToolbarCommands() {
        let tablet = UIDevice.current.userInterfaceIdiom == .pad
        for enabled in [false, true] {
            let app = launch("toolbarCommands", test: enabled ? #function : "toolbarBaseline", omitToolbar: !enabled)
            require(app.buttons["Pin stop"])
            // The keyboard creates the main menu lazily. Neither chord
            // should hide the editor toolbar on these mobile layouts.
            app.typeKey("t", modifierFlags: [.command, .option])
            app.typeKey("t", modifierFlags: [.command, .control])
            require(app.buttons["Pin stop"])
            tap(app.buttons["Inspect commands"])
            require(app.staticTexts[enabled ? "Registered Customize Toolbar…" : "No toolbar commands"])
            tap(app.buttons["Toolbar menu"])
            let dismiss = app.buttons["Dismiss menu"]
            let customize = app.buttons["Customize Toolbar…"]
            require(dismiss)
            if enabled && tablet {
                require(customize)
                capture("Registered commands")
                tap(customize)
                require(app.navigationBars["Customize"])
                require(app.staticTexts["Drag to remove items"])
                capture("Editor controls")
                tap(app.buttons["Done"].firstMatch)
                XCTAssertTrue(app.navigationBars["Customize"].waitForNonExistence(timeout: 5))
            } else {
                XCTAssertFalse(customize.exists)
                capture(enabled ? "Registered commands" : "Without toolbar commands")
                tap(dismiss)
            }
            if !tablet {
                tap(app.buttons["More"].firstMatch)
                require(app.buttons["Find stop"].firstMatch)
                if enabled { capture("Editor controls") }
            }
            tap(app.buttons["Find stop"].firstMatch)
            require(app.staticTexts["Pins 0, searches 1"])
            if enabled { capture("Editor action") }
        }
    }
}
