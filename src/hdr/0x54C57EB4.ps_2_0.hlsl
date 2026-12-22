// Final composite: scene + bloom. Vanilla clips at 1.0.
// HDR only (addon.cpp gates it). Vanilla min(sum, 1) is kept, so bloom and
// star never go past SDR white; only the scene's own overrange is carried
// above 1.0. The swap-chain shader adds it in linear light, scaled by the
// highlight strength (docs/re/lighting.md section 7, fix 3).
float g_fBloomScale : register(c16);
float g_fSceneScale : register(c17);
sampler2D s0 : register(s0);  // scene
sampler2D s2 : register(s2);  // bloom

float4 main(float2 uv : TEXCOORD0) : COLOR {
  float4 scene = tex2D(s0, uv);
  scene.rgb *= g_fSceneScale;
  float4 color = scene + g_fBloomScale * tex2D(s2, uv);
  color = min(color, 1);
  color.rgb += max(scene.rgb - 1, 0);
  return color;
}
