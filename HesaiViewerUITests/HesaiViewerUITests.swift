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
}
