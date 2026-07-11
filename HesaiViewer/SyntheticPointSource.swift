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
        let floorEnd = pointCount / 2
        let backWallEnd = floorEnd + pointCount / 5
        let sideWallEnd = backWallEnd + pointCount / 5

        for index in 0..<pointCount {
            let u = Self.sample(UInt64(index) &* 3)
            let v = Self.sample(UInt64(index) &* 3 &+ 1)
            let w = Self.sample(UInt64(index) &* 3 &+ 2)
            let position: SIMD3<Float>

            if index < floorEnd {
                position = SIMD3(-12 + 24 * u, -12 + 24 * v, -1.5)
            } else if index < backWallEnd {
                position = SIMD3(-12 + 24 * u, 12, -1.5 + 7 * v)
            } else if index < sideWallEnd {
                position = SIMD3(12, -12 + 24 * u, -1.5 + 7 * v)
            } else {
                let angle = 2 * Float.pi * u
                let radius: Float = 1.25
                position = SIMD3(
                    -2 + radius * cos(angle),
                    3 + radius * sin(angle),
                    -1.5 + 4.5 * v
                )
            }

            points.append(RenderPoint(
                x: position.x,
                y: position.y,
                z: position.z,
                intensity: 20 + 235 * w,
                timestamp: Float(index) / Float(max(pointCount, 1)) * 0.1
            ))
        }
        vertices = points.withUnsafeBytes { Data($0) }
    }

    private static func sample(_ seed: UInt64) -> Float {
        var value = seed &+ 0x9e3779b97f4a7c15
        value = (value ^ (value >> 30)) &* 0xbf58476d1ce4e5b9
        value = (value ^ (value >> 27)) &* 0x94d049bb133111eb
        value ^= value >> 31
        return Float(value >> 40) / Float(1 << 24)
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
