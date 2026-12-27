// The energy aura of the evolved outfit (gfx/aura_glow_core.h; docs/re/evolved_glow.md). Our own shaders and noise.
//
// Everything happens in a square of the world that faces the camera, kSide units wide, with the player's hips a bit
// below its middle: "box" coordinates 0..1, y down. Smoke is kept in box coordinates from frame to frame.
sampler2D s_mask : register(s0);   // on the screen, 0 or 1: r the player's outline, g what is seen of a horse
sampler2D s_blur : register(s1);   // the outline in the box: r narrow blur, g wide blur
sampler2D s_smoke : register(s2);  // the smoke of the last step
sampler2D s_noise : register(s3);  // four different clouds that repeat
sampler2D s_look : register(s4);   // the finished aura in the box

float4 g_half : register(c0);    // -1/w, 1/h of the target

float4 g_step : register(c0);    // BlurPS: step in box units; SmokePS: x seconds, yz way of the smoke (box), w first step
float4 g_time : register(c1);    // x seconds (0..400: every speed of a noise times 400 is a whole number), y strength, z body light, w units per box
float4 g_hot : register(c2);     // at the outline
float4 g_mid : register(c3);
float4 g_deep : register(c4);    // at the ragged end
float4 g_place : register(c5);   // xy: where the noise is, so that it stays with the world for a part (0..20: every scale times
                                 // 20 is a whole number); z 1 / sheets
float4 g_edge : register(c6);    // xy: half the width of the bright edge on the body, in mask coordinates

// The shape of the cloud. In brackets: the values before 2026-12-25, a higher plume over the head and less at the feet.
static const float kRise = 92;       // units per second upwards (130)
static const float kLife = 0.46;     // seconds until a third is left (0.52)
static const float kPush = 380;      // away from the outline (330)
static const float kFeetPush = 260;  // more of that at the feet (0)
static const float kFeetFuel = 0.7;  // more smoke at the feet, as a part (0)
static const float kFeetRise = 0.45; // the part of the rise that is missing at the feet (0)

struct VSOut {
  float4 pos : POSITION;
  float2 box : TEXCOORD0;
  float4 scr : TEXCOORD1;  // clip coordinates of the same place on the screen
};

VSOut VSMain(float4 pos : POSITION, float2 box : TEXCOORD0, float4 scr : TEXCOORD1) {
  VSOut o;
  o.pos = float4(pos.xy + g_half.xy * pos.w, pos.zw);
  o.box = box;
  o.scr = scr;
  return o;
}

float2 ScreenUv(float4 scr) { return scr.xy / scr.w * float2(0.5, -0.5) + 0.5; }

float4 WhitePS() : COLOR { return 1; }

// The outline, from the screen into the box.
float4 SeedPS(float2 box : TEXCOORD0, float4 scr : TEXCOORD1) : COLOR {
  return tex2D(s_mask, ScreenUv(scr)).r;
}

// Two blurs at once, one direction per pass. In: r (first pass: both from r), g.
float4 BlurPS(float2 box : TEXCOORD0) : COLOR {
  float2 sum = 0, weight = 0;
  for (int i = -12; i <= 12; ++i) {
    const float2 w = exp(-float2(i * i, i * i) / float2(2 * 2.2 * 2.2, 2 * 6.5 * 6.5));
    sum += w * tex2D(s_blur, box + g_step.xy * i).rg;
    weight += w;
  }
  return (sum / weight).rgrg;
}

// One step of the smoke: it is carried up and outwards by a turbulent wind, dies away, and the outline feeds it.
float4 SmokePS(float2 box : TEXCOORD0) : COLOR {
  const float unit = 1 / g_time.w, dt = g_step.x, t = g_time.x;
  const float2 p = box * g_time.w / 256 + g_place.xy;
  const float4 big = tex2D(s_noise, p * 0.55 + float2(0.0, t * 0.22)) - 0.5;
  const float4 fine = tex2D(s_noise, p * 1.5 + float2(0.37, t * 0.55)) - 0.5;
  const float e = 5.0 * unit;
  const float2 slope = float2(tex2D(s_blur, box + float2(e, 0)).g - tex2D(s_blur, box - float2(e, 0)).g,
                              tex2D(s_blur, box + float2(0, e)).g - tex2D(s_blur, box - float2(0, e)).g);
  const float feet = smoothstep(0.62, 0.78, box.y);  // the hips are at 0.61, the feet of a standing officer at 0.82
  float2 wind = float2(big.x * 150 + fine.x * 230, -kRise * (1 - kFeetRise * feet) + big.y * 130 + fine.y * 150) -
                slope * (kPush + kFeetPush * feet);
  const float2 from = box - wind * dt * unit + g_step.yz;
  float smoke = g_step.w > 0 ? 0 : tex2D(s_smoke, from).r;
  smoke *= exp(-dt / kLife);
  const float2 near = tex2D(s_blur, box).rg;
  const float flare = saturate(0.55 + 3.2 * (tex2D(s_noise, p * 1.5 + float2(0.6, t * 0.35)).z - 0.42));
  smoke += dt * 4.4 * (1 + kFeetFuel * feet) * flare * smoothstep(0.10, 0.75, near.r);
  // nothing may reach the border of the box
  const float2 b = saturate(min(box, 1 - box) * 9);
  return min(smoke, 1.25) * b.x * b.y;
}

// The aura without the body: premultiplied colour and how much it covers.
float4 LookPS(float2 box : TEXCOORD0) : COLOR {
  const float t = g_time.x, unit = 1 / g_time.w;
  const float2 at = box + g_step.yz;  // the smoke since its last step
  const float2 p = box * g_time.w / 256 + g_place.xy;
  const float2 w1 = tex2D(s_noise, p * 0.75 + float2(0.0, t * 0.40)).xy - 0.5;
  const float2 w2 = tex2D(s_noise, p * 1.7 + w1 * 0.35 + float2(0.5, t * 0.75)).zw - 0.5;
  const float2 warp = w1 * 26 + w2 * 13;
  const float smoke = tex2D(s_smoke, at + warp * unit * 0.7).r;
  const float2 near = tex2D(s_blur, box + warp * unit * 0.55).rg;
  const float still = tex2D(s_blur, box).r;
  // clouds that eat into the falloff: ridges give the curls
  const float n1 = tex2D(s_noise, p * 1.15 + w1 * 0.55 + float2(0.1, t * 0.62)).z;
  const float n2 = tex2D(s_noise, p * 2.6 + w2 * 0.45 + float2(0.7, t * 0.95)).w;
  const float ridge = 1 - abs(2 * n1 - 1);
  const float eat = 0.62 * (1 - n1) + 0.26 * (1 - n2) + 0.22 * (1 - ridge);
  const float fuel = saturate(max(near.g * 1.50, smoke * 0.90) + near.r * 0.30);
  const float body = smoothstep(0.0, 0.92, fuel * 1.60 - eat * 0.70);
  // darker folds between the clouds
  const float n3 = tex2D(s_noise, p * 4.4 + w2 * 0.8 + w1 * 0.6 + float2(0.3, t * 1.20)).x;
  const float fold = smoothstep(0.22, 0.78, n1 * 0.35 + n2 * 0.40 + n3 * 0.35 + ridge * 0.12);
  const float wisp = body * (0.16 + 0.98 * fold);
  const float haze = 0.30 * smoothstep(0.03, 0.55, near.g + smoke * 0.35);
  // from the outline outwards: hot, middle, deep
  const float edge = saturate(still * 1.75);
  const float heat = saturate(edge * edge * (0.35 + 0.65 * body) + 0.30 * wisp * smoothstep(0.55, 1.1, fuel));
  float3 c = g_deep.rgb * (haze + wisp * 0.95);
  c += g_mid.rgb * wisp * smoothstep(0.30, 0.95, fuel) * 0.75;
  c += g_hot.rgb * heat * heat * 0.78;
  const float cover = saturate(max(max(c.r, c.g), c.b)) * 0.55;
  return float4(c, cover) * g_time.y;
}

// Over the scene, behind the body. The same picture in several sheets, one behind the other: where a sheet meets the
// ground or a wall there is a soft step and no line.
float4 ScenePS(float2 box : TEXCOORD0, float4 scr : TEXCOORD1) : COLOR {
  const float2 mask = tex2D(s_mask, ScreenUv(scr)).rg;
  const float outside = saturate(1 - mask.r - mask.g);  // and none on the horse
  const float4 c = saturate(tex2D(s_look, box)) * outside;
  const float top = max(max(c.r, max(c.g, c.b)), 1e-4);
  const float each = 1 - pow(1 - min(top, 0.985), g_place.z);  // so that all sheets together give c
  return c * (each / top);
}

// On the body: a bright edge, and a light wash of the colour.
float4 BodyPS(float2 box : TEXCOORD0, float4 scr : TEXCOORD1) : COLOR {
  const float2 uv = ScreenUv(scr);
  const float in_body = tex2D(s_mask, uv).r;
  float around = 0, wide = 0;
  static const float2 kRing[8] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {0.7, 0.7}, {-0.7, 0.7}, {0.7, -0.7}, {-0.7, -0.7}};
  for (int i = 0; i < 8; ++i) {
    around += dot(tex2D(s_mask, uv + kRing[i] * g_edge.xy).rg, 1);  // no bright edge where the horse begins
    wide += dot(tex2D(s_mask, uv + kRing[i] * g_edge.xy * 2.8).rg, 1);
  }
  const float rim = saturate(1 - around / 8) * 1.5, glow = saturate(1 - wide / 8);
  const float3 c = g_hot.rgb * rim * 0.75 + g_mid.rgb * (glow * 0.40 + 0.10) + g_hot.rgb * 0.05;
  return float4(c, saturate(rim * 0.45 + glow * 0.15 + 0.06)) * in_body * g_time.z;
}
