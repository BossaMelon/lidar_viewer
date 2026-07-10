import Foundation

@main
struct HostFrameAnalysisBenchmark {
    static func main() {
        let pointCount = 200_000
        var points = [RenderPoint]()
        points.reserveCapacity(pointCount)
        for index in 0..<pointCount {
            points.append(RenderPoint(
                x: Float(index % 1000) * 0.01,
                y: Float(index % 500) * -0.02,
                z: Float(index % 128) * 0.03,
                intensity: Float(index % 256),
                timestamp: Float(index) / Float(pointCount) * 0.1
            ))
        }
        let data = points.withUnsafeBytes { Data(bytes: $0.baseAddress!, count: $0.count) }
        let frame = RenderFrame(vertices: data, pointCount: pointCount, generation: 1)
        let start = ProcessInfo.processInfo.systemUptime
        let analysis = FrameAnalysis.analyze(frame: frame, field: .timestamp)
        let elapsed = ProcessInfo.processInfo.systemUptime - start
        precondition(analysis.histogram.reduce(0, +) == pointCount)
        print(String(format: "200k timestamp analysis: %.3f ms", elapsed * 1000))
        precondition(elapsed < 0.1)
    }
}
