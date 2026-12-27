// Stock engine bug fixes (docs/re/sm5mod_review.md). The defects and their addresses come from SM5MOD
// (github.com/wxhwz/sm5mod, MIT, THIRD_PARTY_NOTICES.md); each was re-checked on our exe before adoption.
// No settings: each fix only changes what the stock code does on bad data, and every site is byte-checked
// first (a mismatch skips that fix and logs it).
//
// AREA-SEG4   0x429DDD  FUN_00429CF0 copies 20 of the area file's 24 seg4 bytes into the 24-entry array at
//                       StageCtx+0x654D8 (every reader bounds-checks < 24), so entries 20-23 keep stale memory.
//                       Every stock area file has 24 bytes there (20-23 = 0x80, "none") and seg4 ends the file;
//                       our Jie Ting (area28.bin) uses 22. cmp eax,0x14 -> 0x18.
// SHADOW-NULL 0x495C6E  FUN_00495B60, the stage shadow-caster pass: a caster with neither renderable
//                       (+0x144 / +0x140 both 0) returned from the whole pass (0x495D65), so the rest of the
//                       list cast no shadow that frame and the list was not closed (0x48D630 skipped). Now it
//                       goes to "next caster" (0x495D1F), where a null caster pointer already goes (0x495C18).
// STAGE-BYTE  0x4902BB  FUN_00490280: mov byte [esi+edi+0x28018],1 indexes a two-entry per-viewport array by
//                       map id. Maps 12-16 mark a slot of viewport 0's 5-slot cache (+0x28024) in use with no
//                       object (it is never freed again, 0x4955F1), maps 17-21 its "touched" bytes (+0x28029).
//                       Now only maps 0-1 write. ps2maps owns these bytes when it is active (X-STAGEBYTE, same
//                       rule); this file patches them only while they are stock.
// BASE-GUARD  0x4293E5  FUN_004293B0 (camp owners): a camp whose type is >= 7 (the table at 0x74F380 has 7
//                       entries) or whose area row is >= 128 is treated as undefined (owner 3), as stock
//                       already does for -1. Logged when it fires.
// SPAWN-ROW   0x522DF1  FUN_00522D20 (a base spawning one unit): `n = [ebp+0xF0]` is the cell count of the base's
//                       spawn row, and the code then reads cell list[n - 1] unconditionally (the `n - 1 < n` test
//                       at 0x522DFA always passes, so the "use 0" branch is dead). A row with no cells reads
//                       list[-1]: a garbage cell index into the 0x268-byte cell table, or a fault when the list is
//                       empty. Now n <= 0 leaves through the function's own epilogue (0x52304D, where its other
//                       give-up paths go; same stack depth) and nothing spawns. Logged when it fires. SM5MOD also
//                       skips n == 1; that row is valid (list[0]) and stays stock here.
// BATTLEHEAP  0x582B7B  FUN_00582B70 (battle setup, from 0x406877) carves the battle pool from the game arena:
//                       0xBF6870 bytes (11.96 MB, a 0x20 header + 0xBF6850 for the free-list heap at
//                       ctx+0x976C, FUN_0067E650). SM5MOD doubles it to 24 MB against pool exhaustion in busy
//                       fights. The arena has ~130 MB free in battle (the pacing log line below), so the extra
//                       12 MB fits; the stock exe uses both sizes nowhere else. The free-bytes check before the
//                       carve (0x582B80) reads the same register, so a too-small arena still fails softly.
// GRID-CLAMP  six world -> cell converters (1000-, 250- and 4000-unit cells): a negative, NaN or > 95999
//                       coordinate became a cell index in the millions. Clamped to 0..95999 (the map is 96x96
//                       cells of 1000). In-range results are identical: stock truncates too (x87 RC=11 +
//                       fistp; here cvttss2si) and divides with the same mul/shr. Logged when it fires.
// EMPTY-FILE  0x50EBB0  The release function of the battle's model, texture, motion and weapon lists writes to a null
//                       pointer for a file that could not be turned into a resource. The colours 1 and 2 of soldier set 0
//                       have no texture for model 51 (archive entries 0x46E, 0x46F are empty), and the list of a battle
//                       takes in every army's colours, also of one without soldiers. Of all 63 battles only the PS2's He
//                       Bei (53sn_e.bin, third army: colour 1, set 0) has that: the game ended when one left it. Now a
//                       null pointer is skipped. Ours, not SM5MOD's.
#include <windows.h>

#include <cstdint>
#include <cstring>

#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr int kMaxCoord = 95999;
volatile LONG g_grid_hits = 0;
volatile LONG g_base_hits = 0;
volatile LONG g_spawn_hits = 0;
const uintptr_t kSpawnEpilogue = 0x52304D;

// cdecl: the raw coordinate (cvttss2si result) and the game's return address. Returns the clamped value.
int __cdecl GridClampLog(int raw, uint32_t caller) {
  const LONG n = InterlockedIncrement(&g_grid_hits);
  if (n <= 16 || (n & (n - 1)) == 0)
    LOG("engine fixes: grid position %d is off the map (caller 0x%08X), clamped [%ld so far]", raw, caller, n);
  return raw < 0 ? 0 : kMaxCoord;
}

// Cold path of the grid stubs: eax = raw coordinate in, clamped out. Keeps every other register, xmm0-7
// included (the converters are leaf functions the compiler may have kept xmm values live across).
__declspec(naked) void ClampSlow() {
  __asm {
    push ecx
    push edx
    push eax
    sub esp, 128
    movups [esp], xmm0
    movups [esp+16], xmm1
    movups [esp+32], xmm2
    movups [esp+48], xmm3
    movups [esp+64], xmm4
    movups [esp+80], xmm5
    movups [esp+96], xmm6
    movups [esp+112], xmm7
    push dword ptr [esp+144]  // the game's return address (above: raw, edx, ecx, return into the stub)
    push dword ptr [esp+132]  // raw
    call GridClampLog
    add esp, 8
    movups xmm0, [esp]
    movups xmm1, [esp+16]
    movups xmm2, [esp+32]
    movups xmm3, [esp+48]
    movups xmm4, [esp+64]
    movups xmm5, [esp+80]
    movups xmm6, [esp+96]
    movups xmm7, [esp+112]
    add esp, 132  // xmm area + raw
    pop edx
    pop ecx
    ret
  }
}

// 0x43ABB0 (1000): position in [ecx] (x at +0, z at +8); cell x -> *[esp+4], z -> *[esp+8]; eax = the z pointer.
__declspec(naked) void Grid1000A() {
  __asm {
    cvttss2si eax, dword ptr [ecx]
    cmp eax, 95999
    jbe x_ok
    call ClampSlow
  x_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 6
    mov eax, dword ptr [esp+4]
    mov dword ptr [eax], edx
    cvttss2si eax, dword ptr [ecx+8]
    cmp eax, 95999
    jbe z_ok
    call ClampSlow
  z_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 6
    mov eax, dword ptr [esp+8]
    mov dword ptr [eax], edx
    ret
  }
}

// 0x43AC20 (250): position in [ecx] (x at +0, z at +8); cell x -> *[esp+4], z -> *[esp+8]; eax = the z pointer.
__declspec(naked) void Grid250() {
  __asm {
    cvttss2si eax, dword ptr [ecx]
    cmp eax, 95999
    jbe x_ok
    call ClampSlow
  x_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 4
    mov eax, dword ptr [esp+4]
    mov dword ptr [eax], edx
    cvttss2si eax, dword ptr [ecx+8]
    cmp eax, 95999
    jbe z_ok
    call ClampSlow
  z_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 4
    mov eax, dword ptr [esp+8]
    mov dword ptr [eax], edx
    ret
  }
}

// 0x531980 (4000): position in [ecx] (x at +0, z at +8); cell x -> *[esp+4], z -> *[esp+8]; eax = the z pointer.
__declspec(naked) void Grid4000A() {
  __asm {
    cvttss2si eax, dword ptr [ecx]
    cmp eax, 95999
    jbe x_ok
    call ClampSlow
  x_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 8
    mov eax, dword ptr [esp+4]
    mov dword ptr [eax], edx
    cvttss2si eax, dword ptr [ecx+8]
    cmp eax, 95999
    jbe z_ok
    call ClampSlow
  z_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 8
    mov eax, dword ptr [esp+8]
    mov dword ptr [eax], edx
    ret
  }
}

// 0x42EDF0 (1000): position in [esi]; cell x -> [ecx], z -> [ecx+4]; returns ecx.
__declspec(naked) void Grid1000C() {
  __asm {
    cvttss2si eax, dword ptr [esi]
    cmp eax, 95999
    jbe x_ok
    call ClampSlow
  x_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 6
    mov dword ptr [ecx], edx
    cvttss2si eax, dword ptr [esi+8]
    cmp eax, 95999
    jbe z_ok
    call ClampSlow
  z_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 6
    mov dword ptr [ecx+4], edx
    mov eax, ecx
    ret
  }
}

// 0x536760 (4000): position in [esi]; cell x -> [ecx], z -> [ecx+4]; returns ecx.
__declspec(naked) void Grid4000B() {
  __asm {
    cvttss2si eax, dword ptr [esi]
    cmp eax, 95999
    jbe x_ok
    call ClampSlow
  x_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 8
    mov dword ptr [ecx], edx
    cvttss2si eax, dword ptr [esi+8]
    cmp eax, 95999
    jbe z_ok
    call ClampSlow
  z_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 8
    mov dword ptr [ecx+4], edx
    mov eax, ecx
    ret
  }
}

// 0x46A490 (1000): floats x, z at [esp+12], [esp+16]; cell x -> *[esp+4], z -> *[esp+8]; eax = the z pointer.
__declspec(naked) void Grid1000B() {
  __asm {
    cvttss2si eax, dword ptr [esp+12]
    cmp eax, 95999
    jbe x_ok
    call ClampSlow
  x_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 6
    mov eax, dword ptr [esp+4]
    mov dword ptr [eax], edx
    cvttss2si eax, dword ptr [esp+16]
    cmp eax, 95999
    jbe z_ok
    call ClampSlow
  z_ok:
    mov edx, 0x10624DD3
    mul edx
    shr edx, 6
    mov eax, dword ptr [esp+8]
    mov dword ptr [eax], edx
    ret
  }
}

// cdecl, from BaseGuard's cold path: the camp record (ebp - 0x134: index, type, area row).
void __cdecl BaseGuardLog(const uint32_t* rec) {
  const LONG n = InterlockedIncrement(&g_base_hits);
  if (n <= 32)
    LOG("engine fixes: camp %u has type %u / area row %u (out of range), treated as undefined [%ld so far]", rec[0],
        rec[1], rec[2], n);
}

// Replaces `mov eax,[ecx]; cmp eax,-1` at 0x4293E5 (the jne at 0x4293EA reads the flags).
__declspec(naked) void BaseGuard() {
  __asm {
    mov eax, dword ptr [ecx]
    cmp eax, -1
    je done
    cmp dword ptr [ebp-0x130], 7
    jae bad
    cmp dword ptr [ebp-0x12C], 128
    jae bad
    cmp eax, -1  // ZF = 0 again
    ret
  bad:
    push eax
    push ecx
    push edx
    sub esp, 128
    movups [esp], xmm0
    movups [esp+16], xmm1
    movups [esp+32], xmm2
    movups [esp+48], xmm3
    movups [esp+64], xmm4
    movups [esp+80], xmm5
    movups [esp+96], xmm6
    movups [esp+112], xmm7
    lea eax, [ebp-0x134]
    push eax
    call BaseGuardLog
    add esp, 4
    movups xmm0, [esp]
    movups xmm1, [esp+16]
    movups xmm2, [esp+32]
    movups xmm3, [esp+48]
    movups xmm4, [esp+64]
    movups xmm5, [esp+80]
    movups xmm6, [esp+96]
    movups xmm7, [esp+112]
    add esp, 128
    pop edx
    pop ecx
    pop eax
    or eax, -1
    cmp eax, -1
  done:
    ret
  }
}

// cdecl, from SpawnRowGuard's cold path: the base record (FUN_00522D20's ebp).
void __cdecl SpawnRowLog(const uint8_t* base) {
  const LONG n = InterlockedIncrement(&g_spawn_hits);
  if (n <= 16 || (n & (n - 1)) == 0)
    LOG("engine fixes: a base spawn row has %d cells (base record %p, +0x40 = %d), nothing spawned [%ld so far]",
        *reinterpret_cast<const int*>(base + 0xF0), base, *reinterpret_cast<const int*>(base + 0x40), n);
}

// Replaces `mov eax,[ebp+0xF0]` (6 bytes) at 0x522DF1. eax, ecx, edx and the XMM registers are free at the
// early exit: the function returns from the epilogue (the callers ignore eax, as on its other exits).
__declspec(naked) void SpawnRowGuard() {
  __asm {
    mov eax, dword ptr [ebp+0xF0]
    test eax, eax
    jle empty
    ret
  empty:
    add esp, 4  // our return address
    push ebp
    call SpawnRowLog
    add esp, 4
    jmp dword ptr [kSpawnEpilogue]
  }
}

// Replaces `mov byte [esi+edi+0x28018],1` at 0x4902BB (no flag reader before 0x4902E1's cmp).
__declspec(naked) void StageByte() {
  __asm {
    cmp esi, 2
    jae skip
    mov byte ptr [esi+edi+0x28018], 1
  skip:
    ret
  }
}

// ---- game arena read (docs/re/sm5mod_review.md row 7; diagnostic only) ----
// FUN_00403120 returns the arena singleton 0x774FB8 (its pointer is kept at 0x75C3F0 once made); +0x10 is its
// free bytes. Battle setup (FUN_00582B70, from 0x406877) carves the BattleHeap from it (0xBF6870 bytes stock) and fails
// softly when it does not fit. SM5MOD doubles that pool; this line shows whether the arena has the room.
constexpr uintptr_t kArenaPtr = 0x75C3F0;
constexpr uint32_t kBattleHeapStock = 0xBF6870;
constexpr uint32_t kBattleHeapBig = 0x01800020;  // 24 MB pool + the 0x20 header
uint32_t g_battle_heap_bytes = kBattleHeapStock;
uint32_t g_arena_min_free = 0xFFFFFFFF;

void ReportArena(double) {
  uint32_t free_bytes = 0;
  __try {
    const auto arena = *reinterpret_cast<const uint8_t* const volatile*>(kArenaPtr);
    if (!arena) return;
    free_bytes = *reinterpret_cast<const volatile uint32_t*>(arena + 0x10);
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return;
  }
  if (free_bytes < g_arena_min_free) g_arena_min_free = free_bytes;
  LOG("pacing:   game arena: %.2f MB free now, %.2f MB at the least this session (BattleHeap %.2f MB, "
      "included while in battle)",
      free_bytes / 1048576.0, g_arena_min_free / 1048576.0, g_battle_heap_bytes / 1048576.0);
}

bool At(uintptr_t va, const char* bytes, size_t n) {
  return hooks::Matches(va, reinterpret_cast<const uint8_t*>(bytes), n);
}

bool Rel32(uintptr_t va, uint8_t op, void* target, size_t len) {
  uint8_t b[16];
  b[0] = op;
  const auto rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(target) - (va + 5));
  std::memcpy(b + 1, &rel, 4);
  for (size_t i = 5; i < len; ++i) b[i] = 0x90;
  return hooks::WriteMemory(reinterpret_cast<void*>(va), b, len);
}

}  // namespace

void InstallEngineFixes() {
  char done[256] = "";
  char skipped[256] = "";
  const auto note = [&](bool ok, const char* name) {
    char* out = ok ? done : skipped;
    if (*out) strcat_s(out, 256, ", ");
    strcat_s(out, 256, name);
  };

  // AREA-SEG4: the loop bound byte of `cmp eax,0x14; jb 0x429DD2`.
  {
    const bool ok = At(0x429DDD, "\x83\xF8\x14\x72\xF0", 5) && hooks::WriteValue<uint8_t>(0x429DDF, 0x18);
    note(ok, "area seg4 24");
  }
  // SHADOW-NULL: je 0x495D65 -> je 0x495D1F (rel32 from 0x495C74).
  {
    const bool ok = At(0x495C6E, "\x0F\x84\xF1\x00\x00\x00", 6) && hooks::WriteValue<int32_t>(0x495C70, 0x495D1F - 0x495C74);
    note(ok, "shadow pass skip-null");
  }
  // STAGE-BYTE: only while stock (ps2maps' X-STAGEBYTE cave applies the same rule otherwise).
  if (At(0x4902BB, "\xC6\x84\x3E\x18\x80\x02\x00\x01", 8)) {
    note(Rel32(0x4902BB, 0xE8, reinterpret_cast<void*>(&StageByte), 8), "stage byte guard");
  } else {
    note(true, "stage byte guard (ps2maps)");
  }
  // BASE-GUARD
  {
    const bool ok = At(0x4293E5, "\x8B\x01\x83\xF8\xFF", 5) && Rel32(0x4293E5, 0xE8, reinterpret_cast<void*>(&BaseGuard), 5);
    note(ok, "camp guard");
  }
  // SPAWN-ROW
  {
    const bool ok = At(0x522DF1, "\x8B\x85\xF0\x00\x00\x00", 6) &&
                    Rel32(0x522DF1, 0xE8, reinterpret_cast<void*>(&SpawnRowGuard), 6);
    note(ok, "empty spawn row guard");
  }
  // BATTLEHEAP: the two immediates (alloc size, then the pool size given to the heap init).
  {
    const bool ok = At(0x582B7B, "\xBE\x70\x68\xBF\x00", 5) && At(0x582BC4, "\x68\x50\x68\xBF\x00", 5) &&
                    hooks::WriteValue<uint32_t>(0x582B7C, kBattleHeapBig) &&
                    hooks::WriteValue<uint32_t>(0x582BC5, kBattleHeapBig - 0x20);
    if (ok) g_battle_heap_bytes = kBattleHeapBig;
    note(ok, "battle pool 24 MB");
  }
  // GRID-CLAMP: whole-function replacements (jmp at the entry), prologue checked.
  {
    struct G {
      uintptr_t va;
      const char* sig;
      void (*fn)();
    };
    const G grid[] = {
        {0x43ABB0, "\x83\xEC\x0C\xD9\x01\xD9\x7C\x24\x02", &Grid1000A},
        {0x46A490, "\x83\xEC\x08\xD9\x44\x24\x14\xD9\x7C", &Grid1000B},
        {0x42EDF0, "\x83\xEC\x0C\xD9\x06\xD9\x7C\x24\x02", &Grid1000C},
        {0x43AC20, "\x83\xEC\x0C\xD9\x01\xD9\x7C\x24\x02", &Grid250},
        {0x531980, "\x83\xEC\x0C\xD9\x01\xD9\x7C\x24\x02", &Grid4000A},
        {0x536760, "\x83\xEC\x0C\xD9\x06\xD9\x7C\x24\x02", &Grid4000B},
    };
    int n = 0;
    for (const G& g : grid) n += At(g.va, g.sig, 9) && Rel32(g.va, 0xE9, reinterpret_cast<void*>(g.fn), 5);
    note(n == 6, n == 6 ? "grid clamps" : "grid clamps (some sites differ)");
  }
  // EMPTY-FILE: the function again, with `test ecx,ecx; je ret`, in the 32 bytes up to the next one.
  {
    const bool ok = At(0x50EBB0, "\x8B\x4C\x24\x04\x83\x41\x04\xFF\x75\x07\x8B\x01\x8B\x50\x04\xFF\xD2\xC2\x04\x00\xCC\xCC\xCC\xCC", 24) &&
                    hooks::WriteMemory(reinterpret_cast<void*>(0x50EBB0),
                                       "\x8B\x4C\x24\x04\x85\xC9\x74\x0D\x83\x41\x04\xFF\x75\x07\x8B\x01\x8B\x50\x04\xFF\xD2\xC2\x04\x00", 24);
    note(ok, "empty file in a battle's lists");
  }
  LOG("engine fixes: %s%s%s", done, *skipped ? "; NOT applied (bytes differ): " : "", skipped);
  pacing::AddExtraReport(&ReportArena);
}

}  // namespace dw6::game
