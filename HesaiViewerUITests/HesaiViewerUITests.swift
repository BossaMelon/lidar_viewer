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
        XCTAssertTrue(app.buttons.matching(
            NSPredicate(format: "label BEGINSWITH 'Active field,'")
        ).firstMatch.exists)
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
        slider.adjust(toNormalizedSliderPosition: 0.4)
        let pointSizeValue = app.descendants(matching: .any)["Point size value"]
        XCTAssertTrue(pointSizeValue.waitForExistence(timeout: 2))
        XCTAssertNotEqual(pointSizeValue.value as? String, "2.0")
        XCTAssertNotEqual(settings.value as? String, "2.0")
        app.buttons["Cancel"].tap()

        XCTAssertTrue(settings.waitForExistence(timeout: 2))
        XCTAssertEqual(settings.value as? String, "2.0")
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
        slider.adjust(toNormalizedSliderPosition: 0.4)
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
