import Foundation

@main
struct HostConfigurationTests {
    static func main() throws {
        var solidConfiguration = PointCloudConfiguration()
        solidConfiguration.colorMode = .hot
        precondition(solidConfiguration.effectiveColorMode == .solid)

        let points = [
            RenderPoint(x: -1, y: 2, z: 3, intensity: 10, timestamp: 12.4),
            RenderPoint(x: 4, y: 5, z: 6, intensity: 250, timestamp: 12.5),
        ]
        let data = points.withUnsafeBytes { bytes in
            Data(bytes: bytes.baseAddress!, count: bytes.count)
        }
        let frame = RenderFrame(vertices: data, pointCount: 2, generation: 1)
        let intensity = FrameAnalysis.analyze(frame: frame, field: .intensity)
        precondition(intensity.minimum == 10)
        precondition(intensity.maximum == 250)
        precondition(intensity.histogram.reduce(0, +) == 2)
        let timestamp = FrameAnalysis.analyze(frame: frame, field: .timestamp)
        precondition(abs(timestamp.minimum) < 0.0001)
        precondition(abs(timestamp.maximum - 0.1) < 0.0001)

        print("HostConfigurationTests passed")
    }
}
