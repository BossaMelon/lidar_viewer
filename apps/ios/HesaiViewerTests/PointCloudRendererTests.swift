import MetalKit
import XCTest
@testable import HesaiViewer

@MainActor
final class PointCloudRendererTests: XCTestCase {
    func testDefaultCameraUsesFiveMeterBevFacingPositiveXTowardScreenRight() throws {
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice())
        let view = MTKView(frame: .zero, device: device)
        let renderer = try XCTUnwrap(PointCloudRenderer(view: view))

        XCTAssertEqual(renderer.camera.distance, 5)
        XCTAssertEqual(renderer.camera.pitch, 0)
        XCTAssertEqual(renderer.camera.yaw, 0)
        XCTAssertEqual(renderer.camera.screenRight, SIMD3<Float>(1, 0, 0))
        XCTAssertEqual(renderer.camera.screenUp, SIMD3<Float>(0, 1, 0))
    }

    func testEachPointFrameUsesAnImmutableMetalBuffer() throws {
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice())
        let view = MTKView(frame: .zero, device: device)
        let renderer = try XCTUnwrap(PointCloudRenderer(view: view))
        let firstPoint = [RenderPoint(x: 1, y: 2, z: 3, intensity: 4, timestamp: 0)]
        let secondPoint = [RenderPoint(x: 5, y: 6, z: 7, intensity: 8, timestamp: 0.1)]

        renderer.update(frame: makeFrame(points: firstPoint, generation: 1))
        let firstBuffer = try XCTUnwrap(renderer.pointBufferIdentity)
        renderer.update(frame: makeFrame(points: secondPoint, generation: 2))

        XCTAssertNotEqual(renderer.pointBufferIdentity, firstBuffer)
    }

    func testClearRemovesStalePointBuffer() throws {
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice())
        let view = MTKView(frame: .zero, device: device)
        let renderer = try XCTUnwrap(PointCloudRenderer(view: view))
        renderer.update(frame: makeFrame(
            points: [RenderPoint(x: 1, y: 2, z: 3, intensity: 4, timestamp: 0)],
            generation: 7
        ))

        renderer.clear()

        XCTAssertNil(renderer.pointBufferIdentity)
        XCTAssertEqual(renderer.generation, 0)
    }

    private func makeFrame(points: [RenderPoint], generation: UInt64) -> RenderFrame {
        RenderFrame(
            vertices: points.withUnsafeBytes { Data(bytes: $0.baseAddress!, count: $0.count) },
            pointCount: points.count,
            generation: generation
        )
    }
}
