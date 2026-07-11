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
        context.coordinator.installGestures(on: view)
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
    final class Coordinator: NSObject, UIGestureRecognizerDelegate {
        var renderer: PointCloudRenderer?

        func installGestures(on view: MTKView) {
            let orbit = UIPanGestureRecognizer(target: self, action: #selector(orbit(_:)))
            orbit.minimumNumberOfTouches = 1
            orbit.maximumNumberOfTouches = 1

            let translation = UIPanGestureRecognizer(target: self, action: #selector(translate(_:)))
            translation.minimumNumberOfTouches = 2
            translation.maximumNumberOfTouches = 2

            let pinch = UIPinchGestureRecognizer(target: self, action: #selector(pinch(_:)))
            for recognizer in [orbit, translation, pinch] {
                recognizer.delegate = self
                view.addGestureRecognizer(recognizer)
            }
        }

        @objc private func orbit(_ recognizer: UIPanGestureRecognizer) {
            guard let view = recognizer.view else { return }
            let delta = recognizer.translation(in: view)
            renderer?.orbit(delta: CGSize(width: delta.x, height: delta.y))
            recognizer.setTranslation(.zero, in: view)
        }

        @objc private func translate(_ recognizer: UIPanGestureRecognizer) {
            guard let view = recognizer.view else { return }
            let delta = recognizer.translation(in: view)
            renderer?.translate(delta: CGSize(width: delta.x, height: delta.y), viewportSize: view.bounds.size)
            recognizer.setTranslation(.zero, in: view)
        }

        @objc private func pinch(_ recognizer: UIPinchGestureRecognizer) {
            renderer?.zoom(scale: recognizer.scale)
            recognizer.scale = 1
        }

        func gestureRecognizer(
            _ gestureRecognizer: UIGestureRecognizer,
            shouldRecognizeSimultaneouslyWith otherGestureRecognizer: UIGestureRecognizer
        ) -> Bool {
            let pair = [gestureRecognizer, otherGestureRecognizer]
            return pair.contains { $0 is UIPinchGestureRecognizer }
                && pair.contains { ($0 as? UIPanGestureRecognizer)?.minimumNumberOfTouches == 2 }
        }

    }
}
