// Tonemap + blue shift + output gamma (g_BlueShiftParam.w). See dw6_tonemap.hlsli.
#include "./dw6_tonemap.hlsli"

float4 g_BlueShiftParam : register(c0);
sampler2D s0 : register(s0);
sampler2D s1 : register(s1);
sampler2D s3 : register(s3);

float4 main(float2 uv : TEXCOORD0) : COLOR {
  DW6Scene s = DW6SampleScene(s0, s1, s3, uv);
  float lum = dot(s.color.rgb, DW6_LUMA);
  s.color.rgb = s.color.rgb * DW6ToneScale(lum, s.adapt) + DW6BlueShift(s.glow, s.adapt.y, g_BlueShiftParam);
  s.color.rgb = pow(s.color.rgb, g_BlueShiftParam.w);
  return s.color;
}
