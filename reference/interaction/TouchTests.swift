import UIKit
import XCTest

final class TouchTests: XCTestCase {
    // Kept separate from the six drags with strict timing checks on OS 27.
    func testStudyLight() { study("light") }
    func testStudyDark() { study("dark") }
    func testMenuLight() { menu("light") }
    func testMenuDark() { menu("dark") }
    func testTabsLight() { tabs("light") }
    func testTabsDark() { tabs("dark") }
    func testTabTurnsLight() { tabs("light", turns: true) }
    func testTabTurnsDark() { tabs("dark", turns: true) }
    func testSlidersLight() { sliders("light") }
    func testSlidersDark() { sliders("dark") }
    func testSliderRetapsLight() { sliderRetaps("light") }
    func testSliderRetapsDark() { sliderRetaps("dark") }

    func testPickerLight() { picker("light") }
    func testPickerDark() { picker("dark") }

    func testPickerValidationLight() { picker("light", validation: true) }
    func testPickerValidationDark() { picker("dark", validation: true) }

    private func picker(_ appearance: String, validation: Bool = false) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_PICKER"] = "1"
        if validation { app.launchEnvironment["GLASS_PICKER_VALIDATION"] = "1" }
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let buttons = app.segmentedControls.buttons
        let near = buttons["Near"].firstMatch, far = buttons["Far"].firstMatch
        guard near.waitForExistence(timeout: 15) else { return XCTFail("No segmented picker") }
        let center = CGVector(dx: 0.5, dy: 0.5)
        let speeds: [XCUIGestureVelocity] = validation ? [140, 270, 420] : [180, 100, 360]
        for speed in speeds {
            for (start, end) in [(near, far), (far, near)] {
                XCTAssertTrue(start.isSelected)
                start.coordinate(withNormalizedOffset: center)
                    .press(forDuration: 0.65, thenDragTo: end.coordinate(withNormalizedOffset: center),
                           withVelocity: speed, thenHoldForDuration: 0.5)
                XCTAssertTrue(end.isSelected)
            }
        }
    }

    private func sliderRetaps(_ appearance: String) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_SLIDER_RETAPS"] = "1"
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let slider = app.sliders["Distance"]
        guard slider.waitForExistence(timeout: 15), slider.isHittable else {
            return XCTFail("Missing slider")
        }
        let label = app.staticTexts["Actions 0, selection 0, value 50"]
        XCTAssertTrue(label.exists)
        // At 50% the current thumb and the accessibility frame have
        // the same center. Keep a long hold as the full-lift reference.
        for taps in [0, 1, 2, 3, 2, 3] {
            switch taps {
            case 0: slider.press(forDuration: 0.7)
            case 1: slider.tap()
            case 2: slider.doubleTap()
            default: slider.tap(withNumberOfTaps: 3, numberOfTouches: 1)
            }
            Thread.sleep(forTimeInterval: 0.85)
            XCTAssertTrue(label.exists)
            print("Slider taps", taps, slider.frame, label.label)
        }
    }

    func testPresentationsLight() { presentations("light") }
    func testPresentationsDark() { presentations("dark") }

    func testHandoffLight() { handoff("light") }
    func testHandoffDark() { handoff("dark") }

    private func handoff(_ appearance: String) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_HANDOFF"] = "1"
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let stepper = app.steppers.firstMatch
        let button = app.buttons["scrolling"].firstMatch
        let fixed = app.buttons["fixed"].firstMatch
        guard stepper.waitForExistence(timeout: 10), button.isHittable, fixed.isHittable else {
            return XCTFail("Missing scroll controls")
        }
        let status = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Actions '")).firstMatch
        let origin = app.coordinate(withNormalizedOffset: .zero)
        let start = button.frame.midY
        func center(_ control: XCUIElement) -> XCUICoordinate {
            let frame = control.frame
            return origin.withOffset(CGVector(dx: frame.midX, dy: frame.midY))
        }
        let face = center(button), plus = center(stepper.buttons["Increment"])
        let minus = center(stepper.buttons["Decrement"])
        func report(_ label: String) {
            Thread.sleep(forTimeInterval: 0.55)
            print("Handoff", label, "scroll", start - button.frame.midY, status.label)
        }
        func vertical(_ point: XCUICoordinate, _ hold: TimeInterval, velocity: XCUIGestureVelocity = 300) {
            point.press(forDuration: hold, thenDragTo: point.withOffset(CGVector(dx: 0, dy: -148)),
                        withVelocity: velocity, thenHoldForDuration: 0.7)
            report("up")
            // Reset with a real downward swipe on blank content. Every
            // following probe must start with the controls back at the top.
            let blank = origin.withOffset(CGVector(dx: 42, dy: start - 130))
            blank.press(forDuration: 0.1, thenDragTo: blank.withOffset(CGVector(dx: 0, dy: 208)),
                        withVelocity: 450, thenHoldForDuration: 0.35)
            report("reset")
            XCTAssertEqual(button.frame.midY, start, accuracy: 1)
        }
        // Use the same XCTest event sequences on both sides of the
        // scrolling boundary. Keep the coordinate taps as a separate probe.
        for target in [fixed, button] {
            target.doubleTap()
            report("element double")
            target.tap(withNumberOfTaps: 3, numberOfTouches: 1)
            report("element triple")
            target.press(forDuration: 0.22)
            report("short hold")
        }
        face.tap()
        report("tap")
        face.doubleTap()
        report("double")
        face.press(forDuration: 0.72)
        report("hold")
        for hold in [0.08, 0.72] {
            vertical(face, hold)
            face.doubleTap()
            report("recovery")
        }
        for (point, other) in [(plus, minus), (minus, plus)] {
            point.tap()
            report("tap")
            point.doubleTap()
            report("double")
            point.press(forDuration: 1.35)
            report("hold")
            for hold in [0.12, 1.35] {
                point.press(forDuration: hold, thenDragTo: other, withVelocity: 250, thenHoldForDuration: 1.2)
                report("cross")
            }
            // Keep the initial dwell fixed while changing the time to
            // cross 10 pt. Then vary dwell at the original drag speed.
            let drags: [(TimeInterval, XCUIGestureVelocity)] = [(0.08, 300), (0.08, 75), (0.22, 300), (1.35, 300)]
            for (hold, velocity) in drags {
                vertical(point, hold, velocity: velocity)
                point.tap()
                report("recovery")
            }
        }
    }

    func testStepperLight() { stepper("light") }
    func testStepperDark() { stepper("dark") }

    private func stepper(_ appearance: String) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_STEPPER"] = "1"
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let control = app.steppers.firstMatch
        guard control.waitForExistence(timeout: 10) else { return XCTFail("Missing stepper") }
        func point(_ name: String) -> XCUICoordinate {
            let box = control.buttons[name].frame
            return app.coordinate(withNormalizedOffset: .zero)
                .withOffset(CGVector(dx: box.midX, dy: box.midY))
        }
        let plus = point("Increment"), minus = point("Decrement")
        plus.tap()
        XCTAssertTrue(app.staticTexts["Quantity 1"].waitForExistence(timeout: 3))
        minus.press(forDuration: 0.36)
        XCTAssertTrue(app.staticTexts["Quantity 0"].waitForExistence(timeout: 3))
        for (origin, other) in [(plus, minus), (minus, plus)] {
            origin.press(forDuration: 5.25)
            origin.press(forDuration: 0.2, thenDragTo: other, withVelocity: 350, thenHoldForDuration: 1.2)
            origin.press(forDuration: 1.4, thenDragTo: other, withVelocity: 350, thenHoldForDuration: 1.2)
            origin.press(forDuration: 1.4, thenDragTo: origin.withOffset(CGVector(dx: 0, dy: -125)),
                         withVelocity: 350, thenHoldForDuration: 1.2)
        }
        Thread.sleep(forTimeInterval: 0.5)
    }

    func testButtonsLight() { buttons("light") }
    func testButtonsDark() { buttons("dark") }

    func testExitsLight() { buttons("light", exits: true) }
    func testExitsDark() { buttons("dark", exits: true) }

    func testRetapsLight() { buttons("light", retaps: true) }
    func testRetapsDark() { buttons("dark", retaps: true) }

    private let dwellMs = [50, 95, 155, 230, 350, 500]
    func testDwellLight() { buttons("light", holds: dwellMs) }
    func testDwellDark() { buttons("dark", holds: dwellMs) }

    // Interleave short and long holds so timing is independent of row order.
    private let transitionMs = [155, 75, 205, 115, 175, 135]
    func testTransitionsLight() { buttons("light", holds: transitionMs) }
    func testTransitionsDark() { buttons("dark", holds: transitionMs) }

    private func buttons(_ appearance: String, retaps: Bool = false, holds: [Int] = [], exits: Bool = false) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_BUTTONS"] = "1"
        if !holds.isEmpty {
            app.launchEnvironment["GLASS_TOUCH_DWELL"] = holds.map { String($0) }.joined(separator: ",")
        }
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let status = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Actions '")).firstMatch
        guard status.waitForExistence(timeout: 10) else { return XCTFail("Missing action count") }
        for title in ["Go", "Soundings", "Save selected locations"] {
            if exits && title != "Soundings" { continue }
            let button = app.buttons[title].firstMatch
            guard button.isHittable else { return XCTFail("Missing \(title)") }
            let frame = button.frame
            if !holds.isEmpty {
                // Read the actual duration from the event log. Simulator
                // timing can differ substantially from the request.
                for ms in holds {
                    let duration = Double(ms) / 1000
                    button.press(forDuration: duration)
                    Thread.sleep(forTimeInterval: 0.55)
                    print("Dwell", title, frame, duration, status.label)
                }
                continue
            }
            if retaps {
                for amount in [1, 2, 3] {
                    switch amount {
                    case 1: button.tap()
                    case 2: button.doubleTap()
                    default: button.tap(withNumberOfTaps: 3, numberOfTouches: 1)
                    }
                    Thread.sleep(forTimeInterval: 0.85)
                    print("Retap", title, frame, "tap count", amount, status.label)
                }
                continue
            }
            let center = button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
            func drag(_ dx: CGFloat, _ dy: CGFloat, dwell: TimeInterval = 0.5) {
                center.press(forDuration: dwell, thenDragTo: center.withOffset(CGVector(dx: dx, dy: dy)),
                             withVelocity: 225, thenHoldForDuration: 0.45)
                Thread.sleep(forTimeInterval: 0.5)
                print("Button study", title, frame, dx, dy, status.label)
            }
            if exits {
                // Compare two holds on the same travel paths. Anchor
                // distances at the resting accessibility frame.
                let sign: CGFloat = appearance == "light" ? 1 : -1
                for dwell in [0.2, 0.54] {
                    drag(sign * 15, 0, dwell: dwell)
                    for beyond: CGFloat in [36, 56, 64] {
                        drag(sign * (frame.width / 2 + beyond), 0, dwell: dwell)
                    }
                }
                continue
            }
            drag(15, 0)
            for distance: CGFloat in [6, 18, 32, 44, 56] {
                let sign: CGFloat = appearance == "light" ? 1 : -1
                drag(sign * (frame.width / 2 + distance), 0)
            }
            drag(0, -frame.height / 2 - 32)
            drag(frame.width / 2 + 40, -frame.height / 2 - 20)
        }
    }

    private func presentations(_ appearance: String) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_PRESENTATIONS"] = "1"
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        func tap(_ name: String) {
            let button = app.buttons[name].firstMatch
            guard button.waitForExistence(timeout: 10) else { return XCTFail("Missing \(name)") }
            print("Presentation", name, button.frame)
            button.tap()
        }
        tap("Open sheet")
        let stepper = app.steppers.firstMatch
        guard stepper.waitForExistence(timeout: 10) else { return XCTFail("Missing stepper") }
        print("Presentation stepper", stepper.frame)
        stepper.coordinate(withNormalizedOffset: CGVector(dx: 1, dy: 0.5))
            .withOffset(CGVector(dx: -22, dy: 0)).tap()
        let title = app.staticTexts["Level 3"].firstMatch
        guard title.waitForExistence(timeout: 5) else { return XCTFail("Stepper did not increment") }
        // Pull slightly, pause, then release. Regular width may use a centred form.
        print("Presentation before pull", title.frame)
        let origin = title.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        origin.press(forDuration: 0.4, thenDragTo: origin.withOffset(CGVector(dx: 0, dy: 42)),
                     withVelocity: 85, thenHoldForDuration: 0.45)
        print("Presentation after pull", title.frame)
        tap("Done")
        let saved = app.staticTexts["Saved 3"].firstMatch
        XCTAssertTrue(saved.waitForExistence(timeout: 5))
        tap("Open alert")
        tap("Keep")
        XCTAssertTrue(saved.waitForExistence(timeout: 5))
        tap("Open cover")
        tap("Close cover")
        XCTAssertTrue(saved.waitForExistence(timeout: 5))
        tap("Open alert")
        tap("Reset")
        XCTAssertTrue(app.staticTexts["Saved 0"].firstMatch.waitForExistence(timeout: 5))
        Thread.sleep(forTimeInterval: 0.6)
    }

    private func sliders(_ appearance: String) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_SLIDERS"] = "1"
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let smooth = app.sliders["Continuous"], stepped = app.sliders["Stepped"]
        let values = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Values '")).firstMatch
        guard smooth.waitForExistence(timeout: 15), stepped.exists, values.exists else {
            return XCTFail("Missing slider study in \(app.debugDescription)")
        }
        print("Slider targets", smooth.frame, stepped.frame)
        func point(_ slider: XCUIElement, _ dx: CGFloat) -> XCUICoordinate {
            slider.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
                .withOffset(CGVector(dx: dx, dy: 0))
        }
        func report(_ name: String) {
            Thread.sleep(forTimeInterval: 0.5)
            print("Slider result", name, values.label)
        }
        func drag(_ slider: XCUIElement, _ from: CGFloat, _ to: CGFloat, _ speed: XCUIGestureVelocity) {
            point(slider, from).press(forDuration: 0.5, thenDragTo: point(slider, to),
                                      withVelocity: speed, thenHoldForDuration: 0.45)
        }
        point(smooth, 0).press(forDuration: 0.7)
        report("hold")
        XCTAssertEqual(values.label, "Values 500 0")
        drag(smooth, 10, 164, 100)
        report("beyond")
        drag(smooth, 108, -65, 620)
        report("return")
        point(smooth, 84).tap()
        report("rail-tap")
        point(smooth, -100).press(forDuration: 0.8)
        report("rail-hold")
        // Reaching the resting centre of the opposite cap can leave the
        // native binding one detent short. Pull past the rail, then
        // re-grip the settled end for the reverse stroke.
        drag(stepped, -108, 166, 75)
        report("steps")
        XCTAssertTrue(values.label.hasSuffix(" 4"))
        drag(stepped, 108, -166, 560)
        report("steps-return")
        XCTAssertTrue(values.label.hasSuffix(" 0"))
    }

    private func tabs(_ appearance: String, turns: Bool = false) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_TABS"] = "1"
        if turns { app.launchEnvironment["GLASS_TOUCH_TAB_TURNS"] = "1" }
        let labels = turns ? ["Map", "Destinations", "Pins"] : ["Map", "Routes", "Saved"]
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        // The iPad top bar can have a different accessibility hierarchy.
        let tabs = labels.map { label in
            app.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
        }
        for tab in tabs {
            guard tab.waitForExistence(timeout: 15), tab.isHittable else {
                return XCTFail("Missing tab in \(app.debugDescription)")
            }
            print("Tab target", tab.label, tab.frame)
        }
        let points = tabs.map { $0.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)) }
        func report(_ action: String) {
            Thread.sleep(forTimeInterval: 0.55)
            let page = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Current '")).firstMatch
            XCTAssertTrue(page.exists)
            print("Tab result", action, page.label)
        }
        points[1].tap()
        XCTAssertTrue(app.staticTexts["Current " + labels[1]].waitForExistence(timeout: 5))
        report("tap")
        points[1].press(forDuration: 0.8)
        report("hold")
        // Record the actual result, including platforms that leave a
        // drag on its original tab. Do not force a selection in the app.
        points[1].press(forDuration: 0.5, thenDragTo: points[2], withVelocity: 85, thenHoldForDuration: 0.4)
        report("forward")
        points[2].press(forDuration: 0.5, thenDragTo: points[0], withVelocity: 140, thenHoldForDuration: 0.4)
        report("return")
        points[2].tap()
        XCTAssertTrue(app.staticTexts["Current " + labels[2]].waitForExistence(timeout: 5))
        report("last")
        // Let the finger leave each end of the bar without crossing the
        // screen edge. Hold long enough to separate resistance from speed.
        func pull(_ index: Int, _ direction: CGFloat, _ name: String) {
            let x = tabs[index].frame.midX
            let end = min(app.frame.maxX - 16, max(app.frame.minX + 16, x + direction * 80))
            let target = points[index].withOffset(CGVector(dx: end - x, dy: 0))
            points[index].press(forDuration: 0.45, thenDragTo: target, withVelocity: 105,
                                thenHoldForDuration: 0.6)
            report(name)
        }
        pull(2, 1, "right-edge")
        points[0].tap()
        XCTAssertTrue(app.staticTexts["Current Map"].waitForExistence(timeout: 5))
        report("first")
        pull(0, -1, "left-edge")
        // Freeze the magnifier partway across each label. Use measured
        // centers because the tablet tabs have different widths.
        func pause(_ source: Int, _ fraction: CGFloat, _ name: String) {
            let span = tabs[1 - source].frame.midX - tabs[source].frame.midX
            let destination = points[source].withOffset(CGVector(dx: span * fraction, dy: 0))
            points[source].press(forDuration: 0.45, thenDragTo: destination,
                                 withVelocity: 65, thenHoldForDuration: 0.7)
            report(name)
        }
        pause(0, 1/3, "before-crossing")
        pause(0, 2/3, "after-crossing")
        // The original pauses sit outside the width transition. Approach
        // the same two interior positions from opposite sides to reveal
        // whether the lifted width or tint depends on the starting tab.
        pause(1, 0.4, "reverse-near")
        pause(1, 0.6, "reverse-far")
        pause(0, 0.4, "forward-near")
        pause(0, 0.6, "forward-far")

        // The first sweeps differ in both distance and velocity. Traverse
        // the same two slots in both directions before comparing lag.
        points[0].tap()
        report("reset-map")
        func sweep(_ from: Int, _ to: Int, _ speed: XCUIGestureVelocity,
                   _ hold: TimeInterval, _ name: String) {
            points[from].press(forDuration: 0.45, thenDragTo: points[to],
                               withVelocity: speed, thenHoldForDuration: hold)
            report(name)
        }
        sweep(0, 2, 140, 0.4, "sweep-forward")
        sweep(2, 0, 140, 0.4, "sweep-back")
        // A fast lift leaves the visual spring behind the contact. Check
        // the committed destination without waiting for the lens to settle.
        sweep(0, 2, 360, 0, "flick-forward")
        sweep(2, 0, 360, 0, "flick-back")
        // Repeat the short stroke to recover samples lost to video frame
        // drops. Bracket it with two speeds outside the calibration set.
        sweep(0, 2, 240, 0, "medium-forward")
        sweep(2, 0, 240, 0, "medium-back")
        sweep(0, 2, 360, 0, "repeat-forward")
        sweep(2, 0, 360, 0, "repeat-back")
        sweep(0, 2, 520, 0, "fast-forward")
        sweep(2, 0, 520, 0, "fast-back")

        // Isolate a stationary press on another destination from a drag.
        // On the tablet the first pair changes width in both directions.
        for (index, name) in [(1, "press-next"), (0, "press-back"),
                              (2, "press-last"), (0, "press-first")] {
            points[index].press(forDuration: 0.8)
            report(name)
        }
        guard turns else { return }
        // Press a different tab and change course while the rim is still
        // catching up. The last two continue in the original direction.
        func turn(_ from: Int, _ to: Int, _ pause: TimeInterval, _ name: String) {
            points[from].press(forDuration: pause, thenDragTo: points[to],
                               withVelocity: 520, thenHoldForDuration: 0)
            report(name)
        }
        turn(2, 0, 0.06, "turn-home")
        turn(2, 1, 0.12, "turn-middle")
        turn(0, 2, 0.08, "turn-right")
        turn(0, 2, 0.06, "turn-end")
        turn(0, 1, 0.12, "turn-center")
        turn(2, 0, 0.08, "turn-left")
        turn(1, 2, 0.06, "continue-right")
        turn(1, 0, 0.06, "continue-left")
    }

    private func menu(_ appearance: String) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        app.launchEnvironment["GLASS_TOUCH_MENU"] = "1"
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let trigger = app.descendants(matching: .any)["layers"]
        func row(_ title: String) -> XCUIElement {
            app.descendants(matching: .any).matching(
                NSPredicate(format: "label == %@", title)).firstMatch
        }
        let choice = row("Relief")
        guard trigger.waitForExistence(timeout: 15) else { return XCTFail("Missing menu trigger") }
        let anchor = trigger.frame
        let center = trigger.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        trigger.tap()
        guard choice.waitForExistence(timeout: 5) else { return XCTFail("Menu did not open") }
        // Resolve targets while visible. The transient command nodes
        // disappear on dismissal and cannot anchor the next gesture.
        let terrain = row("Terrain"), reset = row("Reset")
        let contours = row("Contours"), disabled = row("Satellite")
        guard terrain.exists, reset.exists, contours.exists, disabled.exists, !disabled.isEnabled else {
            return XCTFail("Missing menu commands or enabled Satellite")
        }
        let contoursY = contours.frame.midY
        let unavailable = CGVector(dx: disabled.frame.midX - anchor.midX, dy: disabled.frame.midY - anchor.midY)
        let target = CGVector(dx: terrain.frame.midX - anchor.midX, dy: terrain.frame.midY - anchor.midY)
        let beyond = CGVector(dx: target.dx, dy: reset.frame.maxY + 60 - anchor.midY)
        print("Menu frames", appearance, anchor, contours.frame, choice.frame, terrain.frame, disabled.frame, reset.frame)
        let outside = app.coordinate(withNormalizedOffset: CGVector(dx: 0.18, dy: 0.8))
        outside.tap()
        XCTAssertTrue(app.staticTexts["Selected None"].waitForExistence(timeout: 5))
        trigger.tap()
        guard choice.waitForExistence(timeout: 5) else { return XCTFail("Menu did not reopen") }
        choice.tap()
        XCTAssertTrue(app.staticTexts["Selected Relief"].waitForExistence(timeout: 5))
        // Distinguish an actual selection from retaining the previous
        // command. Some hosts leave the menu open after an outside lift.
        func drag(_ name: String, to offset: CGVector, fromRow: Bool = false, quick: Bool = false) {
            let start: XCUICoordinate
            if fromRow {
                trigger.tap()
                guard choice.waitForExistence(timeout: 5) else { return XCTFail("Missing menu on row slide") }
                start = choice.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
            } else {
                start = center
            }
            // Resolve against the application. The trigger is occluded
            // while the menu is open and its accessibility node can move.
            let end = app.coordinate(withNormalizedOffset: .zero).withOffset(
                CGVector(dx: anchor.midX + offset.dx, dy: anchor.midY + offset.dy))
            start.press(forDuration: quick ? 0.12 : 0.75, thenDragTo: end,
                        withVelocity: quick ? 480 : 90, thenHoldForDuration: quick ? 0 : 0.45)
            Thread.sleep(forTimeInterval: 0.9)
            let open = choice.exists
            if open { outside.tap() }
            let result = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", "Selected ")).firstMatch
            guard result.waitForExistence(timeout: 5) else { return XCTFail("Missing selection after drag") }
            print("Menu result", appearance, name, "remained open", open, result.label)
        }
        drag("beyond", to: beyond)
        drag("terrain", to: target)
        drag("disabled", to: unavailable)
        drag("row-disabled", to: unavailable, fromRow: true)
        drag("row-beyond", to: beyond, fromRow: true)
        let first = CGVector(dx: target.dx, dy: contoursY - anchor.midY)
        drag("row-up", to: first, fromRow: true, quick: true)
        drag("quick-terrain", to: target, quick: true)
    }

    private func study(_ appearance: String) {
        let app = XCUIApplication()
        app.launchEnvironment["GLASS_TOUCH_APPEARANCE"] = appearance
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let button = app.buttons["Soundings"]
        guard button.waitForExistence(timeout: 15) else { return XCTFail("No controls") }
        func point(_ control: XCUIElement, _ x: CGFloat = 0.5) -> XCUICoordinate {
            control.coordinate(withNormalizedOffset: CGVector(dx: x, dy: 0.5))
        }
        func drag(_ from: XCUICoordinate, _ dx: CGFloat, _ dy: CGFloat = 0,
                  speed: XCUIGestureVelocity = 80, hold: TimeInterval = 0.5) {
            from.press(forDuration: 0.5, thenDragTo: from.withOffset(CGVector(dx: dx, dy: dy)),
                       withVelocity: speed, thenHoldForDuration: hold)
        }
        button.tap()
        drag(point(button), 19)
        drag(point(button), 140, -45)
        let picker = app.segmentedControls.buttons
        let near = picker["Near"].firstMatch, far = picker["Far"].firstMatch
        // Keep first use and repeat use in the same movie. The first
        // appearance of a lifted lens can miss a presentation interval.
        for _ in 0..<2 {
            drag(point(near), 168)
            XCTAssertTrue(far.isSelected)
            drag(point(far), -168)
            XCTAssertTrue(near.isSelected)
        }
        picker["Mid"].firstMatch.press(forDuration: 0.55)
        XCTAssertTrue(picker["Mid"].firstMatch.isSelected)

        let slider = app.sliders.firstMatch
        // The previous release can move the thumb well outside the
        // original hit area. Read the native percentage before each drag.
        // The 37 pt resting cap travels 215 pt inside the 252 pt rail.
        func grip(_ value: String?) -> XCUICoordinate? {
            guard let label = value, label.hasSuffix("%"),
                  let percent = Double(label.dropLast()), (0...100).contains(percent) else {
                XCTFail("Missing slider percentage: \(String(describing: value))")
                return nil
            }
            return point(slider, (18.5 + 215 * CGFloat(percent) / 100) / 252)
        }
        // Keep the same 66 pt grip and immediate lift on both sides
        // of the earlier 240 pt/s flick. The touch log, not the XCTest
        // setting, determines the speed at the end of each stroke.
        for speed: XCUIGestureVelocity in [120, 320] {
            for dx: CGFloat in [66, -66] {
                let initial = slider.value as? String
                guard let start = grip(initial) else { return }
                drag(start, dx, speed: speed, hold: 0)
                // Give each release trace 600 ms plus scheduling headroom.
                Thread.sleep(forTimeInterval: 0.85)
                XCTAssertNotEqual(slider.value as? String, initial)
            }
        }

        let toggle = app.switches.firstMatch
        let left = point(toggle, 0.3), right = point(toggle, 0.7)
        drag(left, 34)
        XCTAssertEqual(toggle.value as? String, "1")
        drag(right, -34)
        XCTAssertEqual(toggle.value as? String, "0")
        // Pause near the midpoint to see when the rail switches colour.
        drag(left, 10)
        toggle.tap()
        Thread.sleep(forTimeInterval: 0.8)
    }

    @MainActor
    func testNativeGestures() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let button = app.buttons["Soundings"]
        XCTAssertTrue(button.waitForExistence(timeout: 10))
        let center = button.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        func drag(_ from: XCUICoordinate, _ to: XCUICoordinate) {
            from.press(forDuration: 0.65, thenDragTo: to, withVelocity: 180, thenHoldForDuration: 0.5)
        }
        drag(center, center.withOffset(CGVector(dx: 18, dy: 0)))
        XCTAssertTrue(app.staticTexts["Actions 1, selection 0, value 25"].exists)
        drag(center, center.withOffset(CGVector(dx: 100, dy: -45)))
        // On 27.3 the same excursion cancels on iPad, but still activates
        // the phone button. Keep checking that count through both drags.
        let actions = UIDevice.current.userInterfaceIdiom == .pad ? 1 : 2
        XCTAssertTrue(app.staticTexts["Actions \(actions), selection 0, value 25"].exists)

        let near = app.buttons["Near"].coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        let far = app.buttons["Far"].coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        drag(near, far)
        XCTAssertTrue(app.staticTexts["Actions \(actions), selection 2, value 25"].exists)

        let thumb = app.sliders["Distance"]
        let from = thumb.coordinate(withNormalizedOffset: CGVector(dx: 0.27, dy: 0.5))
        let to = thumb.coordinate(withNormalizedOffset: CGVector(dx: 0.77, dy: 0.5))
        drag(from, to)
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label MATCHES %@", "Actions \(actions), selection 2, value 7[0-9]")).firstMatch.exists)
        XCTAssertTrue(app.buttons["Far"].isSelected)
        let toggle = app.switches["Depth alerts"]
        XCTAssertTrue(toggle.waitForExistence(timeout: 3))
        let left = toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.3, dy: 0.5))
        let right = toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.7, dy: 0.5))
        XCTAssertEqual(toggle.value as? String, "0")
        drag(left, right.withOffset(CGVector(dx: 18, dy: 0)))
        XCTAssertEqual(toggle.value as? String, "1")
        drag(right, left.withOffset(CGVector(dx: -18, dy: 0)))
        XCTAssertEqual(toggle.value as? String, "0")
        Thread.sleep(forTimeInterval: 0.8)
    }
}
