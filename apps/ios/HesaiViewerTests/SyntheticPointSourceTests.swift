import XCTest
@testable import HesaiViewer

@MainActor
final class SyntheticPointSourceTests: XCTestCase {
    func testSyntheticCloudFormsACompleteRoomScene() throws {
        let source = SyntheticPointSource(pointCount: 20_000)
        XCTAssertNil(source.start())
        let frame = try XCTUnwrap(source.takeLatestFrame())
        let points = frame.vertices.withUnsafeBytes { bytes in
            Array(bytes.bindMemory(to: RenderPoint.self))
        }

        XCTAssertEqual(points.count, 20_000)
        XCTAssertGreaterThan(points.filter { abs($0.z + 1.5) < 0.02 }.count, 8_000)
        XCTAssertGreaterThan(points.filter { abs($0.y - 12) < 0.02 }.count, 3_000)
        XCTAssertGreaterThan(points.filter { abs($0.x - 12) < 0.02 }.count, 3_000)
        XCTAssertTrue(points.allSatisfy { $0.x.isFinite && $0.y.isFinite && $0.z.isFinite })
    }
}
