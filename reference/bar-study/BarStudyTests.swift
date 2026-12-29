import XCTest

final class BarStudyTests: XCTestCase {
    @MainActor func testLight() throws { try study("light") }
    @MainActor func testDark() throws { try study("dark") }
    @MainActor func testMirrored() throws { try study("rtl") }

    @MainActor private func study(_ mode: String) throws {
        continueAfterFailure = false
        XCUIDevice.shared.orientation = .portrait
        let app = XCUIApplication()
        app.launchArguments = [mode]
        app.launchEnvironment["BAR_CONDITIONS"] = mode + ".json"
        app.launch()
        func element(_ label: String) -> XCUIElement {
            let predicate = NSPredicate(format: "label == %@", label)
            let row = app.descendants(matching: .any).matching(predicate).firstMatch
            if row.exists { return row }
            XCTAssertTrue(row.waitForExistence(timeout: 4), "Missing \(label) in \(app.debugDescription)")
            return row
        }
        func snapshot(_ name: String, bars: Bool = false) throws {
            Thread.sleep(forTimeInterval: 0.35)
            let labels = bars ? ["Write","Flag","Add","Begin","Pause","Finish"] : ["Inbox","Saved","Explore"]
            var items: [String: Any] = [:]
            func note(_ key: String, _ node: XCUIElement) {
                let f = node.frame
                items[key] = ["frame": [f.minX, f.minY, f.width, f.height],
                              "selected": node.isSelected, "enabled": node.isEnabled,
                              "value": node.value as? String ?? "", "type": node.elementType.rawValue] as [String: Any]
            }
            for label in labels { note(label, element(label)) }
            for (key, node) in [("navigationBar",app.navigationBars.firstMatch),
                                 ("toolbar",app.toolbars.firstMatch), ("tabBar",app.tabBars.firstMatch)]
                where node.exists { note(key, node) }
            let image = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
            image.name = mode + "-" + name
            image.lifetime = .keepAlways
            add(image)
            print("BAR_FRAME \(mode) \(name) " + String(data: try JSONSerialization.data(withJSONObject: items),
                                                         encoding: .utf8)!)
        }
        _ = element("Inbox panel")
        try snapshot("initial")
        element("Update").tap()
        _ = element("Restore")
        try snapshot("updated")
        element("Explore").tap()
        _ = element("Explore panel")
        try snapshot("selected")
        element("Restore").tap()
        _ = element("Update")
        try snapshot("restored")
        element("Saved").tap()
        _ = element("Saved panel")
        element("Show commands").tap()
        _ = element("Join")
        try snapshot("separate", bars: true)
        for label in ["Begin","Pause","Finish","Write","Flag","Add"] {
            element(label).tap()
            _ = element("Last action " + label)
        }
        element("Join").tap()
        _ = element("Split")
        try snapshot("joined", bars: true)
        element("Add").tap()
        element("Split").tap()
        _ = element("Join")
        try snapshot("split", bars: true)
    }
}
