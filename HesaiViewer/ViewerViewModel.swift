import Foundation
import UIKit

@MainActor
final class ViewerViewModel: ObservableObject {
    @Published private(set) var frame: RenderFrame?
    @Published private(set) var statistics = ViewerStatistics()
    @Published private(set) var displayedFPS: Double = 0
    @Published private(set) var receiverState = "Waiting for lidar data"
    @Published private(set) var configuration = PointCloudConfiguration()
    @Published private(set) var analysis = FrameAnalysis.empty
    @Published private(set) var listeningPort: UInt16

    private var source: PointFrameSource
    private let sourceFactory: ((UInt16) -> PointFrameSource)?
    private let persistsListeningPort: Bool
    private var timer: Timer?
    private var presentationTimes: [TimeInterval] = []
    private var presentationPaused = false
    private var sourceStarted = false

    private static let listeningPortKey = "udpListeningPort"

    init(
        source: PointFrameSource? = nil,
        sourceFactory: ((UInt16) -> PointFrameSource)? = nil,
        initialPort: UInt16 = AppConstants.udpPort
    ) {
        if let source {
            self.source = source
            self.sourceFactory = sourceFactory
            self.listeningPort = initialPort
            self.persistsListeningPort = false
        } else if let sourceFactory {
            self.source = sourceFactory(initialPort)
            self.sourceFactory = sourceFactory
            self.listeningPort = initialPort
            self.persistsListeningPort = false
        } else if ProcessInfo.processInfo.arguments.contains("--synthetic-points") {
            self.source = SyntheticPointSource()
            self.sourceFactory = nil
            self.listeningPort = initialPort
            self.persistsListeningPort = false
        } else {
            let storedPort = UserDefaults.standard.integer(forKey: Self.listeningPortKey)
            let port = Self.resolvedListeningPort(storedValue: storedPort)
            let factory: (UInt16) -> PointFrameSource = { NativePointFrameSource(port: $0) }
            self.source = factory(port)
            self.sourceFactory = factory
            self.listeningPort = port
            self.persistsListeningPort = true
        }
        if ProcessInfo.processInfo.arguments.contains("--active-field-x") {
            configuration.activeField = .x
        }
        if ProcessInfo.processInfo.arguments.contains("--color-mode-jet") {
            configuration.colorMode = .jet
        }
    }

    static func resolvedListeningPort(storedValue: Int) -> UInt16 {
        guard let port = UInt16(exactly: storedValue), port > 0 else {
            return AppConstants.udpPort
        }
        return port
    }

    func start() {
        guard timer == nil else { return }
        if !sourceStarted {
            if let error = source.start() {
                receiverState = error
                return
            }
            sourceStarted = true
        }
        UIApplication.shared.isIdleTimerDisabled = true
        poll()
        let pollInterval = 1.0 / Double(AppConstants.targetFramesPerSecond)
        timer = Timer.scheduledTimer(withTimeInterval: pollInterval, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.poll() }
        }
    }

    func stop() {
        timer?.invalidate()
        timer = nil
        if sourceStarted {
            source.stop()
            sourceStarted = false
        }
        UIApplication.shared.isIdleTimerDisabled = false
        presentationTimes.removeAll()
        displayedFPS = 0
        frame = nil
        statistics = ViewerStatistics()
        analysis = .empty
        receiverState = "Waiting for lidar data"
    }

    func poll() {
        guard !presentationPaused else { return }
        statistics = source.statistics()
        guard let latest = source.takeLatestFrame() else { return }
        frame = latest
        analysis = FrameAnalysis.analyze(frame: latest, field: configuration.activeField)
        receiverState = "Point cloud active"
        let now = ProcessInfo.processInfo.systemUptime
        presentationTimes.append(now)
        presentationTimes.removeAll { now - $0 > 1 }
        if presentationTimes.count > 1, let first = presentationTimes.first {
            displayedFPS = Double(presentationTimes.count - 1) / (now - first)
        }
    }

    func setPresentationPaused(_ paused: Bool) {
        presentationPaused = paused
        if !paused {
            poll()
        }
    }

    func setListeningPort(_ port: UInt16) {
        guard port > 0, port != listeningPort else { return }
        let wasStarted = sourceStarted
        timer?.invalidate()
        timer = nil
        if sourceStarted {
            source.stop()
            sourceStarted = false
        }
        if let sourceFactory {
            source = sourceFactory(port)
        }
        listeningPort = port
        if persistsListeningPort {
            UserDefaults.standard.set(Int(port), forKey: Self.listeningPortKey)
        }
        clearPublishedState()
        if wasStarted {
            start()
        }
    }

    func applyConfiguration(_ value: PointCloudConfiguration) {
        configuration = value
        if let frame {
            analysis = FrameAnalysis.analyze(frame: frame, field: value.activeField)
        }
    }

    var primaryStatusText: String {
        let points = frame?.pointCount ?? 0
        return String(
            format: "FPS: %.1f | Points: %@ | Packets: %@",
            displayedFPS,
            points.formatted(),
            statistics.receivedPackets.formatted()
        )
    }

    var secondaryStatusText: String {
        String(
            format: "Seq gaps: %@ | Dropped scans: %@ | Parse errors: %@ | UI replaced: %@",
            statistics.sequenceGaps.formatted(),
            statistics.droppedScans.formatted(),
            statistics.parseErrors.formatted(),
            statistics.uiReplaced.formatted()
        )
    }

    private func clearPublishedState() {
        presentationTimes.removeAll()
        displayedFPS = 0
        frame = nil
        statistics = ViewerStatistics()
        analysis = .empty
        receiverState = "Waiting for lidar data"
    }
}
