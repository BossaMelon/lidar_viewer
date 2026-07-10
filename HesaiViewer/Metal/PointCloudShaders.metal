#include <metal_stdlib>
using namespace metal;

struct CameraUniforms {
    float4x4 modelViewProjection;
    float pointSize;
    uint activeField;
    uint colorMode;
    float colorMinimum;
    float colorMaximum;
    float timestampBase;
    uint padding0;
    uint padding1;
};

struct PointOutput {
    float4 position [[position]];
    float pointSize [[point_size]];
    float4 color;
};

struct PointVertex {
    packed_float3 position;
    float intensity;
    float timestamp;
};

float pointField(PointVertex point, uint field, float timestampBase) {
    switch (field) {
        case 1: return point.position.x;
        case 2: return point.position.y;
        case 3: return point.position.z;
        case 4: return point.intensity;
        case 5: return point.timestamp - timestampBase;
        default: return 0.0;
    }
}

float3 gradient5(float value, float3 a, float3 b, float3 c, float3 d, float3 e) {
    const float scaled = clamp(value, 0.0, 1.0) * 4.0;
    if (scaled < 1.0) return mix(a, b, scaled);
    if (scaled < 2.0) return mix(b, c, scaled - 1.0);
    if (scaled < 3.0) return mix(c, d, scaled - 2.0);
    return mix(d, e, scaled - 3.0);
}

float3 gradient7(
    float value,
    float3 a,
    float3 b,
    float3 c,
    float3 d,
    float3 e,
    float3 f,
    float3 g
) {
    const float scaled = clamp(value, 0.0, 1.0) * 6.0;
    if (scaled < 1.0) return mix(a, b, scaled);
    if (scaled < 2.0) return mix(b, c, scaled - 1.0);
    if (scaled < 3.0) return mix(c, d, scaled - 2.0);
    if (scaled < 4.0) return mix(d, e, scaled - 3.0);
    if (scaled < 5.0) return mix(e, f, scaled - 4.0);
    return mix(f, g, scaled - 5.0);
}

float3 pointColor(float value, uint mode) {
    const float t = clamp(value, 0.0, 1.0);
    switch (mode) {
        case 1: return float3(t);
        case 2: return clamp(float3(
            1.5 - abs(4.0 * t - 3.0),
            1.5 - abs(4.0 * t - 2.0),
            1.5 - abs(4.0 * t - 1.0)
        ), 0.0, 1.0);
        case 3: return gradient7(t, float3(0.18995, 0.07176, 0.23217), float3(0.27628, 0.42118, 0.89123), float3(0.15844, 0.73551, 0.92305), float3(0.23874, 0.87998, 0.42617), float3(0.83151, 0.78464, 0.06496), float3(0.98527, 0.47031, 0.02587), float3(0.47960, 0.01583, 0.01055));
        case 4: return gradient5(t, float3(0.267, 0.005, 0.329), float3(0.230, 0.322, 0.546), float3(0.128, 0.567, 0.551), float3(0.369, 0.789, 0.383), float3(0.993, 0.906, 0.144));
        case 5: return gradient5(t, float3(0.050, 0.030, 0.528), float3(0.495, 0.012, 0.658), float3(0.798, 0.280, 0.470), float3(0.973, 0.586, 0.252), float3(0.940, 0.975, 0.131));
        case 6: return gradient5(t, float3(0.001, 0.000, 0.014), float3(0.258, 0.039, 0.406), float3(0.578, 0.148, 0.404), float3(0.865, 0.317, 0.226), float3(0.987, 0.991, 0.750));
        case 7: return gradient5(t, float3(0), float3(0.75, 0, 0), float3(1, 0.55, 0), float3(1, 1, 0), float3(1));
        case 8: return mix(float3(0, 1, 1), float3(1, 0, 1), t);
        case 9: return gradient5(t, float3(0, 0.1, 0.8), float3(0.5, 0.55, 0.9), float3(1), float3(0.9, 0.5, 0.5), float3(0.8, 0, 0));
        default: return float3(0.95, 0.97, 1.0);
    }
}

vertex PointOutput pointVertex(
    uint vertexID [[vertex_id]],
    const device PointVertex *vertices [[buffer(0)]],
    constant CameraUniforms &uniforms [[buffer(1)]]
) {
    PointOutput output;
    const PointVertex point = vertices[vertexID];
    output.position = uniforms.modelViewProjection * float4(point.position, 1.0);
    output.pointSize = uniforms.pointSize;
    const float scalar = pointField(point, uniforms.activeField, uniforms.timestampBase);
    const float denominator = max(uniforms.colorMaximum - uniforms.colorMinimum, 1e-12);
    output.color = float4(pointColor((scalar - uniforms.colorMinimum) / denominator, uniforms.colorMode), 1.0);
    return output;
}

fragment float4 pointFragment(PointOutput input [[stage_in]]) {
    return input.color;
}

struct AxisVertex {
    float4 position;
    float4 color;
};

struct AxisOutput {
    float4 position [[position]];
    float4 color;
};

vertex AxisOutput axisVertex(
    uint vertexID [[vertex_id]],
    const device AxisVertex *vertices [[buffer(0)]],
    constant CameraUniforms &uniforms [[buffer(1)]]
) {
    AxisOutput output;
    output.position = uniforms.modelViewProjection * vertices[vertexID].position;
    output.color = vertices[vertexID].color;
    return output;
}

fragment float4 axisFragment(AxisOutput input [[stage_in]]) {
    return input.color;
}
