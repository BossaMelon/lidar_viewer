import MetalKit
import simd

struct CameraState: Equatable {
    var yaw: Float = -.pi / 4
    var pitch: Float = -.pi / 3
    var distance: Float = 25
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
    private var pointCapacity = 0
    private var pointCount = 0
    private var axisBuffer: MTLBuffer?
    private var projection = matrix_identity_float4x4
    private(set) var camera = CameraState()
    var configuration = PointCloudConfiguration()
    var analysis = FrameAnalysis.empty
    private(set) var generation: UInt64 = 0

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
        pointCount = frame.pointCount
        ensurePointCapacity(frame.vertices.count)
        guard let pointBuffer else { return }
        frame.vertices.withUnsafeBytes { bytes in
            if let source = bytes.baseAddress, !bytes.isEmpty {
                pointBuffer.contents().copyMemory(from: source, byteCount: bytes.count)
            }
        }
    }

    func orbit(delta: CGSize) {
        camera.yaw += Float(delta.width) * 0.006
        camera.pitch = min(-0.05, max(-1.52, camera.pitch + Float(delta.height) * 0.006))
    }

    func zoom(scale: CGFloat) {
        camera.distance = min(150, max(1, camera.distance / Float(scale)))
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

    private func ensurePointCapacity(_ bytes: Int) {
        guard bytes > pointCapacity else { return }
        var capacity = max(4096, pointCapacity)
        while capacity < bytes { capacity *= 2 }
        pointBuffer = device.makeBuffer(length: capacity, options: .storageModeShared)
        pointCapacity = capacity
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
    return translation * rotationX * rotationZ
}
