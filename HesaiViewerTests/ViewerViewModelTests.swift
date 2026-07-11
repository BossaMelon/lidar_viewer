import Foundation
import XCTest
@testable import HesaiViewer

@MainActor
private final class TestPointSource: PointFrameSource {
    var started = 0
    var stopped = 0
    var nextFrame: RenderFrame?
    var framesTaken = 0

    func start() -> String? { started += 1; return nil }
    func stop() { stopped += 1 }
    func takeLatestFrame() -> RenderFrame? {
        framesTaken += 1
        defer { nextFrame = nil }
        return nextFrame
    }
    func statistics() -> ViewerStatistics {
        ViewerStatistics(receivedPackets: 12, parsedPackets: 12, completedFrames: 1)
    }
}

@MainActor
final class ViewerViewModelTests: XCTestCase {
    func testPollPublishesAllPointsAndStatistics() {
        let source = TestPointSource()
        let points = [RenderPoint(x: 1, y: 2, z: 3, intensity: 4, timestamp: 0.1)]
        source.nextFrame = RenderFrame(
            vertices: points.withUnsafeBytes { Data(bytes: $0.baseAddress!, count: $0.count) },
            pointCount: 1,
            generation: 1
        )
        let model = ViewerViewModel(source: source)

        model.poll()

        XCTAssertEqual(model.frame?.pointCount, 1)
        XCTAssertEqual(model.statistics.receivedPackets, 12)
        XCTAssertEqual(model.receiverState, "Point cloud active")
    }

    func testConfigurationRecomputesSelectedFieldRange() {
        let source = TestPointSource()
        let points = [
            RenderPoint(x: 1, y: 2, z: 3, intensity: 10, timestamp: 2),
            RenderPoint(x: 4, y: 5, z: 6, intensity: 200, timestamp: 2.1),
        ]
        source.nextFrame = RenderFrame(
            vertices: points.withUnsafeBytes { Data(bytes: $0.baseAddress!, count: $0.count) },
            pointCount: 2,
            generation: 1
        )
        let model = ViewerViewModel(source: source)
        model.poll()
        var configuration = PointCloudConfiguration()
        configuration.activeField = .intensity

        model.applyConfiguration(configuration)

        XCTAssertEqual(model.analysis.minimum, 10)
        XCTAssertEqual(model.analysis.maximum, 200)
    }

    func testStopClearsStaleFrameAndActiveState() {
        let source = TestPointSource()
        let points = [RenderPoint(x: 1, y: 2, z: 3, intensity: 4, timestamp: 0.1)]
        source.nextFrame = RenderFrame(
            vertices: points.withUnsafeBytes { Data(bytes: $0.baseAddress!, count: $0.count) },
            pointCount: 1,
            generation: 1
        )
        let model = ViewerViewModel(source: source)
        model.poll()
        XCTAssertNotNil(model.frame)

        model.stop()

        XCTAssertNil(model.frame)
        XCTAssertEqual(model.analysis, .empty)
        XCTAssertEqual(model.receiverState, "Waiting for lidar data")
        XCTAssertEqual(model.displayedFPS, 0)
        XCTAssertEqual(model.statistics.receivedPackets, 0)
    }

    func testSettingsPauseDefersFramePublicationUntilDismissed() {
        let source = TestPointSource()
        let points = [RenderPoint(x: 1, y: 2, z: 3, intensity: 4, timestamp: 0.1)]
        source.nextFrame = RenderFrame(
            vertices: points.withUnsafeBytes { Data(bytes: $0.baseAddress!, count: $0.count) },
            pointCount: 1,
            generation: 1
        )
        let model = ViewerViewModel(source: source)

        model.setPresentationPaused(true)
        model.poll()

        XCTAssertNil(model.frame)
        XCTAssertEqual(source.framesTaken, 0)

        model.setPresentationPaused(false)

        XCTAssertEqual(model.frame?.generation, 1)
        XCTAssertEqual(source.framesTaken, 1)
    }

    func testChangingPortRestartsReceiverOnNewPort() {
        var sources: [UInt16: TestPointSource] = [:]
        let model = ViewerViewModel(
            sourceFactory: { port in
                let source = TestPointSource()
                sources[port] = source
                return source
            },
            initialPort: 7505
        )
        model.start()

        model.setListeningPort(7600)

        XCTAssertEqual(model.listeningPort, 7600)
        XCTAssertEqual(sources[7505]?.started, 1)
        XCTAssertEqual(sources[7505]?.stopped, 1)
        XCTAssertEqual(sources[7600]?.started, 1)
        model.stop()
    }

    func testWifiAddressIsPreferredOverVpnAddresses() {
        let addresses = NetworkInterfaceInfo.preferredIPv4Addresses(from: [
            (interface: "utun0", address: "100.100.1.50"),
            (interface: "en0", address: "192.168.50.183"),
            (interface: "pdp_ip0", address: "10.1.2.3"),
        ])

        XCTAssertEqual(addresses, ["192.168.50.183"])
    }

    func testMissingOrInvalidStoredPortUsesDefault() {
        XCTAssertEqual(ViewerViewModel.resolvedListeningPort(storedValue: 0), 7505)
        XCTAssertEqual(ViewerViewModel.resolvedListeningPort(storedValue: 65_536), 7505)
        XCTAssertEqual(ViewerViewModel.resolvedListeningPort(storedValue: 7_600), 7_600)
    }
}
