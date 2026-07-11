import MetalKit
import XCTest
@testable import HesaiViewer

@MainActor
final class PointCloudRendererTests: XCTestCase {
    func testFirstFrameFitsCameraOnceWithoutSparseFarReturnDominating() throws {
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice())
        let view = MTKView(frame: .zero, device: device)
        let renderer = try XCTUnwrap(PointCloudRenderer(view: view))
        var firstPoints = (0..<100).map { _ in
            RenderPoint(x: 4, y: 0, z: 0, intensity: 1, timestamp: 0)
        }
        firstPoints.append(RenderPoint(x: 1_000, y: 0, z: 0, intensity: 1, timestamp: 0))

        renderer.update(frame: makeFrame(points: firstPoints, generation: 1))

        XCTAssertEqual(renderer.camera.distance, 6, accuracy: 0.001)

        renderer.clear()
        renderer.update(frame: makeFrame(
            points: [RenderPoint(x: 20, y: 0, z: 0, intensity: 1, timestamp: 0)],
            generation: 2
        ))

        XCTAssertEqual(renderer.camera.distance, 6, accuracy: 0.001)
    }

    func testOrbitBeforeFirstFrameSuppressesAutomaticFit() throws {
        let renderer = try makeRenderer()
        renderer.orbit(delta: CGSize(width: 20, height: 10))
        let userCamera = renderer.camera

        renderer.update(frame: makeFrame(
            points: [RenderPoint(x: 20, y: 0, z: 0, intensity: 1, timestamp: 0)],
            generation: 1
        ))

        XCTAssertEqual(renderer.camera, userCamera)
    }

    func testZoomBeforeFirstFrameSuppressesAutomaticFit() throws {
        let renderer = try makeRenderer()
        renderer.zoom(scale: 2)
        let userCamera = renderer.camera

        renderer.update(frame: makeFrame(
            points: [RenderPoint(x: 20, y: 0, z: 0, intensity: 1, timestamp: 0)],
            generation: 1
        ))

        XCTAssertEqual(renderer.camera, userCamera)
    }

    func testTranslationBeforeFirstFrameSuppressesAutomaticFit() throws {
        let renderer = try makeRenderer()
        renderer.translate(
            delta: CGSize(width: 20, height: 10),
            viewportSize: CGSize(width: 400, height: 300)
        )
        let userCamera = renderer.camera

        renderer.update(frame: makeFrame(
            points: [RenderPoint(x: 20, y: 0, z: 0, intensity: 1, timestamp: 0)],
            generation: 1
        ))

        XCTAssertEqual(renderer.camera, userCamera)
    }

    func testEmptyAndNonfiniteFramesWaitForFirstUsableFrame() throws {
        let renderer = try makeRenderer()
        renderer.update(frame: makeFrame(points: [], generation: 1))
        renderer.update(frame: makeFrame(
            points: [
                RenderPoint(x: .nan, y: 0, z: 0, intensity: 1, timestamp: 0),
                RenderPoint(x: 0, y: .infinity, z: 0, intensity: 1, timestamp: 0),
            ],
            generation: 2
        ))

        XCTAssertEqual(renderer.camera.distance, 8, accuracy: 0.001)

        renderer.update(frame: makeFrame(
            points: [RenderPoint(x: 4, y: 0, z: 0, intensity: 1, timestamp: 0)],
            generation: 3
        ))

        XCTAssertEqual(renderer.camera.distance, 6, accuracy: 0.001)
    }

    func testAutomaticFitClampsVeryLargeScenes() throws {
        let renderer = try makeRenderer()
        renderer.update(frame: makeFrame(
            points: (0..<100).map { _ in
                RenderPoint(x: 1_000, y: 0, z: 0, intensity: 1, timestamp: 0)
            },
            generation: 1
        ))

        XCTAssertEqual(renderer.camera.distance, 150, accuracy: 0.001)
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
