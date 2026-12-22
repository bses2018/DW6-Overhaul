// Final composite: scene only. Vanilla clips at 1.0.
// HDR only (addon.cpp gates it). With no bloom or star the result is the
// scene itself, so its overrange is carried above 1.0. The swap-chain shader
// adds that in linear light, scaled by the highlight strength
// (docs/re/lighting.md section 7, fix 3).
float g_fSceneScale : register(c16);
sampler2D s0 : register(s0);  // scene

float4 main(float2 uv : TEXCOORD0) : COLOR {
  float4 color = tex2D(s0, uv);
  color.rgb *= g_fSceneScale;
  color.a = min(color.a, 1);  // rgb: min(x, 1) + max(x - 1, 0) is x
  return color;
}
