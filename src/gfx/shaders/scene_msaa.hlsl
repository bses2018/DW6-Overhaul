// Scene MSAA (gfx/scene_msaa_core.h): puts the finished frame back into the multisampled target for
// the overhead icons, which the game depth-tests against the scene after its post effects. Every
// sample of a pixel gets the pixel's value, unclamped (HDR targets hold values above 1.0).
sampler2D s_frame : register(s0);
float4 g_half : register(c0);  // (-1/w, 1/h): D3D9's half-pixel offset

struct VSOut {
  float4 pos : POSITION;
  float2 uv : TEXCOORD0;
};

VSOut VSMain(float4 pos : POSITION, float2 uv : TEXCOORD0) {
  VSOut o;
  o.pos = float4(pos.xy + g_half.xy, pos.zw);
  o.uv = uv;
  return o;
}

float4 PSMain(float2 uv : TEXCOORD0) : COLOR { return tex2D(s_frame, uv); }
