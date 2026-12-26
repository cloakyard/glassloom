// Exercise native controls through actual XCTest events. The app supplies
// visible binding summaries, never programmatic taps or fabricated gestures.
import XCTest
import UIKit

final class CatalogTests: XCTestCase {
    private func launch(_ page: String, test: String = #function) -> XCUIApplication {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["CATALOG_PAGE"] = page
        app.launchEnvironment["CATALOG_TEST_CASE"] = String(test.prefix { $0 != "(" })
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        return app
    }

    private func require(_ element: XCUIElement, file: StaticString = #filePath, line: UInt = #line) {
        if element.exists { return }
        XCTAssertTrue(element.waitForExistence(timeout: 6), "Missing \(element)", file: file, line: line)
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

    private func tap(_ element: XCUIElement, file: StaticString = #filePath, line: UInt = #line) {
        require(element, file: file, line: line)
        element.tap()
    }

    @discardableResult private func capture(_ name: String) -> XCUIScreenshot {
        let image = XCUIScreen.main.screenshot()
        let shot = XCTAttachment(screenshot: image)
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
        return image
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

    func testFileImporter() {
        let app = launch("formActions")
        tap(app.buttons["Import notes"])
        // First launch starts the system file provider in a fresh simulator.
        let cancel = app.buttons["Cancel"].firstMatch
        XCTAssertTrue(cancel.waitForExistence(timeout: 25))
        capture("File picker")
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
}
