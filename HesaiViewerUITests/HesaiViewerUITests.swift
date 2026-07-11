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
        XCTAssertFalse(app.staticTexts["Filter"].exists)
        XCTAssertFalse(app.staticTexts["Selection"].exists)
    }
}
