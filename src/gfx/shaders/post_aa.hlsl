// Post-process anti-aliasing for the finished 3D frame, run right after the
// game's final composite pass and before the HUD draws (see post_aa.cpp).
//
// An FXAA-style edge filter (after Timothy Lottes' FXAA 3.11 "quality"
// algorithm): find the local edge direction from luma, walk along it in both
// directions to the span ends, then resample across the edge by the distance
// to the nearer end, plus a sub-pixel blend for single-pixel features.
//
// Compiled at build time with fxc: vs_3_0 VSMain, ps_3_0 PSMain.

float4 g_vs_offset : register(c0);  // xy: -1/w, +1/h (D3D9 half-pixel shift in clip space)

struct VSOut {
  float4 pos : POSITION;
  float2 uv : TEXCOORD0;
};

VSOut VSMain(float4 pos : POSITION, float2 uv : TEXCOORD0) {
  VSOut o;
  o.pos = float4(pos.xy + g_vs_offset.xy, 0, 1);
  o.uv = uv;
  return o;
}

sampler2D g_scene : register(s0);    // copy of the frame, linear filtering, clamp
float4 g_params : register(c0);      // xy: 1/w, 1/h; z: 1 = linear HDR values; w: subpixel amount
float4 g_thresholds : register(c1);  // x: edge threshold, y: minimum threshold

float3 Fetch(float2 uv) { return tex2Dlod(g_scene, float4(uv, 0, 0)).rgb; }

float Luma(float3 c) {
  float l = dot(c, float3(0.299, 0.587, 0.114));
  if (g_params.z > 0.5) {
    // Linear HDR: compress to [0,1) and approximate a gamma curve so the
    // thresholds mean the same as on an SDR frame.
    l = max(l, 0);
    l = sqrt(l / (1 + l));
  }
  return l;
}

float LumaAt(float2 uv) { return Luma(Fetch(uv)); }

static const int kSteps = 10;
static const float kStepSize[kSteps] = {1.0, 1.5, 2.0, 2.0, 2.0, 2.0, 2.0, 4.0, 8.0, 8.0};

float4 PSMain(float2 uv : TEXCOORD0) : COLOR {
  const float2 px = g_params.xy;
  const float4 center = tex2Dlod(g_scene, float4(uv, 0, 0));
  const float lM = Luma(center.rgb);
  const float lN = LumaAt(uv + float2(0, -px.y));
  const float lS = LumaAt(uv + float2(0, px.y));
  const float lW = LumaAt(uv + float2(-px.x, 0));
  const float lE = LumaAt(uv + float2(px.x, 0));

  const float maxL = max(lM, max(max(lN, lS), max(lW, lE)));
  const float minL = min(lM, min(min(lN, lS), min(lW, lE)));
  const float range = maxL - minL;
  if (range < max(g_thresholds.y, maxL * g_thresholds.x)) return center;

  const float lNW = LumaAt(uv + float2(-px.x, -px.y));
  const float lNE = LumaAt(uv + float2(px.x, -px.y));
  const float lSW = LumaAt(uv + float2(-px.x, px.y));
  const float lSE = LumaAt(uv + float2(px.x, px.y));

  // Sub-pixel aliasing: how far the centre stands out from its 3x3 average.
  const float avg = (2 * (lN + lS + lW + lE) + (lNW + lNE + lSW + lSE)) / 12;
  const float subA = saturate(abs(avg - lM) / range);
  const float subB = (-2 * subA + 3) * subA * subA;
  const float subpix = subB * subB * g_params.w;

  // Edge orientation.
  const float edgeH = abs(lNW + lSW - 2 * lW) + 2 * abs(lN + lS - 2 * lM) + abs(lNE + lSE - 2 * lE);
  const float edgeV = abs(lNW + lNE - 2 * lN) + 2 * abs(lW + lE - 2 * lM) + abs(lSW + lSE - 2 * lS);
  const bool horz = edgeH >= edgeV;

  // Which side of the centre the edge lies on.
  const float l1 = horz ? lN : lW;
  const float l2 = horz ? lS : lE;
  const float g1 = abs(l1 - lM);
  const float g2 = abs(l2 - lM);
  const bool side1 = g1 >= g2;
  const float gradScaled = 0.25 * max(g1, g2);
  float stepLen = horz ? px.y : px.x;
  if (side1) stepLen = -stepLen;
  const float lLocal = 0.5 * ((side1 ? l1 : l2) + lM);

  // Walk along the edge, half a pixel towards the edge side.
  float2 posB = uv;
  if (horz) posB.y += 0.5 * stepLen; else posB.x += 0.5 * stepLen;
  const float2 dir = horz ? float2(px.x, 0) : float2(0, px.y);
  float2 posN = posB - dir;
  float2 posP = posB + dir;
  float endN = LumaAt(posN) - lLocal;
  float endP = LumaAt(posP) - lLocal;
  bool doneN = abs(endN) >= gradScaled;
  bool doneP = abs(endP) >= gradScaled;
  [unroll] for (int i = 0; i < kSteps; ++i) {
    if (doneN && doneP) break;
    if (!doneN) {
      posN -= dir * kStepSize[i];
      endN = LumaAt(posN) - lLocal;
      doneN = abs(endN) >= gradScaled;
    }
    if (!doneP) {
      posP += dir * kStepSize[i];
      endP = LumaAt(posP) - lLocal;
      doneP = abs(endP) >= gradScaled;
    }
  }

  const float dstN = horz ? uv.x - posN.x : uv.y - posN.y;
  const float dstP = horz ? posP.x - uv.x : posP.y - uv.y;
  const bool nearN = dstN < dstP;
  const float dst = min(dstN, dstP);
  const bool centreBelow = (lM - lLocal) < 0;
  const bool goodSpan = ((nearN ? endN : endP) < 0) != centreBelow;
  const float edgeOffset = goodSpan ? 0.5 - dst / (dstN + dstP) : 0;
  const float offset = max(edgeOffset, subpix);

  float2 uvOut = uv;
  if (horz) uvOut.y += offset * stepLen; else uvOut.x += offset * stepLen;
  return float4(Fetch(uvOut), center.a);
}
