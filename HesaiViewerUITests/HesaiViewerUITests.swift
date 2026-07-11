import XCTest

final class HesaiViewerUITests: XCTestCase {
    @MainActor
    func testViewerLaunchesInLandscape() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .landscapeLeft
        app.launchArguments = ["--synthetic-points"]
        app.launch()
        let active = app.otherElements["Point cloud active"].waitForExistence(timeout: 5)
        let pointCountVisible = app.staticTexts
            .matching(NSPredicate(format: "label CONTAINS 'Points: 200,000'"))
            .firstMatch.exists
        XCTAssertTrue(active)
        XCTAssertTrue(pointCountVisible)
        XCTAssertFalse(app.staticTexts.matching(
            NSPredicate(format: "label CONTAINS 'Packets:'")
        ).firstMatch.exists)
        XCTAssertFalse(app.staticTexts.matching(
            NSPredicate(format: "label CONTAINS 'Seq gaps:'")
        ).firstMatch.exists)
    }

    @MainActor
    func testSettingsExposeOnlyRequiredPointControls() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .landscapeLeft
        app.launchArguments = ["--synthetic-points"]
        app.launch()

        let settings = app.buttons["Point cloud settings"]
        XCTAssertTrue(settings.waitForExistence(timeout: 5))
        settings.tap()

        XCTAssertTrue(app.staticTexts["Point size"].waitForExistence(timeout: 2))
        XCTAssertTrue(app.descendants(matching: .any)["iPhone IP address"].exists)
        XCTAssertEqual(app.textFields["UDP port"].value as? String, "7505")
        XCTAssertEqual(app.sliders.count, 1)
        XCTAssertTrue(app.buttons.matching(
            NSPredicate(format: "label BEGINSWITH 'Active field,'")
        ).firstMatch.exists)
        XCTAssertTrue(app.buttons.matching(
            NSPredicate(format: "label == 'Active field, none'")
        ).firstMatch.exists)
        app.collectionViews.firstMatch.swipeUp(velocity: .slow)
        XCTAssertTrue(app.buttons.matching(
            NSPredicate(format: "label BEGINSWITH 'Color mode,'")
        ).firstMatch.exists)
        XCTAssertFalse(app.descendants(matching: .any)["Filter"].exists)
        XCTAssertFalse(app.descendants(matching: .any)["Selection"].exists)
    }

    @MainActor
    func testCancelRestoresPreviewedPointSize() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .landscapeLeft
        app.launchArguments = ["--synthetic-points"]
        app.launch()
        let settings = app.buttons["Point cloud settings"]
        XCTAssertTrue(settings.waitForExistence(timeout: 5))
        settings.tap()

        let slider = app.sliders["Point size"]
        XCTAssertTrue(slider.waitForExistence(timeout: 2))
        slider.adjust(toNormalizedSliderPosition: 0.8)
        let pointSizeValue = app.descendants(matching: .any)["Point size value"]
        XCTAssertTrue(pointSizeValue.waitForExistence(timeout: 2))
        XCTAssertNotEqual(pointSizeValue.value as? String, "2.0")
        XCTAssertNotEqual(settings.value as? String, "2.0")
        app.buttons["Cancel"].tap()

        XCTAssertTrue(settings.waitForExistence(timeout: 2))
        XCTAssertEqual(settings.value as? String, "2.0")
    }

    @MainActor
    func testHistogramMinimumHandleDragsDirectly() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .landscapeLeft
        app.launchArguments = ["--synthetic-points", "--active-field-x"]
        app.launch()
        let settings = app.buttons["Point cloud settings"]
        XCTAssertTrue(settings.waitForExistence(timeout: 5))
        settings.tap()

        let handle = app.descendants(matching: .any)["Minimum range handle"]
        let form = app.collectionViews.firstMatch
        form.swipeUp(velocity: .fast)
        XCTAssertTrue(handle.waitForExistence(timeout: 2))
        let originalValue = handle.value as? String
        let start = handle.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        let end = handle.coordinate(withNormalizedOffset: CGVector(dx: 3.5, dy: 0.5))
        start.press(forDuration: 0.1, thenDragTo: end)

        XCTAssertNotEqual(handle.value as? String, originalValue)
    }

    @MainActor
    func testColorModeSelectionAppliesOnFirstAttempt() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .landscapeLeft
        app.launchArguments = ["--synthetic-points", "--active-field-x"]
        app.launch()
        let settings = app.buttons["Point cloud settings"]
        XCTAssertTrue(settings.waitForExistence(timeout: 5))
        settings.tap()
        app.collectionViews.firstMatch.swipeUp(velocity: .slow)

        let colorMode = app.buttons.matching(
            NSPredicate(format: "label BEGINSWITH 'Color mode,'")
        ).firstMatch
        XCTAssertTrue(colorMode.waitForExistence(timeout: 2))
        colorMode.tap()
        let jet = app.buttons["jet"]
        XCTAssertTrue(jet.waitForExistence(timeout: 2))
        jet.tap()

        XCTAssertTrue(colorMode.label.contains("jet"))
    }

    @MainActor
    func testUdpPortCanBeEditedAndSaved() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .landscapeLeft
        app.launchArguments = ["--synthetic-points"]
        app.launch()
        let settings = app.buttons["Point cloud settings"]
        XCTAssertTrue(settings.waitForExistence(timeout: 5))
        settings.tap()

        let port = app.textFields["UDP port"]
        XCTAssertTrue(port.waitForExistence(timeout: 2))
        port.tap()
        XCTAssertNotEqual(port.value as? String, "7505")
        port.typeText("7600")
        app.buttons["Save"].tap()

        let reopenedSettings = app.buttons["Point cloud settings"]
        XCTAssertTrue(reopenedSettings.waitForExistence(timeout: 2))
        reopenedSettings.tap()
        XCTAssertEqual(app.textFields["UDP port"].value as? String, "7600")
    }

    @MainActor
    func testSwipeDismissRestoresPreviewedPointSize() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .landscapeLeft
        app.launchArguments = ["--synthetic-points"]
        app.launch()
        let settings = app.buttons["Point cloud settings"]
        XCTAssertTrue(settings.waitForExistence(timeout: 5))
        settings.tap()

        let slider = app.sliders["Point size"]
        XCTAssertTrue(slider.waitForExistence(timeout: 2))
        slider.adjust(toNormalizedSliderPosition: 0.8)
        XCTAssertNotEqual(settings.value as? String, "2.0")

        let dragStart = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.02))
        let dragEnd = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.95))
        dragStart.press(
            forDuration: 0.1,
            thenDragTo: dragEnd,
            withVelocity: .fast,
            thenHoldForDuration: 0.1
        )

        XCTAssertTrue(app.buttons["Cancel"].waitForNonExistence(timeout: 2))
        XCTAssertTrue(settings.waitForExistence(timeout: 2))
        XCTAssertEqual(settings.value as? String, "2.0")
    }

}
