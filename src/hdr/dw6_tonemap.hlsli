// Shared math for DW6's HDRLighting-style tonemap passes (0xE87C1C3B,
// 0x4377DC48, 0x36D1BBC4, 0x36A4B183), rebuilt from the shipped ps_2_0
// bytecode. Must stay within ps_2_0 limits (64 ALU, c0-c31), so it cannot read
// the RenoDX injection constants; it only removes the SDR ceiling.
//
// s0 = glow/emissive (scaled by adaptation .x), s1 = scene,
// s3 = 1x1 adaptation: .x glow scale, .y adapted luminance (blue shift),
//      .z key, .w 1/Lwhite^2 (extended Reinhard).

static const float3 DW6_LUMA = float3(0.298911989, 0.586610973, 0.114478);

struct DW6Scene {
  float4 color;  // scene + glow, alpha carried through like the original
  float3 glow;
  float4 adapt;
};

DW6Scene DW6SampleScene(sampler2D glow_tex, sampler2D scene_tex, sampler2D adapt_tex, float2 uv) {
  DW6Scene s;
  s.adapt = tex2D(adapt_tex, float2(0.5, 0.5));
  float4 glow = tex2D(glow_tex, uv);
  glow.rgb *= s.adapt.x;
  s.glow = glow.rgb;
  s.color = tex2D(scene_tex, uv) + glow;
  return s;
}

// Returns the per-pixel scale (tonemapped / input luminance).
// Vanilla: extended Reinhard, which flattens toward 1.0 and is then clipped.
// HDR: identical up to Reinhard 0.8 (scaled luminance 4); past that it follows
// the curve's tangent there, so highlights keep growing instead of clipping.
// The swap-chain shader rolls them off to the display's peak.
float DW6ToneScale(float lum, float4 adapt) {
  float root = sqrt(lum);
  float scaled = lum * root * (adapt.z + root) / (adapt.z + lum);
  float reinhard = scaled * (1 + adapt.w * scaled) / (1 + scaled);
  float extended = max(reinhard, 0.8 + 0.04 * (scaled - 4.0));
  return (scaled > 4.0 ? extended : reinhard) / lum;
}

// Night-time blue shift (scotopic tint), driven by g_BlueShiftParam.
float3 DW6BlueShift(float3 glow, float adapted_lum, float4 param) {
  float strength = saturate((param.y * adapted_lum + param.x) / (adapted_lum + param.x));
  float scotopic = saturate(dot(glow, float3(-0.113150001, 0.52224803, 0.429589987)));
  return float3(1.04999995, 0.970000029, 1.26999998) * (scotopic / (scotopic + param.z)) * strength;
}
