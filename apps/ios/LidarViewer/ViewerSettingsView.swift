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
    @FocusState private var portFieldFocused: Bool
    @State private var draft: PointCloudConfiguration
    @State private var currentAnalysis: FrameAnalysis
    @State private var portText: String
    let frame: RenderFrame?
    let ipAddresses: [String]
    let originalListeningPort: UInt16
    @State private var previewSession: SettingsPreviewSession
    let onSavePort: (UInt16) -> Void

    init(
        configuration: PointCloudConfiguration,
        analysis: FrameAnalysis,
        frame: RenderFrame?,
        ipAddresses: [String],
        listeningPort: UInt16,
        onApply: @escaping (PointCloudConfiguration) -> Void,
        onSavePort: @escaping (UInt16) -> Void
    ) {
        _draft = State(initialValue: configuration)
        _currentAnalysis = State(initialValue: analysis)
        _portText = State(initialValue: String(listeningPort))
        _previewSession = State(initialValue: SettingsPreviewSession(
            original: configuration,
            apply: onApply
        ))
        self.frame = frame
        self.ipAddresses = ipAddresses
        self.originalListeningPort = listeningPort
        self.onSavePort = onSavePort
    }

    var body: some View {
        NavigationStack {
            Form {
                Section("Network") {
                    LabeledContent("iPhone IP") {
                        Text(ipAddresses.isEmpty ? "Unavailable" : ipAddresses.joined(separator: ", "))
                            .font(.system(.body, design: .monospaced))
                            .textSelection(.enabled)
                            .accessibilityIdentifier("iPhone IP address")
                    }
                    HStack {
                        Text("UDP port")
                        Spacer()
                        TextField("Port", text: $portText)
                            .keyboardType(.numberPad)
                            .multilineTextAlignment(.trailing)
                            .font(.system(.body, design: .monospaced))
                            .frame(width: 100)
                            .textFieldStyle(.plain)
                            .padding(.horizontal, 8)
                            .frame(height: 32)
                            .overlay {
                                RoundedRectangle(cornerRadius: 5)
                                    .stroke(.secondary.opacity(0.45), lineWidth: 1)
                            }
                            .focused($portFieldFocused)
                            .accessibilityIdentifier("UDP port")
                    }
                    if parsedPort == nil {
                        Text("Enter a port from 1 to 65535")
                            .font(.caption)
                            .foregroundStyle(.red)
                    }
                }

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
                        selectedMinimum: minimumBinding,
                        selectedMaximum: maximumBinding
                    )
                    .frame(height: 120)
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
            .navigationTitle("Lidar Viewer Settings")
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
                        .disabled(parsedPort == nil)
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
        .onChange(of: portFieldFocused) { _, focused in
            if focused, portText == String(originalListeningPort) {
                portText = ""
            }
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

    private var parsedPort: UInt16? {
        guard let value = UInt16(portText), value > 0 else { return nil }
        return value
    }

    private func save() {
        guard let port = parsedPort else { return }
        onSavePort(port)
        previewSession.commit(draft)
        dismiss()
    }
}

private struct HistogramView: View {
    let histogram: [Int]
    let minimum: Float
    let maximum: Float
    @Binding var selectedMinimum: Float
    @Binding var selectedMaximum: Float

    var body: some View {
        GeometryReader { proxy in
            ZStack {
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
                }

                rangeHandle(
                    value: $selectedMinimum,
                    limit: selectedMaximum,
                    isMinimum: true,
                    size: proxy.size
                )
                rangeHandle(
                    value: $selectedMaximum,
                    limit: selectedMinimum,
                    isMinimum: false,
                    size: proxy.size
                )
            }
            .coordinateSpace(name: "histogram-range")
        }
        .clipShape(RoundedRectangle(cornerRadius: 6))
    }

    private func rangeHandle(
        value: Binding<Float>,
        limit: Float,
        isMinimum: Bool,
        size: CGSize
    ) -> some View {
        let width = size.width
        let span = max(maximum - minimum, Float.leastNonzeroMagnitude)
        let fraction = min(1, max(0, (value.wrappedValue - minimum) / span))
        return Rectangle()
            .fill(.yellow)
            .frame(width: 3)
            .frame(width: 44)
            .contentShape(Rectangle())
            .position(x: CGFloat(fraction) * width, y: size.height / 2)
            .gesture(
                DragGesture(minimumDistance: 0, coordinateSpace: .named("histogram-range"))
                    .onChanged { gesture in
                        let rawValue = minimum + Float(min(1, max(0, gesture.location.x / width))) * span
                        value.wrappedValue = isMinimum ? min(rawValue, limit) : max(rawValue, limit)
                    }
            )
            .accessibilityLabel(isMinimum ? "Minimum range handle" : "Maximum range handle")
            .accessibilityValue(value.wrappedValue.formatted(.number.precision(.fractionLength(3))))
            .accessibilityIdentifier(isMinimum ? "Minimum range handle" : "Maximum range handle")
    }
}
