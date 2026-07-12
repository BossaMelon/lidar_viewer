import Foundation
import Darwin

struct ViewerStatistics {
    var receivedPackets: UInt64 = 0
    var parsedPackets: UInt64 = 0
    var parseErrors: UInt64 = 0
    var completedFrames: UInt64 = 0
    var sequenceGaps: UInt64 = 0
    var droppedScans: UInt64 = 0
    var latestFrameBlocks: UInt64 = 0
    var currentFrameBlocks: UInt64 = 0
    var uiReplaced: UInt64 = 0
    var socketReceiveBufferBytes: Int = 0
}

@MainActor
protocol PointFrameSource: AnyObject {
    func start() -> String?
    func stop()
    func takeLatestFrame() -> RenderFrame?
    func statistics() -> ViewerStatistics
}

@MainActor
final class NativePointFrameSource: PointFrameSource {
    private let receiver: HPReceiver

    init(port: UInt16) {
        receiver = HPReceiver(port: port)
    }

    func start() -> String? { receiver.start() }
    func stop() { receiver.stop() }

    func takeLatestFrame() -> RenderFrame? {
        guard let frame = receiver.takeLatestFrame() else { return nil }
        return RenderFrame(
            vertices: frame.vertices,
            pointCount: Int(frame.pointCount),
            generation: frame.generation
        )
    }

    func statistics() -> ViewerStatistics {
        let value = receiver.statistics()
        return ViewerStatistics(
            receivedPackets: value.receivedPackets,
            parsedPackets: value.parsedPackets,
            parseErrors: value.parseErrors,
            completedFrames: value.completedFrames,
            sequenceGaps: value.sequenceGaps,
            droppedScans: value.droppedScans,
            latestFrameBlocks: value.latestFrameBlocks,
            currentFrameBlocks: value.currentFrameBlocks,
            uiReplaced: value.uiReplaced,
            socketReceiveBufferBytes: value.socketReceiveBufferBytes
        )
    }
}

enum NetworkInterfaceInfo {
    static func ipv4Addresses() -> [String] {
        var interfaces: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&interfaces) == 0, let first = interfaces else { return [] }
        defer { freeifaddrs(interfaces) }

        var addresses: [(interface: String, address: String)] = []
        for pointer in sequence(first: first, next: { $0.pointee.ifa_next }) {
            let interface = pointer.pointee
            guard let address = interface.ifa_addr,
                  address.pointee.sa_family == UInt8(AF_INET),
                  interface.ifa_flags & UInt32(IFF_UP) != 0,
                  interface.ifa_flags & UInt32(IFF_LOOPBACK) == 0 else { continue }
            var socketAddress = address.pointee
            var host = [CChar](repeating: 0, count: Int(NI_MAXHOST))
            guard getnameinfo(
                &socketAddress,
                socklen_t(address.pointee.sa_len),
                &host,
                socklen_t(host.count),
                nil,
                0,
                NI_NUMERICHOST
            ) == 0 else { continue }
            let value = String(cString: host)
            let name = String(cString: interface.ifa_name)
            guard !value.hasPrefix("169.254."), !addresses.contains(where: { $0.address == value }) else { continue }
            addresses.append((name, value))
        }
        return preferredIPv4Addresses(from: addresses)
    }

    static func preferredIPv4Addresses(
        from addresses: [(interface: String, address: String)]
    ) -> [String] {
        let wifi = addresses.filter { $0.interface == "en0" }.map(\.address)
        if !wifi.isEmpty { return wifi.sorted() }
        return addresses.map(\.address).filter(isPrivateIPv4).sorted()
    }

    private static func isPrivateIPv4(_ address: String) -> Bool {
        if address.hasPrefix("10.") || address.hasPrefix("192.168.") { return true }
        let components = address.split(separator: ".")
        guard components.count == 4, components[0] == "172", let second = Int(components[1]) else { return false }
        return (16...31).contains(second)
    }
}
