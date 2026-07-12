import XCTest
@testable import HesaiViewer

final class ProjectSmokeTests: XCTestCase {
    func testApplicationDefaultsMatchP128BenchSetup() {
        XCTAssertEqual(AppConstants.udpPort, 7505)
        XCTAssertEqual(AppConstants.targetFramesPerSecond, 10)
        XCTAssertEqual(PointCloudConfiguration.pointSizeRange, 0.5...5)
        XCTAssertEqual(PointCloudConfiguration.pointSizeStep, 0.5)
        XCTAssertEqual(PointCloudConfiguration().activeField.rawValue, "none")
    }
}
