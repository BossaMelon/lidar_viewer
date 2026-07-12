import SwiftUI

enum AppConstants {
    static let udpPort: UInt16 = 7505
    static let targetFramesPerSecond = 10
}

@main
struct LidarViewerApp: App {
    var body: some Scene {
        WindowGroup {
            ViewerView()
        }
    }
}
