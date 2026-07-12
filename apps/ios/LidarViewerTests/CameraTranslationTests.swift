import MetalKit
import XCTest
import simd
@testable import LidarViewer

@MainActor
final class CameraTranslationTests: XCTestCase {
    func testScreenPlaneTranslationMovesFocusOppositeRenderedDrag() throws {
        let renderer = try makeRenderer()
        let initial = renderer.camera

        renderer.translate(
            delta: CGSize(width: 100, height: 0),
            viewportSize: CGSize(width: 800, height: 400)
        )

        let right = SIMD3<Float>(cos(initial.yaw), -sin(initial.yaw), 0)
        let focusDelta = renderer.camera.focus - initial.focus
        XCTAssertLessThan(simd_dot(focusDelta, right), 0)
        XCTAssertEqual(simd_dot(focusDelta, initial.screenUp), 0, accuracy: 0.0001)
    }

    func testPositiveVerticalTranslationMovesFocusAlongScreenUp() throws {
        let renderer = try makeRenderer()
        let initial = renderer.camera

        renderer.translate(
            delta: CGSize(width: 0, height: 100),
            viewportSize: CGSize(width: 800, height: 400)
        )

        let focusDelta = renderer.camera.focus - initial.focus
        XCTAssertGreaterThan(simd_dot(focusDelta, initial.screenUp), 0)
        XCTAssertEqual(simd_dot(focusDelta, initial.screenRight), 0, accuracy: 0.0001)
    }

    func testTranslationScaleTracksCameraDistance() throws {
        let near = try makeRenderer()
        let far = try makeRenderer()
        far.zoom(scale: 0.5)

        near.translate(
            delta: CGSize(width: 50, height: 0),
            viewportSize: CGSize(width: 800, height: 400)
        )
        far.translate(
            delta: CGSize(width: 50, height: 0),
            viewportSize: CGSize(width: 800, height: 400)
        )

        XCTAssertEqual(simd_length(far.camera.focus), simd_length(near.camera.focus) * 2, accuracy: 0.001)
    }

    func testFrameReplacementDoesNotResetTranslatedCamera() throws {
        let renderer = try makeRenderer()
        renderer.translate(
            delta: CGSize(width: 30, height: -20),
            viewportSize: CGSize(width: 800, height: 400)
        )
        let translated = renderer.camera

        renderer.update(frame: makeFrame(
            points: [RenderPoint(x: 1, y: 2, z: 3, intensity: 4, timestamp: 0)],
            generation: 9
        ))

        XCTAssertEqual(renderer.camera, translated)
    }

    private func makeRenderer() throws -> PointCloudRenderer {
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice())
        let view = MTKView(frame: .zero, device: device)
        return try XCTUnwrap(PointCloudRenderer(view: view))
    }

    private func makeFrame(points: [RenderPoint], generation: UInt64) -> RenderFrame {
        RenderFrame(
            vertices: points.withUnsafeBytes { Data(bytes: $0.baseAddress!, count: $0.count) },
            pointCount: points.count,
            generation: generation
        )
    }
}
