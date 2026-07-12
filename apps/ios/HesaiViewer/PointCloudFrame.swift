import Foundation

struct RenderPoint {
    var x: Float
    var y: Float
    var z: Float
    var intensity: Float
    var timestamp: Float

    func value(for field: PointField) -> Float {
        switch field {
        case .none: 0
        case .x: x
        case .y: y
        case .z: z
        case .intensity: intensity
        case .timestamp: timestamp
        }
    }
}

struct RenderFrame {
    let vertices: Data
    let pointCount: Int
    let generation: UInt64
}

struct FrameAnalysis: Equatable {
    let minimum: Float
    let maximum: Float
    let timestampBase: Float
    let histogram: [Int]

    static let empty = FrameAnalysis(minimum: 0, maximum: 1, timestampBase: 0, histogram: [])

    static func analyze(frame: RenderFrame, field: PointField, bins: Int = 64) -> FrameAnalysis {
        guard field != .none, frame.pointCount > 0, bins > 0 else { return .empty }
        let stride = MemoryLayout<RenderPoint>.stride
        guard frame.vertices.count >= frame.pointCount * stride else { return .empty }

        return frame.vertices.withUnsafeBytes { bytes in
            var minimum = Float.greatestFiniteMagnitude
            var maximum = -Float.greatestFiniteMagnitude
            var timestampBase = Float.greatestFiniteMagnitude
            if field == .timestamp {
                for index in 0..<frame.pointCount {
                    let point = bytes.loadUnaligned(fromByteOffset: index * stride, as: RenderPoint.self)
                    timestampBase = min(timestampBase, point.timestamp)
                }
            } else {
                timestampBase = 0
            }

            for index in 0..<frame.pointCount {
                let point = bytes.loadUnaligned(fromByteOffset: index * stride, as: RenderPoint.self)
                var value = point.value(for: field)
                if field == .timestamp { value -= timestampBase }
                guard value.isFinite else { continue }
                minimum = min(minimum, value)
                maximum = max(maximum, value)
            }
            guard minimum.isFinite, maximum.isFinite else { return .empty }
            if minimum == maximum { maximum = minimum.nextUp }

            var histogram = [Int](repeating: 0, count: bins)
            let scale = Float(bins) / (maximum - minimum)
            for index in 0..<frame.pointCount {
                let point = bytes.loadUnaligned(fromByteOffset: index * stride, as: RenderPoint.self)
                var value = point.value(for: field)
                if field == .timestamp { value -= timestampBase }
                guard value.isFinite else { continue }
                let bin = min(bins - 1, max(0, Int((value - minimum) * scale)))
                histogram[bin] += 1
            }
            return FrameAnalysis(
                minimum: minimum,
                maximum: maximum,
                timestampBase: timestampBase,
                histogram: histogram
            )
        }
    }
}
