import XCTest

@MainActor
final class ShowcaseTests: XCTestCase {
    private let app = XCUIApplication()
    private var web: XCUIElement { app.webViews.firstMatch }

    private func open(_ page: String) {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        app.launchEnvironment["GLASS_TEST_PAGE"] = page
        app.launch()
        XCTAssertTrue(web.waitForExistence(timeout: 20))
    }

    private func item(_ label: String) -> XCUIElement {
        web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", label)).firstMatch
    }

    private func selected(_ label: String) {
        // A scene's tab panel and heading precede its tab and share its name.
        // WebKit exposes selected tabs and checked radio buttons differently.
        let choices = web.descendants(matching: .any)
            .matching(NSPredicate(format: "label == %@", label)).allElementsBoundByIndex
        XCTAssertTrue(choices.contains { $0.isSelected || ($0.value as? String) == "1" },
                      "No selected tab or checked picker named \(label)")
    }

    private func capture(_ state: String) {
        let screenshot = web.screenshot()
        let size = screenshot.image.size
        XCTAssertEqual(size.width / size.height, web.frame.width / web.frame.height, accuracy: 0.02)
        let image = XCTAttachment(screenshot: screenshot)
        image.name = "Aperture-" + state
        image.lifetime = .keepAlways
        add(image)
    }

    func testAperture() throws {
        open("aperture")
        XCTAssertTrue(item("Reset view").waitForExistence(timeout: 15))
        let lens = item("Movable glass lens")
        XCTAssertTrue(lens.waitForExistence(timeout: 5))
        let start = lens.frame
        capture("Whitewater")
        let origin = lens.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        origin.press(forDuration: 0.3, thenDragTo: origin.withOffset(CGVector(dx: -72, dy: 58)))
        XCTAssertLessThan(lens.frame.midX, start.midX - 30)
        XCTAssertGreaterThan(lens.frame.midY, start.midY + 25)
        for name in ["Blue hour", "Regular", "Tile"] {
            item(name).tap()
            selected(name)
        }
        item("Lens settings").tap()
        let engine = web.staticTexts.matching(NSPredicate(format: "label CONTAINS 'WebGL 2' OR label CONTAINS 'WebGPU'")).firstMatch
        XCTAssertTrue(engine.waitForExistence(timeout: 10))
        let backend = engine.label
        let grid = web.switches["Show grid"]
        let before = try XCTUnwrap(grid.value as? String)
        grid.tap()
        XCTAssertNotEqual(before, try XCTUnwrap(grid.value as? String))
        item("Close settings").tap()
        capture("Blue-hour")
        item("Play motion").tap()
        item("Pause motion").tap()
        // The interface rotation notification can precede WebKit layout.
        // Require the new viewport before checking state or taking a frame.
        func waitForLayout(landscape: Bool) {
            let deadline = Date().addingTimeInterval(6)
            var last = CGRect.zero
            var stable = 0
            while Date() < deadline {
                let rect = web.frame
                if (rect.width > rect.height) == landscape && rect == last && !rect.isEmpty {
                    stable += 1
                    if stable == 3 { return }
                } else {
                    stable = 0
                }
                last = rect
                Thread.sleep(forTimeInterval: 0.1)
            }
            XCTFail("WebKit viewport did not settle after rotation: \(last)")
        }
        let portrait = web.frame.width
        XCUIDevice.shared.orientation = .landscapeLeft
        defer { XCUIDevice.shared.orientation = .portrait }
        waitForLayout(landscape: true)
        let landscape = web.frame.width
        XCTAssertGreaterThan(landscape, portrait)
        selected("Blue hour")
        selected("Regular")
        selected("Tile")
        capture("Landscape")
        XCUIDevice.shared.orientation = .portrait
        waitForLayout(landscape: false)
        XCTAssertEqual(web.frame.width, portrait, accuracy: 1)
        item("Reset view").tap()
        for name in ["Whitewater", "Clear", "Circle"] { selected(name) }
        XCTAssertEqual(lens.frame.midX, start.midX, accuracy: 2)
        XCTAssertEqual(lens.frame.midY, start.midY, accuracy: 2)
        print("Showcase verified Aperture \(backend) width \(portrait) to \(landscape)")
    }

    func testDeviceReplay() throws {
        open("device")
        let run = web.buttons["Run checks"]
        XCTAssertTrue(run.waitForExistence(timeout: 20))
        run.tap()
        XCTAssertTrue(web.buttons["Run again"].waitForExistence(timeout: 90))
        let slider = web.sliders.firstMatch
        XCTAssertTrue(slider.waitForExistence(timeout: 10))
        if !slider.isHittable { web.swipeUp() }
        let knob = slider.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        knob.press(forDuration: 0.2, thenDragTo: slider.coordinate(withNormalizedOffset: CGVector(dx: 0.8, dy: 0.5)))
        if !item("View report").isHittable { web.swipeUp() }
        item("View report").tap()
        let text = try XCTUnwrap(item("Device report").value as? String)
        let data = Data(text.utf8)
        let report = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        print("DeviceJSON " + text.replacingOccurrences(of: "\n", with: ""))
        XCTAssertEqual(report["secure"] as? Bool, true)
        let opaque = try XCTUnwrap(report["opaque"] as? [String: Bool])
        XCTAssertEqual(opaque["canvasHidden"], true)
        XCTAssertEqual(opaque["inputChanged"], true)
        var checked = ["opaque"]
        for backend in ["WebGL 2", "WebGPU"] {
            let result = try XCTUnwrap(report[backend] as? [String: Any])
            // WebKit on the simulator can expose navigator.gpu and no
            // adapter. Report that limit separately. Any other error fails.
            if backend == "WebGPU",
               result["error"] as? String == "WebGPU is present, but the browser offered no compatible graphics adapter." {
                print("WebGPU untested on simulator (no compatible adapter)")
                continue
            }
            XCTAssertNil(result["error"])
            XCTAssertEqual(result["resume"] as? Bool, true)
            XCTAssertEqual((result["cases"] as? [Any])?.count, 6)
            XCTAssertEqual((result["readbackMs"] as? [Double])?.count, 30)
            XCTAssertEqual(result["idleDraws"] as? Int, 0)
            XCTAssertEqual(result["loss"] as? String, "Restored")
            checked.append(backend)
        }
        print("Showcase verified device \(checked.joined(separator: ", "))")
    }
}
