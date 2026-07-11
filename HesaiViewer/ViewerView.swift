import SwiftUI

private struct SettingsPresentation: Identifiable {
    let id = UUID()
    let configuration: PointCloudConfiguration
    let analysis: FrameAnalysis
    let frame: RenderFrame?
    let ipAddresses: [String]
    let listeningPort: UInt16
}

struct ViewerView: View {
    @Environment(\.scenePhase) private var scenePhase
    @StateObject private var model = ViewerViewModel()
    @State private var settingsPresentation: SettingsPresentation?

    var body: some View {
        ZStack {
            MetalPointCloudView(
                frame: model.frame,
                configuration: model.configuration,
                analysis: model.analysis
            )
                .ignoresSafeArea()
                .accessibilityLabel(model.receiverState)

            VStack(alignment: .leading, spacing: 3) {
                Text(model.primaryStatusText)
                    .font(.system(size: 12, weight: .semibold, design: .monospaced))
                Text(model.secondaryStatusText)
                    .font(.system(size: 12, weight: .semibold, design: .monospaced))
                if model.frame == nil || model.receiverState != "Point cloud active" {
                    Text(model.receiverState)
                        .font(.system(size: 12, design: .monospaced))
                }
                Spacer()
            }
            .foregroundStyle(.white)
            .padding(.horizontal, 12)
            .padding(.trailing, 56)
            .padding(.top, 8)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            .allowsHitTesting(false)

            VStack(alignment: .trailing, spacing: 16) {
                HStack {
                    Spacer()
                    Button {
                        model.setPresentationPaused(true)
                        settingsPresentation = SettingsPresentation(
                            configuration: model.configuration,
                            analysis: model.analysis,
                            frame: model.frame,
                            ipAddresses: NetworkInterfaceInfo.ipv4Addresses(),
                            listeningPort: model.listeningPort
                        )
                    } label: {
                        Image(systemName: "slider.horizontal.3")
                            .font(.system(size: 17, weight: .semibold))
                            .frame(width: 36, height: 36)
                            .background(.black.opacity(0.65))
                            .clipShape(Circle())
                    }
                    .accessibilityLabel("Point cloud settings")
                    .accessibilityValue(
                        model.configuration.pointSize.formatted(
                            .number.precision(.fractionLength(1))
                        )
                    )
                }
                Spacer()
                ColorLegendView(configuration: model.configuration, analysis: model.analysis)
            }
            .padding(12)

        }
        .background(Color.black)
        .onChange(of: scenePhase, initial: true) { _, phase in
            if phase == .active {
                model.start()
            } else {
                model.stop()
            }
        }
        .sheet(item: $settingsPresentation, onDismiss: {
            model.setPresentationPaused(false)
        }) { presentation in
            ViewerSettingsView(
                configuration: presentation.configuration,
                analysis: presentation.analysis,
                frame: presentation.frame,
                ipAddresses: presentation.ipAddresses,
                listeningPort: presentation.listeningPort,
                onApply: { configuration in
                    model.applyConfiguration(configuration)
                },
                onSavePort: { port in
                    model.setListeningPort(port)
                }
            )
        }
    }
}
