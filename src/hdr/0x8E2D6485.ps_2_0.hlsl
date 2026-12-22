// Bloom bright pass (ksg2::CDX9PostEffectBloomStar, exe 0x6F08A0, 428 B),
// rebuilt from the shipped ps_2_0 bytecode. Replaced whether HDR is on or off
// (addon.cpp): RenoDX's FP16 upgrade also catches the 1/4 and 1/8 bloom
// targets, which removes the [0,1] clamp vanilla got for free from its
// A8B8G8R8 source and destination, and bloom came out 2-5x hotter.
// Original: out.rgb = c.rgb * max(length(c.rgb) / sqrt(3) - T, 0) * S,
//           out.a = c.a (no saturate anywhere).
// Here the sample and the result are clamped as the 8-bit targets did.
// See docs/re/lighting.md section 3 and 7.
float g_fBrightScale : register(c16);      // S, per map (stg_env.bin 0xE0)
float g_fBrightThreshold : register(c17);  // T, per map (stg_env.bin 0xE4)
// Pushed by the addon before each draw; no game pixel shader uses c31.
// Encoded so that zero (never pushed) is vanilla:
//   x = bloom strength - 1 (scales the clamped result, so bloom and star)
//   y = threshold offset (added to T)
float4 dw6_bloom : register(c31);
sampler2D s0 : register(s0);

float4 main(float2 uv : TEXCOORD0) : COLOR {
  float4 c = saturate(tex2D(s0, uv));
  float weight = max(length(c.rgb) * 0.577350259 - (g_fBrightThreshold + dw6_bloom.y), 0);
  c.rgb = saturate(c.rgb * weight * g_fBrightScale) * (1 + dw6_bloom.x);
  return c;
}
