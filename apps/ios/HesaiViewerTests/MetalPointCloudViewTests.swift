import MetalKit
import XCTest
@testable import HesaiViewer

@MainActor
final class MetalPointCloudViewTests: XCTestCase {
    func testGestureTouchCountsMatchInteractionMap() {
        let view = MTKView()
        let coordinator = MetalPointCloudView.Coordinator()
        coordinator.installGestures(on: view)
        let pans = view.gestureRecognizers?.compactMap { $0 as? UIPanGestureRecognizer } ?? []
        XCTAssertEqual(pans.map(\.minimumNumberOfTouches).sorted(), [1, 2])
        XCTAssertEqual(pans.map(\.maximumNumberOfTouches).sorted(), [1, 2])
        XCTAssertEqual(view.gestureRecognizers?.compactMap { $0 as? UIPinchGestureRecognizer }.count, 1)
    }

    func testTranslationAndPinchMayRecognizeTogether() throws {
        let view = MTKView()
        let coordinator = MetalPointCloudView.Coordinator()
        coordinator.installGestures(on: view)
        let translation = try XCTUnwrap(view.gestureRecognizers?.compactMap { $0 as? UIPanGestureRecognizer }.first { $0.minimumNumberOfTouches == 2 })
        let pinch = try XCTUnwrap(view.gestureRecognizers?.compactMap { $0 as? UIPinchGestureRecognizer }.first)
        XCTAssertTrue(coordinator.gestureRecognizer(translation, shouldRecognizeSimultaneouslyWith: pinch))
        XCTAssertTrue(coordinator.gestureRecognizer(pinch, shouldRecognizeSimultaneouslyWith: translation))
    }

    func testOrbitAndPinchMayNotRecognizeTogether() throws {
        let view = MTKView()
        let coordinator = MetalPointCloudView.Coordinator()
        coordinator.installGestures(on: view)
        let orbit = try XCTUnwrap(view.gestureRecognizers?.compactMap { $0 as? UIPanGestureRecognizer }.first { $0.minimumNumberOfTouches == 1 })
        let pinch = try XCTUnwrap(view.gestureRecognizers?.compactMap { $0 as? UIPinchGestureRecognizer }.first)
        XCTAssertFalse(coordinator.gestureRecognizer(orbit, shouldRecognizeSimultaneouslyWith: pinch))
        XCTAssertFalse(coordinator.gestureRecognizer(pinch, shouldRecognizeSimultaneouslyWith: orbit))
    }
}
