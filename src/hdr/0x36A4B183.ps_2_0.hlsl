// Tonemap only. See dw6_tonemap.hlsli.
#include "./dw6_tonemap.hlsli"

sampler2D s0 : register(s0);
sampler2D s1 : register(s1);
sampler2D s3 : register(s3);

float4 main(float2 uv : TEXCOORD0) : COLOR {
  DW6Scene s = DW6SampleScene(s0, s1, s3, uv);
  s.color.rgb *= DW6ToneScale(dot(s.color.rgb, DW6_LUMA), s.adapt);
  return s.color;
}
