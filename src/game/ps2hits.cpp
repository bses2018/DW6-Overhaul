// PS2 weapon hit chain for Ling Tong's three-section staff (weapon family 27,
// WeaponData rows 81-83, weapon model ids 0x54-0x56).
//
// The PS2 ELF hit-tests family 27 as a chain of three boxes, one on each staff
// section (weapon joints 1, 2, 3); the PC exe has no family-27 case, so it tests
// one rigid box on the hand bone and halves it for hit types 2/3. This module
// adds the PS2 case the way the PC implements its own chain families
// (1, 2, 13, 15/38, 39). Analysis and measurements:
// docs/re/weapons_hits_effects.md section 9; patch table: docs/re/engine_extension.md.
//
// PS2 (SLUS_217.74, file offset = VA - 0x100000 + 0x800):
//   0x1E80E8-0x1E8114  family switch (PC FUN_00520120), case 27: count 3,
//                      joints 1, 2, 3, shape 1 each, node 0, return 1.
//   0x1E7D70-0x1E7DC4  hit types 2/3 of family 27 call the switch (param 0) at
//                      full length; every other family halves sx.
//   0x1EA668/0x1EB628  hit loops (PC FUN_0051c4e0/FUN_0051d2e0), reach term of
//                      FUN_004e42d0 (sx' = (sx + extra) * scale): family 27
//                      grows type 1 backwards (far end fixed) and every other
//                      type forwards. PC (no family 27): types 2/3 backwards,
//                      the rest forwards. Same result when extra is 0.
//
// What it patches (every byte string read from DW6_WIN.exe; all of them are
// checked before anything is written):
//   C-HITFAM27   FUN_00520120 0x5202D5 `cmp esi,0x27; mov [edi],edx` (family
//                39 test, param 0 path). Family 27 gets the PS2 case; all other
//                families replay the two instructions and the stock jne.
//   C-HITHALF    FUN_00520370 0x520458 `movss xmm0,[ecx+0x54]`, the start of
//                the types 2/3 `sx *= 0.5`. Rows 81-83 call the switch with
//                param 0 instead and, on success, take the stock tail 0x520497
//                (+0x9C = weapon instance); other rows replay the movss.
//   C-HITCACHE   FUN_00502110 0x5026A9 `cmp al,0x78; jb; cmp al,0x7A; ja`, the
//                last model-id range of the weapon branch (+0x56C == 3). Model
//                ids 0x54-0x56 cache the previous-frame matrices of joints 1, 2,
//                3 to +0xC0/+0x100/+0x140 (slot node + i, read by the hit loops
//                at 0x51C676/0x51D42B); 0x78-0x7A and the rest are unchanged.
//   C-HITEXT1    FUN_0051c4e0 0x51C925 `mov eax,[ebx+0x98]` and its twin
//   C-HITEXT2    FUN_0051d2e0 0x51D6B8 `mov ebx,[ebx+0x98]`: the types 2/3 test
//                of the reach term, after the family 1/16/5 cases. Rows 81-83
//                take the PS2 family-27 case instead (type 1 -> the stock
//                backward path, other types -> the stock forward path).
//
// Gate: [Content] ps2_content (0 off, 1-2 verify only, 3 patch) and the loose
// PS2 weapon model mods\action\weapon\model\W084_Ryoutou0.g1m with joint ids
// 1-3 present. The stock PC W084 has one joint: with it, ids 1-3 would resolve
// to joint index -1 (garbage matrices), so without the converted model nothing
// is patched and every character, stock Ling Tong included, is unchanged.
// At run time C-HITFAM27 and C-HITCACHE also check the loaded weapon model
// (index-map count >= 4), so a loose W084 that failed to load falls back to the
// stock rigid box (C-HITHALF then halves, C-HITEXT1/2 see count 1).
//
// The caves are pure asm (no C calls, no SSE besides the replayed movss). Not
// ported (visual only, docs/re/weapons_hits_effects.md 9.6): the PS2's family-27
// trail builder (0x275C48 -> 0x275400) and the 0x1A2468 joint pick.
#include <windows.h>

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uint32_t kStagePatch = 3;
constexpr const wchar_t* kStaffModel = L"mods\\action\\weapon\\model\\W084_Ryoutou0.g1m";

// ---------------------------------------------------------------------------
// Code sites
// ---------------------------------------------------------------------------
struct Site {
  const char* name;
  uintptr_t va;
  uint8_t len;
  const char* orig;
};
// Instruction boundaries checked on the objdump. No branch lands inside a site
// (0x520261 -> 0x5202D5 and 0x52044D -> 0x520458 land on the first
// byte; 0x5025C7/0x5025CF -> 0x5026A9, 0x51C8C1/0x51C8D0 -> 0x51C925 and
// 0x51D658/0x51D667 -> 0x51D6B8 likewise).
const Site kSites[] = {
    {"C-HITFAM27", 0x5202D5, 5, "\x83\xFE\x27\x89\x17"},              // cmp esi,0x27; mov [edi],edx (jne 0x520166 follows)
    {"C-HITHALF", 0x520458, 5, "\xF3\x0F\x10\x41\x54"},               // movss xmm0,[ecx+0x54]
    {"C-HITCACHE", 0x5026A9, 8, "\x3C\x78\x72\x19\x3C\x7A\x77\x15"},  // cmp al,0x78; jb 0x5026C6; cmp al,0x7A; ja 0x5026C6
    {"C-HITEXT1", 0x51C925, 6, "\x8B\x83\x98\x00\x00\x00"},          // mov eax,[ebx+0x98] (cmp eax,2 follows)
    {"C-HITEXT2", 0x51D6B8, 6, "\x8B\x9B\x98\x00\x00\x00"},          // mov ebx,[ebx+0x98] (cmp ebx,2 follows)
};

uintptr_t g_back_fam = 0x5202DA;    // jne 0x520166 (flags from cmp esi,0x27)
uintptr_t g_back_half = 0x52045D;   // cvtps2pd xmm0,xmm0 (sx *= 0.5 continues)
uintptr_t g_fam_switch = 0x520120;  // FUN_00520120: EAX = actor, ECX = hit object, EDI = &count, [esp+4] = param, ret 4
uintptr_t g_chain_ok = 0x520497;    // stock success tail: +0x9C = weapon instance, return 1 (pops EDI/EBX, ret 8)
uintptr_t g_back_xq = 0x5026B1;     // model ids 0x78-0x7A: cache joint 2
uintptr_t g_cache_done = 0x5026C6;  // pop edi; pop esi; pop ebx; pop ebp; ret 4
uintptr_t g_joint_mtx = 0x501020;   // FUN_00501020: ECX = instance + 0x34, [esp+4] = joint id, ret 4
uintptr_t g_back_ext1 = 0x51C92B;   // cmp eax,2; je 0x51C959; cmp eax,3; je 0x51C959
uintptr_t g_fwd_ext1 = 0x51C935;    // sx' = (sx + extra) * scale
uintptr_t g_bwd_ext1 = 0x51C959;    // sx' as above, x0' = x0 - (sx' - sx)
uintptr_t g_back_ext2 = 0x51D6BE;   // cmp ebx,2; je 0x51D6D3; cmp ebx,3; je 0x51D6D3
uintptr_t g_fwd_ext2 = 0x51D6C8;
uintptr_t g_bwd_ext2 = 0x51D6D3;

// Runtime guard, on top of the install-time file check: the weapon model the
// game actually loaded must have G1A ids 1-3 (index-map count >= 4). The count
// is read the way the hit loop does before every chain joint (0x51C6AC..0x51C6C1)
// and FUN_00501020 does: instance -> [+0x3C] -> [+0x30] -> [+0x0C] -> [4 * [+0x34]]
// -> [0] -> i16 [+6]. The stock W084 has 1. So if the loose W084 did not load
// (e.g. no address space left for it), Ling Tong keeps the stock rigid box.

// C-HITFAM27 0x5202D5. FUN_00520120, param 0 path, after families 2, 13,
// 15/38 and 1: ESI = family (row / 3), EDX = 1, EBX = 0, ECX = hit object,
// EDI = &count (+0x44); [esp] = saved ESI (the caller's actor), [esp+4] = saved
// EBX (the caller's weapon object slot, FUN_00520370 0x5203CB), then the return
// address and the one stack argument (ret 4). EAX is dead (the return value).
// Family 27 (PS2 0x1E80E8): count 3, joints 1/2/3 at +0x68/+0x6C/+0x70, shape 1
// at +0x18/+0x1C/+0x20, node +0x94 = 0, return 1, as family 13's epilogue.
// Guard failed: `cmp esi,0x27` (not equal) -> the stock no-chain exit 0x520166.
__declspec(naked) void Cave_HitFam27() {
  __asm {
    mov dword ptr [edi], edx
    cmp esi, 27
    je fam27
  stock:
    cmp esi, 0x27
    jmp dword ptr [g_back_fam]
  fam27:
    mov eax, dword ptr [esp]
    mov edx, dword ptr [esp + 4]
    mov eax, dword ptr [eax + edx * 4 + 0x264]  // weapon object (non-null: 0x5203D5)
    test eax, eax
    jz stock
    mov eax, dword ptr [eax + 0x34]  // weapon model instance
    test eax, eax
    jz stock
    mov edx, dword ptr [eax + 0x3C]
    mov edx, dword ptr [edx + 0x30]
    mov edx, dword ptr [edx + 0x0C]
    mov eax, dword ptr [eax + 0x34]
    mov edx, dword ptr [edx + eax * 4]
    mov edx, dword ptr [edx]
    movsx edx, word ptr [edx + 6]
    cmp edx, 4
    jl stock
    mov dword ptr [edi], 3
    mov dword ptr [ecx + 0x68], 1
    mov dword ptr [ecx + 0x6C], 2
    mov dword ptr [ecx + 0x70], 3
    mov dword ptr [ecx + 0x18], 1
    mov dword ptr [ecx + 0x1C], 1
    mov dword ptr [ecx + 0x20], 1
    mov dword ptr [ecx + 0x94], 0
    mov eax, 1
    pop esi
    pop ebx
    ret 4
  }
}

// C-HITHALF 0x520458. FUN_00520370, hit types 2/3 only (EAX = type): ESI = actor,
// ECX = hit object, EBX = weapon object slot, EDI = &count; EDX is dead here.
// Rows 81-83 (family 27) call FUN_00520120 with param 0 as types 0/1 do
// (0x52048B); on success the stock tail 0x520497 points +0x9C at the weapon
// instance and returns 1, so the box keeps its full length, as on the PS2.
// FUN_00520120 keeps ECX/EBX/ESI/EDI. If it returns 0 (C-HITFAM27's guard
// failed) the stock halving runs.
__declspec(naked) void Cave_HitHalf() {
  __asm {
    movzx edx, byte ptr [esi + 0x1EA]
    cmp edx, 81
    jb half
    cmp edx, 83
    ja half
    push 0
    mov eax, esi
    call dword ptr [g_fam_switch]
    test eax, eax
    jz half
    jmp dword ptr [g_chain_ok]
  half:
    movss xmm0, dword ptr [ecx + 0x54]
    jmp dword ptr [g_back_half]
  }
}

// C-HITCACHE 0x5026A9. FUN_00502110, weapon branch: AL = model id (+0x566),
// EBP = weapon instance, EBX = instance + 0xC0 (cache slot 0). ESI/EDI were
// saved by the prologue and are restored at 0x5026C6; ECX/EDX are free. Same
// copy as the stock chain families: FUN_00501020(joint) -> 16 dwords per slot.
__declspec(naked) void Cave_HitCache() {
  __asm {
    cmp al, 0x78
    jb not_xq
    cmp al, 0x7A
    ja not_xq
    jmp dword ptr [g_back_xq]
  not_xq:
    cmp al, 0x54
    jb done
    cmp al, 0x56
    ja done
    mov edx, dword ptr [ebp + 0x3C]  // runtime guard (see above)
    mov edx, dword ptr [edx + 0x30]
    mov edx, dword ptr [edx + 0x0C]
    mov ecx, dword ptr [ebp + 0x34]
    mov edx, dword ptr [edx + ecx * 4]
    mov edx, dword ptr [edx]
    movsx edx, word ptr [edx + 6]
    cmp edx, 4
    jl done
    push 1
    lea ecx, [ebp + 0x34]
    call dword ptr [g_joint_mtx]
    mov esi, eax
    mov edi, ebx
    mov ecx, 0x10
    rep movsd
    push 2
    lea ecx, [ebp + 0x34]
    call dword ptr [g_joint_mtx]
    mov esi, eax
    lea edi, [ebx + 0x40]
    mov ecx, 0x10
    rep movsd
    push 3
    lea ecx, [ebp + 0x34]
    call dword ptr [g_joint_mtx]
    mov esi, eax
    lea edi, [ebx + 0x80]
    mov ecx, 0x10
    rep movsd
  done:
    jmp dword ptr [g_cache_done]
  }
}

// C-HITEXT1 0x51C925 (FUN_0051c4e0, box path for shapes 0/1): [ebp+0xC] = actor
// (as read at 0x51C700), EBX = hit object, EAX free (the stock instruction
// overwrites it). XMM3/XMM4 (scale/extra, loaded at 0x51C64D/0x51C647) are left
// untouched for the stock paths. PS2 0x1EA668: type 1 -> backward, else forward.
// Only while the chain is active (count +0x44 == 3; the rigid box has 1): the
// PS2 case differs from the PC only for types 1/2/3, which are chain hits then.
__declspec(naked) void Cave_HitExt1() {
  __asm {
    mov eax, dword ptr [ebp + 0x0C]
    movzx eax, byte ptr [eax + 0x1EA]
    cmp eax, 81
    jb stock
    cmp eax, 83
    ja stock
    cmp dword ptr [ebx + 0x44], 3
    jne stock
    mov eax, dword ptr [ebx + 0x98]
    cmp eax, 1
    jne fwd
    jmp dword ptr [g_bwd_ext1]
  fwd:
    jmp dword ptr [g_fwd_ext1]
  stock:
    mov eax, dword ptr [ebx + 0x98]
    jmp dword ptr [g_back_ext1]
  }
}

// C-HITEXT2 0x51D6B8 (FUN_0051d2e0): the same test, compiled with EBX = hit
// object becoming the type; [ebp+0xC] = actor (0x51D4B8). EAX holds the family
// or the type here and is kept. XMM0/XMM2 (scale/extra) untouched.
// PS2 0x1EB628: type 1 -> backward, else forward.
__declspec(naked) void Cave_HitExt2() {
  __asm {
    push eax
    mov eax, dword ptr [ebp + 0x0C]
    movzx eax, byte ptr [eax + 0x1EA]
    cmp eax, 81
    jb stock
    cmp eax, 83
    ja stock
    cmp dword ptr [ebx + 0x44], 3
    jne stock
    pop eax
    mov ebx, dword ptr [ebx + 0x98]
    cmp ebx, 1
    jne fwd
    jmp dword ptr [g_bwd_ext2]
  fwd:
    jmp dword ptr [g_fwd_ext2]
  stock:
    pop eax
    mov ebx, dword ptr [ebx + 0x98]
    jmp dword ptr [g_back_ext2]
  }
}

// ---------------------------------------------------------------------------
// Install helpers
// ---------------------------------------------------------------------------
const Site* FindSite(const char* name) {
  for (const Site& s : kSites)
    if (std::strcmp(s.name, name) == 0) return &s;
  return nullptr;
}
bool WriteJmp(const char* name, const void* target) {
  const Site* s = FindSite(name);
  uint8_t buf[16];
  if (!s || s->len < 5 || s->len > sizeof(buf)) return false;
  std::memset(buf, 0x90, s->len);
  buf[0] = 0xE9;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(target) - (s->va + 5));
  std::memcpy(buf + 1, &rel, 4);
  return hooks::WriteMemory(reinterpret_cast<void*>(s->va), buf, s->len);
}

uint16_t U16(const std::vector<uint8_t>& d, size_t p) { return static_cast<uint16_t>(d[p] | (d[p + 1] << 8)); }
uint32_t U32(const std::vector<uint8_t>& d, size_t p) {
  return d[p] | (d[p + 1] << 8) | (d[p + 2] << 16) | (static_cast<uint32_t>(d[p + 3]) << 24);
}

// True when the loose W084 is a G1M whose every skeleton (chunk "SM1G") maps
// G1A ids 1, 2 and 3 to joints (tools/anim/g1m_skel.py has the layout). The
// converted PS2 staff has 4 joints with an identity map; the stock PC W084 has 1.
bool StaffModelHasSections(const std::wstring& path) {
  HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  const DWORD size = GetFileSize(h, nullptr);
  std::vector<uint8_t> d;
  bool ok = size != INVALID_FILE_SIZE && size >= 0x18 && size < (16u << 20);
  if (ok) {
    d.resize(size);
    DWORD got = 0;
    ok = ReadFile(h, d.data(), size, &got, nullptr) && got == size;
  }
  CloseHandle(h);
  if (!ok || std::memcmp(d.data(), "_M1G", 4) != 0) return false;
  size_t p = U32(d, 0x0C);
  const uint32_t chunks = U32(d, 0x14);
  int skeletons = 0;
  for (uint32_t i = 0; i < chunks; ++i) {
    if (p + 12 > d.size()) return false;
    const uint32_t len = U32(d, p + 8);
    if (len < 12 || len > d.size() - p) return false;
    if (std::memcmp(d.data() + p, "SM1G", 4) == 0) {
      if (len < 0x1C) return false;
      const uint16_t joints = U16(d, p + 0x14), index_count = U16(d, p + 0x16);
      if (index_count < 4 || 0x1C + 2u * index_count > len) return false;
      for (int id = 1; id <= 3; ++id) {
        const uint16_t j = U16(d, p + 0x1C + 2 * id);
        if (j == 0xFFFF || j >= joints) return false;
      }
      ++skeletons;
    }
    p += len;
  }
  return skeletons > 0;
}

}  // namespace

void InstallPs2Hits(uint32_t stage) {
  if (stage == 0) return;

  // 1. Verify every site before touching anything.
  bool ok = true;
  for (const Site& s : kSites) {
    if (!hooks::Matches(s.va, reinterpret_cast<const uint8_t*>(s.orig), s.len)) {
      LOG("ps2hits: %s at 0x%08X does not match", s.name, static_cast<unsigned>(s.va));
      ok = false;
    }
  }
  if (!ok) {
    LOG("ps2hits: exe mismatch - nothing patched");
    return;
  }
  if (stage < kStagePatch) {
    LOG("ps2hits: all %zu code sites match; stage %u - nothing patched", sizeof(kSites) / sizeof(kSites[0]),
        static_cast<unsigned>(stage));
    return;
  }

  // 2. Only with the converted PS2 staff (joints 1-3 = the three sections).
  if (!StaffModelHasSections(config::GameDir() + kStaffModel)) {
    LOG("ps2hits: no PS2 W084_Ryoutou0.g1m with joints 1-3 - Ling Tong keeps the PC hand box");
    return;
  }

  // 3. Cache first: harmless on its own (fills slots nothing reads for 0x54-0x56).
  ok &= WriteJmp("C-HITCACHE", &Cave_HitCache);
  ok &= WriteJmp("C-HITFAM27", &Cave_HitFam27);
  ok &= WriteJmp("C-HITHALF", &Cave_HitHalf);
  ok &= WriteJmp("C-HITEXT1", &Cave_HitExt1);
  ok &= WriteJmp("C-HITEXT2", &Cave_HitExt2);
  LOG("ps2hits: Ling Tong (family 27) hit-tests the three staff sections, as on the PS2%s",
      ok ? "" : " - a write FAILED, restart without ps2_content");
}

}  // namespace dw6::game
