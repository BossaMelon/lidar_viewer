import XCTest
@testable import LidarViewer

final class SettingsPreviewSessionTests: XCTestCase {
    func testPreviewAppliesDraftImmediately() {
        let original = PointCloudConfiguration(pointSize: 2)
        let draft = PointCloudConfiguration(pointSize: 7)
        var applied: [PointCloudConfiguration] = []
        let session = SettingsPreviewSession(original: original) { applied.append($0) }

        session.preview(draft)

        XCTAssertEqual(applied, [draft])
    }

    func testCancelRestoresOriginalExactlyOnce() {
        let original = PointCloudConfiguration(pointSize: 2)
        var applied: [PointCloudConfiguration] = []
        let session = SettingsPreviewSession(original: original) { applied.append($0) }

        session.preview(PointCloudConfiguration(pointSize: 7))
        session.restoreIfNeeded()
        session.restoreIfNeeded()

        XCTAssertEqual(applied, [PointCloudConfiguration(pointSize: 7), original])
    }

    func testSaveRetainsDraftWhenSheetDisappears() {
        let original = PointCloudConfiguration(pointSize: 2)
        let draft = PointCloudConfiguration(pointSize: 7)
        var applied: [PointCloudConfiguration] = []
        let session = SettingsPreviewSession(original: original) { applied.append($0) }

        session.preview(draft)
        session.commit(draft)
        session.restoreIfNeeded()

        XCTAssertEqual(applied, [draft, draft])
    }
}
