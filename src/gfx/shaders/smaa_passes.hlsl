// SMAA 1x (post_aa = 2) for the finished 3D frame, run right after the game's
// final composite pass and before the HUD draws (see post_aa.cpp).
//
// Three passes over a copy of the frame, using the reference implementation
// (smaa/SMAA.hlsl, MIT, github.com/iryoku/smaa) in its D3D9 (SMAA_HLSL_3)
// form with the ULTRA preset:
//   1. EdgeVS/EdgePS: luma edges -> edges target (cleared to 0; discards)
//   2. BlendVS/BlendPS: blending weights from edges + AreaTex + SearchTex
//   3. NeighborVS/NeighborPS: blend the frame with its neighbours -> frame
//
// Edge detection is a copy of SMAALumaEdgeDetectionPS with one change: on the
// HDR add-on's FP16 target, luma above 0.8 is soft-compressed towards 1.0
// (values there are gamma-encoded SDR with overrange above 1.0), so the
// threshold keeps its SDR meaning and bright overrange still shows edges.
//
// Compiled at build time with fxc: vs_3_0 *VS, ps_3_0 *PS.

float4 g_vs_offset : register(c0);   // VS: xy = -1/w, +1/h (D3D9 half-pixel shift in clip space)
float4 g_rt_metrics : register(c4);  // VS + PS: 1/w, 1/h, w, h
float4 g_luma_mode : register(c5);   // PS: x = 1 on a floating-point (HDR) target

#define SMAA_RT_METRICS g_rt_metrics
#define SMAA_HLSL_3 1
#define SMAA_PRESET_ULTRA 1
#include "smaa/SMAA.hlsl"

sampler2D g_color : register(s0);   // frame copy: linear, clamp
sampler2D g_edges : register(s1);   // edges target: linear, clamp
sampler2D g_area : register(s2);    // AreaTex (A8L8): linear, clamp
sampler2D g_search : register(s3);  // SearchTex (L8): point, clamp
sampler2D g_blend : register(s4);   // blend weights: linear, clamp

float4 Shift(float4 pos) { return float4(pos.xy + g_vs_offset.xy, 0, 1); }

// ---- pass 1 ----------------------------------------------------------------
struct EdgeOut {
  float4 pos : POSITION;
  float2 uv : TEXCOORD0;
  float4 offset[3] : TEXCOORD1;
};

EdgeOut EdgeVS(float4 pos : POSITION, float2 uv : TEXCOORD0) {
  EdgeOut o;
  o.pos = Shift(pos);
  o.uv = uv;
  SMAAEdgeDetectionVS(uv, o.offset);
  return o;
}

float LumaAt(float2 uv) {
  float l = dot(tex2Dlod(g_color, float4(uv, 0, 0)).rgb, float3(0.2126, 0.7152, 0.0722));
  if (g_luma_mode.x > 0.5) {
    l = max(l, 0);
    // C1-continuous knee: identity up to 0.8, then approaches 1.0.
    if (l > 0.8) l = 0.8 + 0.2 * (1 - exp(-(l - 0.8) * 5));
  }
  return l;
}

float4 EdgePS(float2 uv : TEXCOORD0, float4 offset[3] : TEXCOORD1) : COLOR {
  const float2 threshold = float2(SMAA_THRESHOLD, SMAA_THRESHOLD);
  const float L = LumaAt(uv);
  const float Lleft = LumaAt(offset[0].xy);
  const float Ltop = LumaAt(offset[0].zw);

  float4 delta;
  delta.xy = abs(L - float2(Lleft, Ltop));
  float2 edges = step(threshold, delta.xy);
  if (dot(edges, float2(1.0, 1.0)) == 0.0) discard;

  const float Lright = LumaAt(offset[1].xy);
  const float Lbottom = LumaAt(offset[1].zw);
  delta.zw = abs(L - float2(Lright, Lbottom));
  float2 maxDelta = max(delta.xy, delta.zw);

  const float Lleftleft = LumaAt(offset[2].xy);
  const float Ltoptop = LumaAt(offset[2].zw);
  delta.zw = abs(float2(Lleft, Ltop) - float2(Lleftleft, Ltoptop));
  maxDelta = max(maxDelta.xy, delta.zw);
  const float finalDelta = max(maxDelta.x, maxDelta.y);

  edges.xy *= step(finalDelta, SMAA_LOCAL_CONTRAST_ADAPTATION_FACTOR * delta.xy);
  return float4(edges, 0, 0);
}

// ---- pass 2 ----------------------------------------------------------------
struct BlendOut {
  float4 pos : POSITION;
  float2 uv : TEXCOORD0;
  float2 pixcoord : TEXCOORD1;
  float4 offset[3] : TEXCOORD2;
};

BlendOut BlendVS(float4 pos : POSITION, float2 uv : TEXCOORD0) {
  BlendOut o;
  o.pos = Shift(pos);
  o.uv = uv;
  SMAABlendingWeightCalculationVS(uv, o.pixcoord, o.offset);
  return o;
}

float4 BlendPS(float2 uv : TEXCOORD0, float2 pixcoord : TEXCOORD1, float4 offset[3] : TEXCOORD2) : COLOR {
  return SMAABlendingWeightCalculationPS(uv, pixcoord, offset, g_edges, g_area, g_search, float4(0, 0, 0, 0));
}

// ---- pass 3 ----------------------------------------------------------------
struct NeighborOut {
  float4 pos : POSITION;
  float2 uv : TEXCOORD0;
  float4 offset : TEXCOORD1;
};

NeighborOut NeighborVS(float4 pos : POSITION, float2 uv : TEXCOORD0) {
  NeighborOut o;
  o.pos = Shift(pos);
  o.uv = uv;
  SMAANeighborhoodBlendingVS(uv, o.offset);
  return o;
}

float4 NeighborPS(float2 uv : TEXCOORD0, float4 offset : TEXCOORD1) : COLOR {
  return SMAANeighborhoodBlendingPS(uv, offset, g_color, g_blend);
}
