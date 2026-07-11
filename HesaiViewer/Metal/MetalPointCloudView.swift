import MetalKit
import SwiftUI

struct MetalPointCloudView: UIViewRepresentable {
    let frame: RenderFrame?
    let configuration: PointCloudConfiguration
    let analysis: FrameAnalysis

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> MTKView {
        let view = MTKView(frame: .zero, device: MTLCreateSystemDefaultDevice())
        context.coordinator.renderer = PointCloudRenderer(view: view)
        let pan = UIPanGestureRecognizer(target: context.coordinator, action: #selector(Coordinator.pan(_:)))
        let pinch = UIPinchGestureRecognizer(target: context.coordinator, action: #selector(Coordinator.pinch(_:)))
        view.addGestureRecognizer(pan)
        view.addGestureRecognizer(pinch)
        return view
    }

    func updateUIView(_ view: MTKView, context: Context) {
        context.coordinator.renderer?.configuration = configuration
        context.coordinator.renderer?.analysis = analysis
        if let frame {
            context.coordinator.renderer?.update(frame: frame)
        } else {
            context.coordinator.renderer?.clear()
        }
    }

    @MainActor
    final class Coordinator: NSObject {
        var renderer: PointCloudRenderer?
        private var lastPan = CGPoint.zero

        @objc func pan(_ recognizer: UIPanGestureRecognizer) {
            let position = recognizer.translation(in: recognizer.view)
            if recognizer.state == .began { lastPan = .zero }
            let delta = CGSize(width: position.x - lastPan.x, height: position.y - lastPan.y)
            renderer?.orbit(delta: delta)
            lastPan = position
        }

        @objc func pinch(_ recognizer: UIPinchGestureRecognizer) {
            renderer?.zoom(scale: recognizer.scale)
            recognizer.scale = 1
        }

    }
}
