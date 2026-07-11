import Foundation

enum PointField: String, CaseIterable, Identifiable {
    case none = "solid"
    case x
    case y
    case z
    case intensity
    case timestamp

    var id: String { rawValue }

    var shaderIndex: UInt32 {
        switch self {
        case .none: 0
        case .x: 1
        case .y: 2
        case .z: 3
        case .intensity: 4
        case .timestamp: 5
        }
    }
}

enum PointColorMode: String, CaseIterable, Identifiable {
    case solid, gray, jet, turbo, viridis, plasma, inferno, hot, cool
    case redBlue = "red_blue"

    var id: String { rawValue }
    var shaderIndex: UInt32 { UInt32(Self.allCases.firstIndex(of: self) ?? 0) }
}

struct PointCloudConfiguration: Equatable {
    static let pointSizeRange: ClosedRange<Float> = 0.5...10
    static let pointSizeStep: Float = 0.5

    var pointSize: Float = 2
    var activeField: PointField = .none
    var colorMode: PointColorMode = .solid
    var colorMinimum: Float?
    var colorMaximum: Float?

    var effectiveColorMode: PointColorMode {
        activeField == .none ? .solid : colorMode
    }
}
