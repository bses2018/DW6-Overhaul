#include "./shared.h"

// Final encode for the D3D11 FLIP swap chain RenoDX proxies the game's D3D9
// device onto (R16G16B16A16_FLOAT, scRGB: 1.0 = 80 nits, linear BT.709).
//
// Input is the game's upgraded backbuffer: gamma-encoded SDR where 1.0 is SDR
// white. With HDR on, the replaced composites keep vanilla's clip for
// scene + bloom + star and carry only the scene's own overrange above 1.0.

Texture2D t0 : register(t0);
SamplerState s0 : register(s0);

float4 main(float4 vpos : SV_POSITION, float2 uv : TEXCOORD0) : SV_TARGET {
  float3 color = t0.Sample(s0, uv).rgb;

  if (shader_injection.hdr_enabled == 0.f) {
    // Vanilla look: clip like the stock composite and present at the
    // desktop's SDR brightness, decoding the way Windows composes SDR apps.
    color = renodx::color::srgb::Decode(saturate(color));
    return float4(color * (shader_injection.sdr_white_nits / 80.f), 1.f);
  }

  // 2.2 matches how the game was mastered on SDR displays, so the SDR part is
  // decoded with it. The overrange above 1.0 is added in linear light, scaled
  // by the highlight strength: pow(x, 2.2) on it turned a 1.5 into 2.4x and a
  // 2.0 into 4.6x paper white. Strength 0 gives exactly the SDR clip.
  color = renodx::color::gamma::Decode(saturate(color), 2.2f)
          + shader_injection.hdr_highlight_strength * max(color - 1.f, 0.f);

  // 1.0 = paper white. Compress only above it, by luminance to keep hue, so
  // the HUD and everything up to SDR white stays exactly at paper white.
  const float peak = max(shader_injection.peak_white_nits / shader_injection.paper_white_nits, 1.001f);
  const float rolloff_start = min(1.f, peak * 0.5f);
  const float y = renodx::color::y::from::BT709(color);
  if (y > rolloff_start) {
    color *= renodx::tonemap::ExponentialRollOff(y, rolloff_start, peak) / y;
  }
  color = min(color, peak);

  return float4(color * (shader_injection.paper_white_nits / 80.f), 1.f);
}
