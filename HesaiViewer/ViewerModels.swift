import Foundation

struct ViewerStatistics {
    var receivedPackets: UInt64 = 0
    var parsedPackets: UInt64 = 0
    var parseErrors: UInt64 = 0
    var completedFrames: UInt64 = 0
    var sequenceGaps: UInt64 = 0
    var droppedScans: UInt64 = 0
    var latestFrameBlocks: UInt64 = 0
    var currentFrameBlocks: UInt64 = 0
    var uiReplaced: UInt64 = 0
    var socketReceiveBufferBytes: Int = 0
}

@MainActor
protocol PointFrameSource: AnyObject {
    func start() -> String?
    func stop()
    func takeLatestFrame() -> RenderFrame?
    func statistics() -> ViewerStatistics
}

@MainActor
final class NativePointFrameSource: PointFrameSource {
    private let receiver: HPReceiver

    init(port: UInt16) {
        receiver = HPReceiver(port: port)
    }

    func start() -> String? { receiver.start() }
    func stop() { receiver.stop() }

    func takeLatestFrame() -> RenderFrame? {
        guard let frame = receiver.takeLatestFrame() else { return nil }
        return RenderFrame(
            vertices: frame.vertices,
            pointCount: Int(frame.pointCount),
            generation: frame.generation
        )
    }

    func statistics() -> ViewerStatistics {
        let value = receiver.statistics()
        return ViewerStatistics(
            receivedPackets: value.receivedPackets,
            parsedPackets: value.parsedPackets,
            parseErrors: value.parseErrors,
            completedFrames: value.completedFrames,
            sequenceGaps: value.sequenceGaps,
            droppedScans: value.droppedScans,
            latestFrameBlocks: value.latestFrameBlocks,
            currentFrameBlocks: value.currentFrameBlocks,
            uiReplaced: value.uiReplaced,
            socketReceiveBufferBytes: value.socketReceiveBufferBytes
        )
    }
}
