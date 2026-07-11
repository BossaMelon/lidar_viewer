import SwiftUI

final class SettingsPreviewSession {
    private let original: PointCloudConfiguration
    private let apply: (PointCloudConfiguration) -> Void
    private var isFinished = false

    init(
        original: PointCloudConfiguration,
        apply: @escaping (PointCloudConfiguration) -> Void
    ) {
        self.original = original
        self.apply = apply
    }

    func preview(_ configuration: PointCloudConfiguration) {
        guard !isFinished else { return }
        apply(configuration)
    }

    func commit(_ configuration: PointCloudConfiguration) {
        guard !isFinished else { return }
        apply(configuration)
        isFinished = true
    }

    func restoreIfNeeded() {
        guard !isFinished else { return }
        apply(original)
        isFinished = true
    }
}

struct ViewerSettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var draft: PointCloudConfiguration
    @State private var currentAnalysis: FrameAnalysis
    let frame: RenderFrame?
    @State private var previewSession: SettingsPreviewSession

    init(
        configuration: PointCloudConfiguration,
        analysis: FrameAnalysis,
        frame: RenderFrame?,
        onApply: @escaping (PointCloudConfiguration) -> Void
    ) {
        _draft = State(initialValue: configuration)
        _currentAnalysis = State(initialValue: analysis)
        _previewSession = State(initialValue: SettingsPreviewSession(
            original: configuration,
            apply: onApply
        ))
        self.frame = frame
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Rendering") {
                    LabeledContent("Point size") {
                        HStack {
                            Slider(
                                value: $draft.pointSize,
                                in: PointCloudConfiguration.pointSizeRange,
                                step: PointCloudConfiguration.pointSizeStep
                            )
                                .frame(width: 220)
                            Text(draft.pointSize.formatted(.number.precision(.fractionLength(1))))
                                .monospacedDigit()
                                .frame(width: 36, alignment: .trailing)
                                .accessibilityLabel("Point size value")
                                .accessibilityValue(pointSizeText)
                                .accessibilityIdentifier("Point size value")
                        }
                    }
                    Picker("Active field", selection: $draft.activeField) {
                        ForEach(PointField.allCases) { Text($0.rawValue).tag($0) }
                    }
                    Picker("Color mode", selection: $draft.colorMode) {
                        ForEach(PointColorMode.allCases) { Text($0.rawValue).tag($0) }
                    }
                    .disabled(draft.activeField == .none)
                }

                Section("Mapping") {
                    HistogramView(
                        histogram: currentAnalysis.histogram,
                        minimum: currentAnalysis.minimum,
                        maximum: currentAnalysis.maximum,
                        selectedMinimum: draft.colorMinimum ?? currentAnalysis.minimum,
                        selectedMaximum: draft.colorMaximum ?? currentAnalysis.maximum
                    )
                    .frame(height: 120)

                    LabeledContent("Minimum") {
                        Slider(
                            value: minimumBinding,
                            in: currentAnalysis.minimum...max(currentAnalysis.minimum.nextUp, currentAnalysis.maximum)
                        )
                    }
                    LabeledContent("Maximum") {
                        Slider(
                            value: maximumBinding,
                            in: currentAnalysis.minimum...max(currentAnalysis.minimum.nextUp, currentAnalysis.maximum)
                        )
                    }
                    HStack {
                        Text(rangeText).font(.caption.monospacedDigit())
                        Spacer()
                        Button("Use full range") {
                            draft.colorMinimum = nil
                            draft.colorMaximum = nil
                        }
                    }
                }
                .disabled(draft.activeField == .none)

            }
            .navigationTitle("Hesai Viewer Config")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") {
                        previewSession.restoreIfNeeded()
                        dismiss()
                    }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save() }
                }
            }
        }
        .presentationDetents([.large])
        .onDisappear {
            previewSession.restoreIfNeeded()
        }
        .onChange(of: draft) { _, configuration in
            previewSession.preview(configuration)
        }
        .onChange(of: draft.activeField) { _, field in
            draft.colorMinimum = nil
            draft.colorMaximum = nil
            currentAnalysis = frame.map { FrameAnalysis.analyze(frame: $0, field: field) } ?? .empty
        }
    }

    private var minimumBinding: Binding<Float> {
        Binding(
            get: { draft.colorMinimum ?? currentAnalysis.minimum },
            set: { draft.colorMinimum = min($0, draft.colorMaximum ?? currentAnalysis.maximum) }
        )
    }

    private var maximumBinding: Binding<Float> {
        Binding(
            get: { draft.colorMaximum ?? currentAnalysis.maximum },
            set: { draft.colorMaximum = max($0, draft.colorMinimum ?? currentAnalysis.minimum) }
        )
    }

    private var rangeText: String {
        let minimum = draft.colorMinimum ?? currentAnalysis.minimum
        let maximum = draft.colorMaximum ?? currentAnalysis.maximum
        return "\(minimum.formatted(.number.precision(.fractionLength(3)))) ... \(maximum.formatted(.number.precision(.fractionLength(3))))"
    }

    private var pointSizeText: String {
        draft.pointSize.formatted(.number.precision(.fractionLength(1)))
    }

    private func save() {
        previewSession.commit(draft)
        dismiss()
    }
}

private struct HistogramView: View {
    let histogram: [Int]
    let minimum: Float
    let maximum: Float
    let selectedMinimum: Float
    let selectedMaximum: Float

    var body: some View {
        Canvas { context, size in
            context.fill(Path(CGRect(origin: .zero, size: size)), with: .color(.black.opacity(0.85)))
            guard let peak = histogram.max(), peak > 0 else { return }
            let width = size.width / CGFloat(histogram.count)
            for (index, count) in histogram.enumerated() {
                let height = size.height * 0.8 * CGFloat(count) / CGFloat(peak)
                let rect = CGRect(
                    x: CGFloat(index) * width,
                    y: size.height - height,
                    width: max(1, width - 1),
                    height: height
                )
                context.fill(Path(rect), with: .color(.white.opacity(0.75)))
            }
            let span = max(maximum - minimum, Float.leastNonzeroMagnitude)
            for value in [selectedMinimum, selectedMaximum] {
                let x = CGFloat((value - minimum) / span) * size.width
                var path = Path()
                path.move(to: CGPoint(x: x, y: 0))
                path.addLine(to: CGPoint(x: x, y: size.height))
                context.stroke(path, with: .color(.yellow), lineWidth: 2)
            }
        }
        .clipShape(RoundedRectangle(cornerRadius: 6))
    }
}
