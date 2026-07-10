import Foundation

@MainActor
final class SyntheticPointSource: PointFrameSource {
    private var running = false
    private var generation: UInt64 = 0
    private var packets: UInt64 = 0
    private let vertices: Data

    init(pointCount: Int = 200_000) {
        var points = [RenderPoint]()
        points.reserveCapacity(pointCount)
        for index in 0..<pointCount {
            let fraction = Float(index) / Float(pointCount)
            let angle = fraction * .pi * 20
            let radius = 2 + 18 * fraction
            let layer = Float(index % 128) / 127
            points.append(RenderPoint(
                x: radius * cos(angle),
                y: radius * sin(angle),
                z: -2 + layer * 6,
                intensity: Float(index % 256),
                timestamp: fraction * 0.1
            ))
        }
        vertices = points.withUnsafeBytes { Data($0) }
    }

    func start() -> String? {
        running = true
        return nil
    }

    func stop() { running = false }

    func takeLatestFrame() -> RenderFrame? {
        guard running else { return nil }
        generation += 1
        packets += 390
        return RenderFrame(
            vertices: vertices,
            pointCount: vertices.count / MemoryLayout<RenderPoint>.stride,
            generation: generation
        )
    }

    func statistics() -> ViewerStatistics {
        ViewerStatistics(
            receivedPackets: packets,
            parsedPackets: packets,
            completedFrames: generation,
            latestFrameBlocks: 782,
            socketReceiveBufferBytes: 4 * 1024 * 1024
        )
    }
}
