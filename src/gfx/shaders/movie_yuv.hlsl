// MP4 movie frames: NV12 / P010 planes -> R'G'B' (src/video/movie_surface.cpp).
// The target has the size of the frame, so luma is fetched texel for texel. Chroma has half the resolution,
// is filtered bilinearly, and is co-sited with the left luma sample of each pair (MPEG-2 / H.264 default).

struct VSOut {
  float4 pos : POSITION;
  float2 uv : TEXCOORD0;
};

VSOut VSMain(float4 pos : POSITION, float2 uv : TEXCOORD0) {
  VSOut o;
  o.pos = pos;
  o.uv = uv;
  return o;
}

sampler2D g_luma : register(s0);    // L8 / L16, point
sampler2D g_chroma : register(s1);  // A8L8 (Cb in rgb, Cr in a) or G16R16 (Cb in r, Cr in g), bilinear
float4 g_row[3] : register(c0);     // rgb = dot(row, (Y, Cb, Cr, 1))
float4 g_opts : register(c3);       // x: chroma u offset (half a luma texel), y: 1 = Cr is in g

float4 PSMain(float2 uv : TEXCOORD0) : COLOR {
  float4 c = tex2Dlod(g_chroma, float4(uv.x + g_opts.x, uv.y, 0, 0));
  float4 yuv = float4(tex2Dlod(g_luma, float4(uv, 0, 0)).r, c.r, lerp(c.a, c.g, g_opts.y), 1);
  return float4(saturate(float3(dot(g_row[0], yuv), dot(g_row[1], yuv), dot(g_row[2], yuv))), 1);
}
