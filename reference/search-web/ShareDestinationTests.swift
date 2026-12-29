import XCTest

final class ShareTests: XCTestCase {
    @MainActor
    func testShare() {
        continueAfterFailure = false
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .portrait
        app.launch()
        let web = app.webViews.firstMatch
        let open = web.buttons["Share route"].firstMatch
        let choose = web.buttons["Choose…"].firstMatch
        let outside = app.otherElements["PopoverDismissRegion"].firstMatch
        let files = app.cells["Save to Files"].firstMatch
        let save = app.buttons["DOCPicker.actionButton"].firstMatch
        let cancel = app.buttons["DOCPicker.dismissButton"].firstMatch

        func require(_ button: XCUIElement, _ seconds: Double = 8) {
            XCTAssertTrue(button.waitForExistence(timeout: seconds), app.debugDescription)
            XCTAssertTrue(button.isHittable, app.debugDescription)
        }
        func launch() {
            require(open)
            open.tap()
            require(choose)
            XCTAssertTrue(choose.isEnabled)
            choose.tap()
            require(files, 16)
            let header = app.navigationBars["UIActivityContentView"].firstMatch
            XCTAssertTrue(header.waitForExistence(timeout: 5))
            print("Share header \(header.frame)")
            XCTAssertEqual(app.otherElements["LP.CaptionBar.BottomCaption"].firstMatch.label, "Lagoon")
        }
        func dismiss() {
            XCTAssertTrue(outside.waitForExistence(timeout: 4))
            outside.coordinate(withNormalizedOffset: CGVector(dx: 0.85, dy: 0.12)).tap()
            XCTAssertTrue(outside.waitForNonExistence(timeout: 5))
        }
        func receipt(_ text: String) {
            XCTAssertTrue(web.staticTexts[text].firstMatch.waitForExistence(timeout: 10),app.debugDescription)
            XCTAssertTrue(open.isHittable)
            XCTAssertFalse(choose.exists)
        }
        XCTAssertTrue(open.waitForExistence(timeout: 25), app.debugDescription)
        receipt("Failed 1")
        let check = app.buttons["Check permission"].firstMatch
        require(check)
        check.tap()
        XCTAssertTrue(web.staticTexts["Policy checked"].firstMatch.waitForExistence(timeout: 6))
        XCTAssertFalse(files.exists)
        launch()
        dismiss()
        receipt("Cancelled 2")
        launch()
        files.tap()
        require(cancel,16)
        cancel.tap()
        if files.waitForExistence(timeout: 3) { dismiss() }
        receipt("Cancelled 3")
        launch()
        files.tap()
        require(save,16)
        let location = app.frame.width < 600 ? "On My iPhone" : "On My iPad"
        XCTAssertTrue(app.staticTexts[location].firstMatch.waitForExistence(timeout: 4))
        print("Share destination \(location)")
        save.tap()
        receipt("HandedOff 4")
        let docs = XCUIApplication(bundleIdentifier: "com.apple.DocumentsApp")
        docs.activate()
        XCTAssertTrue(docs.wait(for:.runningForeground,timeout:8))
        app.activate()
        XCTAssertTrue(app.wait(for:.runningForeground,timeout:8))
        receipt("HandedOff 4")
        open.tap()
        require(choose)
        web.buttons["Cancel"].firstMatch.tap()
        receipt("Cancelled 5")
    }
}
