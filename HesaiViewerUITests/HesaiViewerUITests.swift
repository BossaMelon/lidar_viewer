import XCTest

final class HesaiViewerUITests: XCTestCase {
    func testViewerLaunchesInLandscape() {
        let app = XCUIApplication()
        XCUIDevice.shared.orientation = .landscapeLeft
        app.launch()
        XCTAssertTrue(app.staticTexts["Waiting for lidar data"].waitForExistence(timeout: 3))
    }
}
