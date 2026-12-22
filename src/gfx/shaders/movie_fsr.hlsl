// Live FMV upscaling (movie_filter.cpp): AMD FidelityFX Super Resolution 1.
//
// PSEasu: EASU (Edge Adaptive Spatial Upsampling) from the decoded movie frame.
// PSRcas: RCAS (Robust Contrast Adaptive Sharpening) of the EASU output.
// Both follow the FP32 paths of AMD's ffx_fsr1.h, with its approximate
// reciprocals replaced by guarded exact ones; EASU takes its 12 taps with
// point fetches instead of Gather4, which D3D9 does not have.
//
// The movie texels are 8-bit, gamma-encoded SDR (1.0 = SDR white), the space
// FSR 1 expects. Outputs are saturated, so a floating-point render target
// (the HDR add-on's upgrade) gets the same values as the stock draw.
//
// Compiled at build time with fxc: vs_3_0 VSMain, ps_3_0 PSEasu / PSRcas.
//
// -----------------------------------------------------------------------------
// Copyright (c) 2021 Advanced Micro Devices, Inc. All rights reserved.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in
// all copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
// THE SOFTWARE.
// -----------------------------------------------------------------------------

struct VSOut {
  float4 pos : POSITION;
  float4 tc : TEXCOORD0;  // xy: position in the movie frame (texels, top-down); zw: render-target pixel
};

// Positions arrive in clip space; movie_filter.cpp maps the quad itself.
VSOut VSMain(float4 pos : POSITION, float4 tc : TEXCOORD0) {
  VSOut o;
  o.pos = pos;
  o.tc = tc;
  return o;
}

float Rcp(float x) { return 1.0 / max(x, 1.0 / 65536.0); }

// Luma times 2, as in FSR 1.
float Luma2(float3 c) { return c.b * 0.5 + (c.r * 0.5 + c.g); }

// ---- EASU -------------------------------------------------------------------

sampler2D g_frame : register(s0);  // movie frame, point filtering, clamp
float4 g_frame_size : register(c0);  // xy: video size in texels; zw: size - 1
float4 g_frame_map : register(c1);   // xy: uv of the frame's top-left corner; zw: uv per texel (signed: the
                                     // decoder's frame is stored bottom-up)

// Texel `p` (integer, top-down) of the video area, clamped so the taps never
// read the unused part of a power-of-two texture.
float3 Frame(float2 p) {
  p = clamp(p, 0, g_frame_size.zw);
  return tex2Dlod(g_frame, float4(g_frame_map.xy + (p + 0.5) * g_frame_map.zw, 0, 0)).rgb;
}

void EasuTap(inout float3 aC, inout float aW, float2 off, float2 dir, float2 len, float lob, float clp, float3 c) {
  float2 v;
  v.x = (off.x * (dir.x)) + (off.y * dir.y);
  v.y = (off.x * (-dir.y)) + (off.y * dir.x);
  v *= len;
  float d2 = v.x * v.x + v.y * v.y;
  d2 = min(d2, clp);
  float wB = (2.0 / 5.0) * d2 + (-1.0);
  float wA = lob * d2 + (-1.0);
  wB *= wB;
  wA *= wA;
  wB = (25.0 / 16.0) * wB + (-(25.0 / 16.0 - 1.0));
  float w = wB * wA;
  aC += c * w;
  aW += w;
}

void EasuSet(inout float2 dir, inout float len, float w, float lA, float lB, float lC, float lD, float lE) {
  float dc = lD - lC;
  float cb = lC - lB;
  float lenX = max(abs(dc), abs(cb));
  lenX = Rcp(lenX);
  float dirX = lD - lB;
  dir.x += dirX * w;
  lenX = saturate(abs(dirX) * lenX);
  lenX *= lenX;
  len += lenX * w;
  float ec = lE - lC;
  float ca = lC - lA;
  float lenY = max(abs(ec), abs(ca));
  lenY = Rcp(lenY);
  float dirY = lE - lA;
  dir.y += dirY * w;
  lenY = saturate(abs(dirY) * lenY);
  lenY *= lenY;
  len += lenY * w;
}

float4 PSEasu(float4 tc : TEXCOORD0) : COLOR {
  float2 pp = tc.xy - 0.5;
  float2 fp = floor(pp);
  pp -= fp;
  // 12-tap kernel.
  //    b c
  //  e f g h
  //  i j k l
  //    n o
  float3 b = Frame(fp + float2(0, -1));
  float3 c = Frame(fp + float2(1, -1));
  float3 e = Frame(fp + float2(-1, 0));
  float3 f = Frame(fp + float2(0, 0));
  float3 g = Frame(fp + float2(1, 0));
  float3 h = Frame(fp + float2(2, 0));
  float3 i = Frame(fp + float2(-1, 1));
  float3 j = Frame(fp + float2(0, 1));
  float3 k = Frame(fp + float2(1, 1));
  float3 l = Frame(fp + float2(2, 1));
  float3 n = Frame(fp + float2(0, 2));
  float3 o = Frame(fp + float2(1, 2));
  float bL = Luma2(b), cL = Luma2(c), eL = Luma2(e), fL = Luma2(f), gL = Luma2(g), hL = Luma2(h);
  float iL = Luma2(i), jL = Luma2(j), kL = Luma2(k), lL = Luma2(l), nL = Luma2(n), oL = Luma2(o);
  // Direction and length, bilinearly weighted over the 4 nearest texels.
  float2 dir = 0;
  float len = 0;
  EasuSet(dir, len, (1.0 - pp.x) * (1.0 - pp.y), bL, eL, fL, gL, jL);
  EasuSet(dir, len, pp.x * (1.0 - pp.y), cL, fL, gL, hL, kL);
  EasuSet(dir, len, (1.0 - pp.x) * pp.y, fL, iL, jL, kL, nL);
  EasuSet(dir, len, pp.x * pp.y, gL, jL, kL, lL, oL);
  // Normalize, and clean up close to zero.
  float2 dir2 = dir * dir;
  float dirR = dir2.x + dir2.y;
  bool zro = dirR < (1.0 / 32768.0);
  dirR = rsqrt(max(dirR, 1.0 / 32768.0));
  dirR = zro ? 1.0 : dirR;
  dir.x = zro ? 1.0 : dir.x;
  dir *= dirR;
  // Transform from {0 to 2} to {0 to 1} range, and shape with square.
  len = len * 0.5;
  len *= len;
  // Stretch kernel {1.0 vert|horz, to sqrt(2.0) on diagonal}.
  float stretch = (dir.x * dir.x + dir.y * dir.y) * Rcp(max(abs(dir.x), abs(dir.y)));
  // Anisotropic length after rotation: x 1.0 lerp to 'stretch' on edges, y 1.0 lerp to 2x on edges.
  float2 len2 = float2(1.0 + (stretch - 1.0) * len, 1.0 + (-0.5) * len);
  // The window shifts from +/-{sqrt(2.0) to slightly beyond 2.0} with the amount of edge.
  float lob = 0.5 + ((1.0 / 4.0 - 0.04) - 0.5) * len;
  // Distance^2 clipping point at the end of the adjustable window.
  float clp = Rcp(lob);
  // Dering limits: min/max of the 4 nearest.
  float3 min4 = min(min(f, g), min(j, k));
  float3 max4 = max(max(f, g), max(j, k));
  float3 aC = 0;
  float aW = 0;
  EasuTap(aC, aW, float2(0.0, -1.0) - pp, dir, len2, lob, clp, b);
  EasuTap(aC, aW, float2(1.0, -1.0) - pp, dir, len2, lob, clp, c);
  EasuTap(aC, aW, float2(-1.0, 1.0) - pp, dir, len2, lob, clp, i);
  EasuTap(aC, aW, float2(0.0, 1.0) - pp, dir, len2, lob, clp, j);
  EasuTap(aC, aW, float2(0.0, 0.0) - pp, dir, len2, lob, clp, f);
  EasuTap(aC, aW, float2(-1.0, 0.0) - pp, dir, len2, lob, clp, e);
  EasuTap(aC, aW, float2(1.0, 1.0) - pp, dir, len2, lob, clp, k);
  EasuTap(aC, aW, float2(2.0, 1.0) - pp, dir, len2, lob, clp, l);
  EasuTap(aC, aW, float2(2.0, 0.0) - pp, dir, len2, lob, clp, h);
  EasuTap(aC, aW, float2(1.0, 0.0) - pp, dir, len2, lob, clp, g);
  EasuTap(aC, aW, float2(1.0, 2.0) - pp, dir, len2, lob, clp, o);
  EasuTap(aC, aW, float2(0.0, 2.0) - pp, dir, len2, lob, clp, n);
  // Normalize and dering.
  float3 pix = min(max4, max(min4, aC / aW));
  return float4(saturate(pix), 1);
}

// ---- RCAS -------------------------------------------------------------------

sampler2D g_easu : register(s0);   // EASU output, point filtering, clamp
float4 g_rcas_map : register(c0);  // xy: 1 / target size; zw: target origin in render-target pixels
float4 g_rcas : register(c1);      // x: sharpness, 0 = none, 1 = FSR's maximum (sharpness 0 stops)

#define FSR_RCAS_LIMIT (0.25 - (1.0 / 16.0))

float3 Easu(float2 ip) { return tex2Dlod(g_easu, float4((ip + 0.5) * g_rcas_map.xy, 0, 0)).rgb; }

float4 PSRcas(float4 tc : TEXCOORD0) : COLOR {
  float2 ip = floor(tc.zw + 0.5) - g_rcas_map.zw;
  //    b
  //  d e f
  //    h
  float3 b = Easu(ip + float2(0, -1));
  float3 d = Easu(ip + float2(-1, 0));
  float3 e = Easu(ip);
  float3 f = Easu(ip + float2(1, 0));
  float3 h = Easu(ip + float2(0, 1));
  float bL = Luma2(b), dL = Luma2(d), eL = Luma2(e), fL = Luma2(f), hL = Luma2(h);
  // Noise detection (FSR_RCAS_DENOISE: the movies carry compression noise).
  float nz = 0.25 * bL + 0.25 * dL + 0.25 * fL + 0.25 * hL - eL;
  nz = saturate(abs(nz) * Rcp(max(max(max(bL, dL), max(eL, fL)), hL) - min(min(min(bL, dL), min(eL, fL)), hL)));
  nz = -0.5 * nz + 1.0;
  // Min and max of the ring.
  float3 mn4 = min(min(b, d), min(f, h));
  float3 mx4 = max(max(b, d), max(f, h));
  // Limiters.
  float2 peakC = float2(1.0, -1.0 * 4.0);
  float3 hitMin = min(mn4, e) / max(4.0 * mx4, 1.0 / 65536.0);
  float3 hitMax = (peakC.x - max(mx4, e)) / min(4.0 * mn4 + peakC.y, -1.0 / 65536.0);
  float3 lobeRGB = max(-hitMin, hitMax);
  float lobe = max(-FSR_RCAS_LIMIT, min(max(lobeRGB.r, max(lobeRGB.g, lobeRGB.b)), 0.0)) * g_rcas.x;
  lobe *= nz;
  // Resolve.
  float rcpL = 1.0 / (4.0 * lobe + 1.0);
  float3 pix = (lobe * b + lobe * d + lobe * h + lobe * f + e) * rcpL;
  return float4(saturate(pix), 1);
}
