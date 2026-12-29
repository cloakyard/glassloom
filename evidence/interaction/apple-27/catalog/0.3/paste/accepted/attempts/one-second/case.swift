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
        // Provider completion can follow the gesture. Check for a late
        // duplicate before allowing a subsequent tap to change the count.
        func expectSingleDelivery() {
            let first = app.staticTexts["Pastes 1, matches 1"]
            let changed = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"),
                                                     object: first)
            changed.isInverted = true
            wait(for: [changed], timeout: 1.0)
            XCTAssertTrue(first.exists)
        }
        let center = paste.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        center.press(forDuration: 0.6, thenDragTo: center.withOffset(CGVector(dx: 0, dy: 182)),
                     withVelocity: 180, thenHoldForDuration: 0.2)
        expectSingleDelivery()
        capture("Released outside")
        paste.press(forDuration: 0.6)
        expectSingleDelivery()
        capture("Held inside")
        paste.tap()
        require(app.staticTexts["Pastes 2, matches 2"])
        capture("Repeated delivery")
    }
