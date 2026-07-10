import SwiftUI

struct ColorLegendView: View {
    let configuration: PointCloudConfiguration
    let analysis: FrameAnalysis

    var body: some View {
        if configuration.activeField != .none, configuration.effectiveColorMode != .solid {
            let minimum = configuration.colorMinimum ?? analysis.minimum
            let maximum = configuration.colorMaximum ?? analysis.maximum
            VStack(alignment: .trailing, spacing: 4) {
                Text(fieldTitle)
                    .font(.system(size: 11, weight: .semibold, design: .monospaced))
                HStack(alignment: .center, spacing: 6) {
                    VStack(alignment: .trailing) {
                        Text(format(maximum))
                        Spacer()
                        Text(format((minimum + maximum) * 0.5))
                        Spacer()
                        Text(format(minimum))
                    }
                    .font(.system(size: 10, design: .monospaced))
                    LinearGradient(
                        gradient: configuration.effectiveColorMode.gradient,
                        startPoint: .bottom,
                        endPoint: .top
                    )
                    .frame(width: 18, height: 130)
                    .overlay(Rectangle().stroke(.white.opacity(0.8), lineWidth: 1))
                }
            }
            .foregroundStyle(.white)
            .padding(8)
            .background(.black.opacity(0.72))
            .clipShape(RoundedRectangle(cornerRadius: 6))
            .allowsHitTesting(false)
        }
    }

    private var fieldTitle: String {
        configuration.activeField == .timestamp
            ? "timestamp offset (s)"
            : configuration.activeField.rawValue
    }

    private func format(_ value: Float) -> String {
        value.formatted(.number.precision(.fractionLength(3)))
    }
}

private extension PointColorMode {
    var gradient: Gradient {
        Gradient(stops: gradientStops.enumerated().map { index, color in
            Gradient.Stop(
                color: Color(red: color.0, green: color.1, blue: color.2),
                location: gradientStops.count == 1 ? 0 : Double(index) / Double(gradientStops.count - 1)
            )
        })
    }

    var gradientStops: [(Double, Double, Double)] {
        switch self {
        case .solid: [(0.95, 0.97, 1), (0.95, 0.97, 1)]
        case .gray: [(0, 0, 0), (1, 1, 1)]
        case .jet: [(0, 0, 0.5), (0, 0, 1), (0, 1, 1), (1, 1, 0), (1, 0, 0), (0.5, 0, 0)]
        case .turbo: [
            (0.18995, 0.07176, 0.23217), (0.27628, 0.42118, 0.89123),
            (0.15844, 0.73551, 0.92305), (0.23874, 0.87998, 0.42617),
            (0.83151, 0.78464, 0.06496), (0.98527, 0.47031, 0.02587),
            (0.47960, 0.01583, 0.01055),
        ]
        case .viridis: [
            (0.267, 0.00487, 0.32942), (0.22974, 0.32236, 0.54571),
            (0.12757, 0.56695, 0.55056), (0.36921, 0.78889, 0.38291),
            (0.99325, 0.90616, 0.14394),
        ]
        case .plasma: [
            (0.05038, 0.0298, 0.52798), (0.49488, 0.01199, 0.65786),
            (0.79822, 0.2802, 0.46954), (0.97342, 0.58576, 0.25154),
            (0.94002, 0.97516, 0.13133),
        ]
        case .inferno: [
            (0.00146, 0.00047, 0.01387), (0.25823, 0.03857, 0.40648),
            (0.5783, 0.14804, 0.40441), (0.86501, 0.31682, 0.22606),
            (0.98705, 0.99144, 0.7495),
        ]
        case .hot: [(0, 0, 0), (0.75, 0, 0), (1, 0.55, 0), (1, 1, 0), (1, 1, 1)]
        case .cool: [(0, 1, 1), (0.5, 0.5, 1), (1, 0, 1)]
        case .redBlue: [(0, 0.1, 0.8), (1, 1, 1), (0.8, 0, 0)]
        }
    }
}

