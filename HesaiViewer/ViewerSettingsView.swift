import SwiftUI

struct ViewerSettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var draft: PointCloudConfiguration
    @State private var currentAnalysis: FrameAnalysis
    let frame: RenderFrame?
    let onSave: (PointCloudConfiguration) -> Void

    init(
        configuration: PointCloudConfiguration,
        analysis: FrameAnalysis,
        frame: RenderFrame?,
        onSave: @escaping (PointCloudConfiguration) -> Void
    ) {
        _draft = State(initialValue: configuration)
        _currentAnalysis = State(initialValue: analysis)
        self.frame = frame
        self.onSave = onSave
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Rendering") {
                    LabeledContent("Point size") {
                        HStack {
                            Slider(value: $draft.pointSize, in: 0.5...10, step: 0.5)
                                .frame(width: 220)
                            Text(draft.pointSize.formatted(.number.precision(.fractionLength(1))))
                                .monospacedDigit()
                                .frame(width: 36, alignment: .trailing)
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
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save() }
                }
            }
        }
        .presentationDetents([.large])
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

    private func save() {
        onSave(draft)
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
