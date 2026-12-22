#ifndef SRC_GAMES_DYNASTYWARRIORS6_SHARED_H_
#define SRC_GAMES_DYNASTYWARRIORS6_SHARED_H_

// Values the addon refreshes every frame from DW6OV_GetSettings (dinput8.dll).
// Only the D3D11 swap-chain proxy shader reads these: the game's own
// post-process shaders are ps_2_0 and cannot address c50+.
struct ShaderInjectData {
  float hdr_enabled;        // user toggle AND Windows HDR active
  float peak_white_nits;
  float paper_white_nits;   // game and UI share the backbuffer in DW6
  float sdr_white_nits;     // Windows SDR content brightness, used when HDR is off
  float hdr_highlight_strength;  // scale on the scene's overrange, added in linear light (0 = SDR clip)
  float padding0;
  float padding1;
  float padding2;
};

#ifndef __cplusplus
cbuffer shader_injection : register(b13) {
  ShaderInjectData shader_injection : packoffset(c0);
}

#include "../../shaders/color.hlsl"
#include "../../shaders/tonemap.hlsl"
#endif

#endif  // SRC_GAMES_DYNASTYWARRIORS6_SHARED_H_
