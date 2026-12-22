// Image-quality patches beyond the game's own HIGH preset.
//
// Shadow map: the battle shadow system (set up in FUN_0040ee60) renders into a
// fixed 1024x1024 A8R8G8B8 target with a 1024x1024 D24S8 depth buffer - for
// the whole visible battlefield, hence the blocky shadow edges at any output
// resolution. The four size immediates are raised to 1024 * shadow_scale:
//   0x40F008 push 0x400 / 0x40F00D push 0x400  -> FUN_006257c0(w, h, ...) colour
//   0x40F039 push 0x400 / 0x40F03E mov edx,0x400 -> FUN_00624e10 depth
// (The 512*height/720 square target from FUN_00561090 is not the shadow map.)
//
// First-run defaults: with no save.dat, FUN_0060d350 picks the graphics
// options from FUN_0060d000's 2008 GPU name list. A modern card is not on it,
// so it gets Quality MEDIUM, dynamic lighting off and resolution index 1.
// Options singleton 0x7B2A88 (FUN_0060e550), as shown in Options > Graphics:
//   +0xD0 resolution index (0 = Native with the overhaul's list)
//   +0xE8 Quality (0 HIGH, 1 MEDIUM, 2 LOW, 3 CUSTOMIZE)
//   +0xEC characters, +0xF0 fog distance, +0xF4 graphic detail,
//   +0xF8 texture quality, +0xFC dynamic shadows, +0x100 dynamic lighting,
//   +0x104 shaders: 0 = the highest choice for each.
//   +0xE4 texture filter (0 HIGH)
// Only the first-run path writes +0xE0 (=1), which tells the two paths apart.
//
// FUN_0060d000 returns 0 for a known high-end card (GeForce 7800-9900),
// 1 for a known mid-range one, and 2 for anything it does not recognise.
// The Options > Graphics DEFAULT handlers (FUN_005c6a20 and others) pick
// Quality HIGH only on 0, so 2 is turned into 0. It takes a flag in EDI,
// so the hook is a register-preserving thunk. FUN_005c5570 also uses it to
// choose the preset tables: for class 2 even "HIGH" meant texture quality
// LOW, shadows and lighting off and shaders LOW; class 0's HIGH is all max.
// The first Graphics page's DEFAULT (FUN_005c5350) sets resolution index 2
// for classes 0/1 (`mov ecx,2` at 0x5C537D / 0x5C546E), which is 900p in the
// overhaul's list; both become 0 (Native). The same handler resets TEXTURE
// FILTER to LOW (`push 2` before FUN_005c5110 at 0x5C554B); it becomes HIGH.
#include <windows.h>

#include <algorithm>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

struct Imm {
  uintptr_t opcode_addr;
  uint8_t opcode;
};
constexpr Imm kShadowSize[] = {
    {0x0040F008, 0x68},  // push 0x400
    {0x0040F00D, 0x68},  // push 0x400
    {0x0040F039, 0x68},  // push 0x400
    {0x0040F03E, 0xBA},  // mov edx, 0x400
};

constexpr uintptr_t kFirstRunDefaults = 0x0060D350;
constexpr uintptr_t kOptions = 0x007B2A88;
constexpr int32_t kSentinel = 0x7D6EC0DE;

using PFN_Void = void(__cdecl*)();
PFN_Void g_orig_first_run = nullptr;

int32_t& Opt(uint32_t off) { return *reinterpret_cast<int32_t*>(kOptions + off); }

void __cdecl Hook_FirstRunDefaults() {
  const int32_t saved_e0 = Opt(0xE0);
  Opt(0xE0) = kSentinel;
  g_orig_first_run();
  if (Opt(0xE0) == kSentinel) {  // save.dat exists: its settings load later
    Opt(0xE0) = saved_e0;
    return;
  }
  LOG("quality: first run, game picked quality=%d lighting=%d shaders=%d res=%d; using HIGH and native",
      Opt(0xE8), Opt(0x100), Opt(0x104), Opt(0xD0));
  Opt(0xD0) = 0;
  Opt(0xE4) = 0;
  Opt(0xE8) = 0;
  for (uint32_t off = 0xEC; off <= 0x104; off += 4) Opt(off) = 0;
}

constexpr uintptr_t kGpuClass = 0x0060D000;
void* g_orig_gpu_class = nullptr;

__declspec(naked) void Hook_GpuClass() {
  __asm {
    call dword ptr [g_orig_gpu_class]
    cmp eax, 2
    jne done
    xor eax, eax
  done:
    ret
  }
}

}  // namespace

void InstallQualityPatches() {
  static const uint8_t sig_filter[] = {0x6A, 0x02, 0x56, 0x89, 0x88, 0x70, 0x2C, 0x00, 0x00};
  if (hooks::Matches(0x005C554B, sig_filter, sizeof(sig_filter))) {
    hooks::WriteValue<uint8_t>(0x005C554C, 0);
  } else {
    LOG("quality: DEFAULT texture filter patch skipped (signature mismatch)");
  }
  for (uintptr_t at : {uintptr_t{0x005C537D}, uintptr_t{0x005C546E}}) {
    static const uint8_t sig_res[] = {0xB9, 0x02, 0x00, 0x00, 0x00, 0x89, 0x88, 0xD0, 0x00, 0x00, 0x00};
    if (hooks::Matches(at, sig_res, sizeof(sig_res))) {
      hooks::WriteValue<uint32_t>(at + 1, 0);
    } else {
      LOG("quality: DEFAULT resolution patch skipped at %06zX (signature mismatch)", at);
    }
  }
  static const uint8_t sig_gpu[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x81, 0xEC, 0x8C, 0x05, 0x00, 0x00};
  if (hooks::Matches(kGpuClass, sig_gpu, sizeof(sig_gpu))) {
    hooks::Detour(reinterpret_cast<void*>(kGpuClass), reinterpret_cast<void*>(&Hook_GpuClass), &g_orig_gpu_class,
                  "GpuClass");
  } else {
    LOG("quality: GPU class hook skipped (signature mismatch)");
  }
  static const uint8_t sig_first_run[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x81, 0xEC, 0x38, 0x01, 0x00, 0x00};
  if (hooks::Matches(kFirstRunDefaults, sig_first_run, sizeof(sig_first_run))) {
    hooks::Detour(reinterpret_cast<void*>(kFirstRunDefaults), reinterpret_cast<void*>(&Hook_FirstRunDefaults),
                  reinterpret_cast<void**>(&g_orig_first_run), "FirstRunDefaults");
  } else {
    LOG("quality: first-run defaults hook skipped (signature mismatch)");
  }

  InstallShadowStabiliser();

  for (const Imm& i : kShadowSize) {
    const uint8_t sig[] = {i.opcode, 0x00, 0x04, 0x00, 0x00};
    if (!hooks::Matches(i.opcode_addr, sig, sizeof(sig))) {
      LOG("quality: shadow map patch skipped (signature mismatch at %06zX)", i.opcode_addr);
      return;
    }
  }
  const float scale = std::clamp(config::Get().shadow_scale, 1.0f, 8.0f);
  const uint32_t size = std::clamp<uint32_t>(static_cast<uint32_t>(1024 * scale) & ~255u, 1024, 8192);
  for (const Imm& i : kShadowSize) hooks::WriteValue(i.opcode_addr + 1, size);
  LOG("quality: shadow map %ux%u (stock 1024)", size, size);
}

}  // namespace dw6::game
