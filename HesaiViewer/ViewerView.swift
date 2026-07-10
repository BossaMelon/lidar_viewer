import SwiftUI

struct ViewerView: View {
    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            Text("Waiting for lidar data")
                .foregroundStyle(.white)
                .monospacedDigit()
        }
    }
}
