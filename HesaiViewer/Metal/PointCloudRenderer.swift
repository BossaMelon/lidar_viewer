import MetalKit
import simd

struct CameraState: Equatable {
    var yaw: Float = -.pi / 4
    var pitch: Float = -.pi / 3
    var distance: Float = 8
    var focus = SIMD3<Float>.zero

    var screenRight: SIMD3<Float> {
        SIMD3(cos(yaw), -sin(yaw), 0)
    }

    var screenUp: SIMD3<Float> {
        SIMD3(cos(pitch) * sin(yaw), cos(pitch) * cos(yaw), -sin(pitch))
    }
}

private struct CameraUniforms {
    var modelViewProjection: simd_float4x4
    var pointSize: Float
    var activeField: UInt32
    var colorMode: UInt32
    var colorMinimum: Float
    var colorMaximum: Float
    var timestampBase: Float
    var padding0: UInt32 = 0
    var padding1: UInt32 = 0
}

private struct AxisVertex {
    var position: SIMD4<Float>
    var color: SIMD4<Float>
}

@MainActor
final class PointCloudRenderer: NSObject, MTKViewDelegate {
    private let device: MTLDevice
    private let commandQueue: MTLCommandQueue
    private let pointPipeline: MTLRenderPipelineState
    private let axisPipeline: MTLRenderPipelineState
    private let depthState: MTLDepthStencilState
    private var pointBuffer: MTLBuffer?
    private var pointCount = 0
    private var axisBuffer: MTLBuffer?
    private var projection = matrix_identity_float4x4
    private(set) var camera = CameraState()
    private var isInitialCameraFitPending = true
    var configuration = PointCloudConfiguration()
    var analysis = FrameAnalysis.empty
    private(set) var generation: UInt64 = 0
    var pointBufferIdentity: ObjectIdentifier? {
        pointBuffer.map { ObjectIdentifier($0 as AnyObject) }
    }

    init?(view: MTKView) {
        precondition(MemoryLayout<RenderPoint>.stride == 20)
        precondition(MemoryLayout<CameraUniforms>.stride == 96)
        guard
            let device = view.device ?? MTLCreateSystemDefaultDevice(),
            let commandQueue = device.makeCommandQueue(),
            let library = device.makeDefaultLibrary(),
            let pointVertex = library.makeFunction(name: "pointVertex"),
            let pointFragment = library.makeFunction(name: "pointFragment"),
            let axisVertex = library.makeFunction(name: "axisVertex"),
            let axisFragment = library.makeFunction(name: "axisFragment")
        else { return nil }

        let pointDescriptor = MTLRenderPipelineDescriptor()
        pointDescriptor.vertexFunction = pointVertex
        pointDescriptor.fragmentFunction = pointFragment
        pointDescriptor.colorAttachments[0].pixelFormat = view.colorPixelFormat
        pointDescriptor.depthAttachmentPixelFormat = .depth32Float

        let axisDescriptor = MTLRenderPipelineDescriptor()
        axisDescriptor.vertexFunction = axisVertex
        axisDescriptor.fragmentFunction = axisFragment
        axisDescriptor.colorAttachments[0].pixelFormat = view.colorPixelFormat
        axisDescriptor.depthAttachmentPixelFormat = .depth32Float

        let depthDescriptor = MTLDepthStencilDescriptor()
        depthDescriptor.depthCompareFunction = .lessEqual
        depthDescriptor.isDepthWriteEnabled = true

        do {
            pointPipeline = try device.makeRenderPipelineState(descriptor: pointDescriptor)
            axisPipeline = try device.makeRenderPipelineState(descriptor: axisDescriptor)
            guard let createdDepthState = device.makeDepthStencilState(descriptor: depthDescriptor) else {
                return nil
            }
            depthState = createdDepthState
        } catch {
            return nil
        }
        self.device = device
        self.commandQueue = commandQueue
        super.init()
        view.device = device
        view.depthStencilPixelFormat = .depth32Float
        view.delegate = self
        view.clearColor = MTLClearColorMake(0, 0, 0, 1)
        view.preferredFramesPerSecond = 60
        view.enableSetNeedsDisplay = false
        view.isPaused = false
        axisBuffer = makeAxisBuffer()
    }

    func update(frame: RenderFrame) {
        guard frame.generation != generation else { return }
        generation = frame.generation
        fitInitialCameraIfNeeded(frame: frame)
        pointCount = frame.pointCount
        pointBuffer = frame.vertices.withUnsafeBytes { bytes in
            guard let source = bytes.baseAddress, !bytes.isEmpty else { return nil }
            return device.makeBuffer(
                bytes: source,
                length: bytes.count,
                options: .storageModeShared
            )
        }
    }

    func clear() {
        pointBuffer = nil
        pointCount = 0
        generation = 0
    }

    func orbit(delta: CGSize) {
        isInitialCameraFitPending = false
        camera.yaw += Float(delta.width) * 0.006
        camera.pitch = min(-0.05, max(-1.52, camera.pitch + Float(delta.height) * 0.006))
    }

    func zoom(scale: CGFloat) {
        isInitialCameraFitPending = false
        camera.distance = min(150, max(1, camera.distance / Float(scale)))
    }

    func translate(delta: CGSize, viewportSize: CGSize) {
        isInitialCameraFitPending = false
        guard viewportSize.height > 0 else { return }
        let worldPerPixel = 2 * camera.distance * tan(Float.pi / 6) / Float(viewportSize.height)
        camera.focus -= camera.screenRight * Float(delta.width) * worldPerPixel
        camera.focus += camera.screenUp * Float(delta.height) * worldPerPixel
    }

    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {
        let aspect = Float(max(size.width, 1) / max(size.height, 1))
        projection = perspective(fovY: .pi / 3, aspect: aspect, near: 0.05, far: 500)
    }

    func draw(in view: MTKView) {
        guard
            let descriptor = view.currentRenderPassDescriptor,
            let drawable = view.currentDrawable,
            let commandBuffer = commandQueue.makeCommandBuffer(),
            let encoder = commandBuffer.makeRenderCommandEncoder(descriptor: descriptor)
        else { return }

        var uniforms = CameraUniforms(
            modelViewProjection: projection * viewMatrix(camera: camera),
            pointSize: configuration.pointSize,
            activeField: configuration.activeField.shaderIndex,
            colorMode: configuration.effectiveColorMode.shaderIndex,
            colorMinimum: configuration.colorMinimum ?? analysis.minimum,
            colorMaximum: configuration.colorMaximum ?? analysis.maximum,
            timestampBase: analysis.timestampBase
        )
        if let pointBuffer, pointCount > 0 {
            encoder.setRenderPipelineState(pointPipeline)
            encoder.setDepthStencilState(depthState)
            encoder.setVertexBuffer(pointBuffer, offset: 0, index: 0)
            encoder.setVertexBytes(&uniforms, length: MemoryLayout<CameraUniforms>.stride, index: 1)
            encoder.drawPrimitives(type: .point, vertexStart: 0, vertexCount: pointCount)
        }
        if let axisBuffer {
            encoder.setRenderPipelineState(axisPipeline)
            encoder.setDepthStencilState(depthState)
            encoder.setVertexBuffer(axisBuffer, offset: 0, index: 0)
            encoder.setVertexBytes(&uniforms, length: MemoryLayout<CameraUniforms>.stride, index: 1)
            encoder.drawPrimitives(type: .line, vertexStart: 0, vertexCount: 6)
        }
        encoder.endEncoding()
        commandBuffer.present(drawable)
        commandBuffer.commit()
    }

    private func makeAxisBuffer() -> MTLBuffer? {
        let origin = SIMD4<Float>(0, 0, 0, 1)
        let vertices = [
            AxisVertex(position: origin, color: SIMD4<Float>(1, 0.12, 0.12, 1)),
            AxisVertex(position: SIMD4<Float>(0.5, 0, 0, 1), color: SIMD4<Float>(1, 0.12, 0.12, 1)),
            AxisVertex(position: origin, color: SIMD4<Float>(0.12, 1, 0.12, 1)),
            AxisVertex(position: SIMD4<Float>(0, 0.5, 0, 1), color: SIMD4<Float>(0.12, 1, 0.12, 1)),
            AxisVertex(position: origin, color: SIMD4<Float>(0.2, 0.45, 1, 1)),
            AxisVertex(position: SIMD4<Float>(0, 0, 0.5, 1), color: SIMD4<Float>(0.2, 0.45, 1, 1)),
        ]
        return device.makeBuffer(
            bytes: vertices,
            length: vertices.count * MemoryLayout<AxisVertex>.stride,
            options: .storageModeShared
        )
    }

    private func fitInitialCameraIfNeeded(frame: RenderFrame) {
        guard isInitialCameraFitPending, frame.pointCount > 0 else { return }
        let stride = MemoryLayout<RenderPoint>.stride
        guard frame.vertices.count >= frame.pointCount * stride else { return }

        var radii = [Float]()
        radii.reserveCapacity(frame.pointCount)
        frame.vertices.withUnsafeBytes { bytes in
            for index in 0..<frame.pointCount {
                let point = bytes.loadUnaligned(
                    fromByteOffset: index * stride,
                    as: RenderPoint.self
                )
                guard point.x.isFinite, point.y.isFinite, point.z.isFinite else { continue }
                let radius = hypot(hypot(point.x, point.y), point.z)
                guard radius.isFinite else { continue }
                radii.append(radius)
            }
        }
        guard !radii.isEmpty else { return }

        radii.sort()
        let percentileIndex = Int(floor(Float(radii.count - 1) * 0.95))
        camera.distance = min(150, max(5, radii[percentileIndex] * 1.5))
        isInitialCameraFitPending = false
    }
}

private func perspective(fovY: Float, aspect: Float, near: Float, far: Float) -> simd_float4x4 {
    let y = 1 / tan(fovY * 0.5)
    let x = y / aspect
    let z = far / (near - far)
    return simd_float4x4(columns: (
        SIMD4<Float>(x, 0, 0, 0),
        SIMD4<Float>(0, y, 0, 0),
        SIMD4<Float>(0, 0, z, -1),
        SIMD4<Float>(0, 0, z * near, 0)
    ))
}

private func viewMatrix(camera: CameraState) -> simd_float4x4 {
    let rotationX = simd_float4x4(SIMD4<Float>(1, 0, 0, 0),
                                  SIMD4<Float>(0, cos(camera.pitch), sin(camera.pitch), 0),
                                  SIMD4<Float>(0, -sin(camera.pitch), cos(camera.pitch), 0),
                                  SIMD4<Float>(0, 0, 0, 1))
    let rotationZ = simd_float4x4(SIMD4<Float>(cos(camera.yaw), sin(camera.yaw), 0, 0),
                                  SIMD4<Float>(-sin(camera.yaw), cos(camera.yaw), 0, 0),
                                  SIMD4<Float>(0, 0, 1, 0),
                                  SIMD4<Float>(0, 0, 0, 1))
    var translation = matrix_identity_float4x4
    translation.columns.3.z = -camera.distance
    var focusTranslation = matrix_identity_float4x4
    focusTranslation.columns.3 = SIMD4(-camera.focus, 1)
    return translation * rotationX * rotationZ * focusTranslation
}
