import XCTest

final class SwipeAppearanceTests: XCTestCase {
    @MainActor
    func testActions() throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        for scheme in ["light", "dark"] {
            app.launchEnvironment["SCHEME"] = scheme
            app.launch()
            let web = app.webViews.firstMatch
            let face = web.buttons["Message"].firstMatch
            let text = app.staticTexts["Message"].firstMatch
            XCTAssertTrue(face.waitForExistence(timeout: 15))
            XCTAssertTrue(text.exists)
            let origin = app.coordinate(withNormalizedOffset: .zero)
            for browser in [false,true] {
                let row = browser ? face : text
                let y = row.frame.midY
                for leading in [false,true] {
                    let dx: CGFloat = leading ? 95 : -125
                    let point = origin.withOffset(CGVector(dx: app.frame.midX, dy: y))
                    point.press(forDuration: 0.12, thenDragTo: point.withOffset(CGVector(dx: dx, dy: 0)),
                                withVelocity: .slow, thenHoldForDuration: 0.35)
                    Thread.sleep(forTimeInterval: 0.8)
                    let name = [scheme, browser ? "web" : "native", leading ? "leading" : "trailing"].joined(separator: "-")
                    let screen = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
                    screen.name = name
                    screen.lifetime = .keepAlways
                    add(screen)
                    var frames: [String:[CGFloat]] = ["viewport":[app.frame.width,app.frame.height,y]]
                    let labels = leading ? ["Pin"] : ["Later","Flag"]
                    for label in labels {
                        let button = app.buttons[label].firstMatch
                        XCTAssertTrue(button.exists && button.isHittable && button.isEnabled, name + " " + label)
                        let box = button.frame
                        XCTAssertLessThan(abs(box.midY-y),10)
                        frames[label] = [box.minX,box.minY,box.width,box.height]
                    }
                    let attachment = XCTAttachment(data: try JSONEncoder().encode(frames), uniformTypeIdentifier: "public.json")
                    attachment.name = name + "-bounds"
                    attachment.lifetime = .keepAlways
                    add(attachment)
                    app.buttons[labels.last!].firstMatch.tap()
                    let result = browser ? (leading ? "Web pinned" : "Web flagged") : (leading ? "Pinned" : "Flagged")
                    if !app.staticTexts[result].firstMatch.waitForExistence(timeout: 3) {
                        XCTFail(result + " " + app.debugDescription)
                    }
                    Thread.sleep(forTimeInterval: 0.6)
                    for label in labels { XCTAssertFalse(app.buttons[label].firstMatch.exists) }
                }
            }
            app.terminate()
        }
    }
}
