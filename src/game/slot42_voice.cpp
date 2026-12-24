// Meng Huo's own voice (docs/re/character_import.md section 11, stage D).
//
// The voice group in a unit's row picks three things: the sound bank with its 15 battle shouts (13 + group), the
// voices of the victory and defeat screens, and the spoken lines. Officers are groups 0-46, soldiers 47-50.
// Groups 51-53 have sounds in se.bin, but the game never loads them by itself; 53 becomes his.
//
// All of it comes from one file, mods\guests\menghuo\voice.bin (tools/ps3/menghuo_voice.py, from the player's own
// Empires disc), which gets the last free dummy entry of the archive, 0x46F. So the English and the Japanese voice
// files stay as they are. Spoken clips have the voice numbers 8000-8052, far behind any voice file; the lines
// carry the number at their end like the stock ones ("...@08000").
//
// The bank also has his hit sounds. A move names its sounds by cue (0-0xF4, table at 0x712440). His have ten more,
// 0xF7-0x101; the table grows by them, to the sounds of voice group 51, which no unit has and the game never loads.
// Those are looked up in his bank instead, from place 19 on. As sounds of a group above 46 they get the same
// random pitch, limits and range as other hits.
//
// Without the file he keeps Xu Zhu's voice. Which line fits which occasion, and
// which parts of the sound code matter: SM5MOD (MIT, THIRD_PARTY_NOTICES.md).

#include "game/slot42_voice.h"

#include <windows.h>

#include <algorithm>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uint32_t kEntry = 0x46F;       // an empty dummy file
constexpr uint32_t kFirstId = 8000;
constexpr uint32_t kClips = 53;          // 51 lines, victory, defeat
constexpr uint32_t kVictoryId = 8051, kDefeatId = 8052;
constexpr uint32_t kClipBuffer = 0x4EF84;  // what the game reads a clip into
constexpr uint32_t kBankRow = 66 * 16;     // of sound bank 66 = 13 + 53 in seidx.bin
static_assert(kGuestVoiceGroup == 53);     // the assembly below has the numbers written out

struct Range {
  uint32_t offset, size;
};
Range g_bank[2];                         // _HBW, _DBW
Range g_clips[kClips];
const char* g_lines[30 + 14 + 7];        // message_e.bin blocks 3, 4, 5
struct Block {                           // as the game holds a block of message_e.bin
  uint32_t unused, count;
  const char* const* lines;
};
const Block g_block4 = {0, 14, g_lines + 30}, g_block5 = {0, 7, g_lines + 44};
// The game adds 0x428 / 0x430 to the start of the index for bank 66; from here that is g_bank.
const uint8_t* const g_bank_index = reinterpret_cast<const uint8_t*>(g_bank) - kBankRow - 8;

// Hit sounds: cue 0xF5 + n is place 19 + n of the bank, played as sound 1285 + n (group 51). 0xFF means "no cue" in
// the moves, so the tenth is cue 0x101. The first two are not his: silent, as before.
constexpr uint32_t kStockCues = 0xF5, kCues = 0x102;
constexpr uint32_t kHitSound = 0x13C + 51 * 19, kHitPlace = 19, kHits = 12;
constexpr int32_t kNoSound = 0x53E;
constexpr uint32_t kCueTable = 0x712440;
int32_t g_cues[kCues];
bool g_hits = false;                     // an older voice.bin has none

std::vector<char> g_header;
int g_file = -1;
bool g_installed = false;

// ---- hooks ----------------------------------------------------------------------
// Calls written over whole instructions, which they repeat for everyone else (SCREAM2D, SCREAM3D: jumps).
#define NAKED __declspec(naked) void

// FUN_0059c7b0 loads a sound bank: ESI = bank * 16, the index of se.bin at [EBX+8].
NAKED Hook_BANKHEAD() {
  __asm {
    shl esi, 4
    mov eax, [ebx + 8]
    cmp esi, 0x420
    jne done
    mov eax, g_bank_index
  done:
    ret
  }
}
NAKED Hook_BANKDATA() {
  __asm {
    mov eax, [ebx + 8]
    cmp esi, 0x420
    jne done
    mov eax, g_bank_index
  done:
    mov edi, [eax + esi + 0x14]
    ret
  }
}
uintptr_t g_read_entry = 0x4026A0;
NAKED Hook_BANKREAD() {  // call FUN_004026a0(entry 2 = se.bin, buffer, offset, size)
  __asm {
    cmp esi, 0x420
    jne go
    mov dword ptr [esp + 4], 0x46F
  go:
    jmp dword ptr [g_read_entry]
  }
}
void (*const Hook_BANKREAD1)() = Hook_BANKREAD;
void (*const Hook_BANKREAD2)() = Hook_BANKREAD;

uintptr_t g_group_of = 0x59DFF0;
NAKED Hook_ONEATATIME() {  // call FUN_0059dff0: sound -> group; officers (up to 46) say one thing at a time
  __asm {
    call dword ptr [g_group_of]
    cmp eax, 53
    jne done
    xor eax, eax
  done:
    ret
  }
}

// Columns 15 and 16 of a group are clips of voice.bin: 0xE5D + 2 * group and the next.
uintptr_t g_2d_check = 0x59E160, g_2d_play = 0x59E167, g_2d_none = 0x59E1CF;
NAKED Hook_SCREAM2D() {  // EAX = group, ECX = column
  __asm {
    cmp eax, 53
    je his
    cmp eax, 0x2E
    jg none
    lea eax, [ecx + eax * 2 + 0xE4E]
    jmp dword ptr [g_2d_check]
  his:
    lea eax, [ecx + 8051 - 15]
    jmp dword ptr [g_2d_play]
  none:
    jmp dword ptr [g_2d_none]
  }
}
uintptr_t g_3d_check = 0x59E200, g_3d_play = 0x59E208, g_3d_none = 0x59E262;
NAKED Hook_SCREAM3D() {  // ECX = group, EDX = column
  __asm {
    cmp ecx, 53
    je his
    cmp ecx, 0x2E
    jg none
    lea ecx, [edx + ecx * 2 + 0xE4E]
    jmp dword ptr [g_3d_check]
  his:
    lea ecx, [edx + 8051 - 15]
    jmp dword ptr [g_3d_play]
  none:
    jmp dword ptr [g_3d_none]
  }
}

// The victory and defeat screens: EAX = group -> EBX = voice number, EAX / ECX = frames shown at least.
NAKED Hook_VICTORY() {
  __asm {
    cmp eax, 53
    je his
    lea ebx, [eax + eax + 0xE5D]
    mov eax, [eax * 4 + 0x717028]
    ret
  his:
    mov ebx, 8051
    mov eax, 90
    ret
  }
}
NAKED Hook_DEFEAT() {
  __asm {
    cmp eax, 53
    je his
    mov ecx, [eax * 4 + 0x717100]
    lea ebx, [eax + eax + 0xE5E]
    ret
  his:
    mov ecx, 90
    mov ebx, 8052
    ret
  }
}

// FUN_0059f370 plays a voice number. First it looks for the file and the place in its index ...
uintptr_t g_find_clip = 0x59F2D0;
NAKED Hook_CLIPFIND() {  // call FUN_0059f2d0(EAX = number, &file, &place), both 0 beforehand
  __asm {
    cmp eax, 8000
    jb stock
    cmp eax, 8052
    ja stock
    mov al, 1
    ret 8
  stock:
    jmp dword ptr [g_find_clip]
  }
}
// ... then it has read EDX = offset and EBX = size there, and takes the archive entry of the file.
NAKED Hook_CLIPREAD() {
  __asm {
    mov eax, [eax * 4 + 0x74D040]
    push ecx
    mov ecx, [esp + 0x24]  // the voice number
    sub ecx, 8000
    cmp ecx, 53
    jae stock
    mov eax, 0x46F
    mov edx, dword ptr g_clips[ecx * 8]
    mov ebx, dword ptr g_clips[ecx * 8 + 4]
  stock:
    pop ecx
    cmp byte ptr [esi + 0xA8], 0
    ret
  }
}

// The spoken lines: [EAX+8] = group; above 46 there is no text (jbe follows). Block 3: EBX = which of 30.
uintptr_t g_line3_done = 0x53FD30;
NAKED Hook_LINE3() {
  __asm {
    mov eax, [eax + 8]
    cmp eax, 53
    jne stock
    cmp ebx, 30
    jae stock
    mov ecx, dword ptr g_lines[ebx * 4]
    add esp, 4
    jmp dword ptr [g_line3_done]
  stock:
    cmp eax, 0x2E
    ret
  }
}
// Blocks 4 and 5 have 6 sets of 7 lines per group: set 0 or 1 for anybody (by the other officer's kingdom), the
// rest for a certain other officer. He has sets 0 and 1 of block 4 and one of block 5.
NAKED Hook_GROUP4() {
  __asm {
    mov ebp, [eax + 8]
    cmp ebp, 53
    je done
    cmp ebp, 0x2E
  done:
    ret
  }
}
NAKED Hook_LINE4() {  // EAX = place of the set, EDI = set, args: block, line
  __asm {
    mov ecx, [esp + 0x18]
    cmp ebp, 53
    je his
    add eax, [esp + 0x1C]
    ret
  his:
    xor eax, eax
    cmp edi, 1
    jne first
    mov eax, 7
  first:
    add eax, [esp + 0x1C]
    mov ecx, offset g_block4
    ret
  }
}
NAKED Hook_GROUP5() {
  __asm {
    mov ebx, [eax + 8]
    cmp ebx, 53
    je done
    cmp ebx, 0x2E
  done:
    ret
  }
}
NAKED Hook_LINE5() {
  __asm {
    mov ecx, [esp + 0x18]
    cmp ebx, 53
    je his
    add eax, [esp + 0x1C]
    ret
  his:
    mov eax, [esp + 0x1C]
    mov ecx, offset g_block5
    ret
  }
}

// FUN_0059cb90 finds bank and place of a sound: EAX = group, EDX = place -> EAX = bank 13 + group, EBP = place.
NAKED Hook_HITBANK() {
  __asm {
    add eax, 13
    mov ebp, edx
    cmp eax, 13 + 51
    jne done
    mov eax, 66
    add ebp, 19
  done:
    ret
  }
}

// ---- install ----------------------------------------------------------------------
struct Hook {
  const char* name;
  uint32_t va;
  uint8_t len;
  const char* bytes;
  void* fn;
};
const Hook kHooks[] = {
#define HOOK(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
#include "game/slot42_voice.inc"
#undef HOOK
};
struct ByteEdit {
  uint32_t va;
  uint8_t was, now;
};
constexpr ByteEdit kBytes[] = {
#define VOICE_BYTE(va, was, now) {va, was, now},
#include "game/slot42_voice.inc"
#undef VOICE_BYTE
};
// Operands of the five places that check a cue and the four that look it up.
struct CueEdit {
  uint32_t va, was, now;
};
const CueEdit kCueEdits[] = {
#define VOICE_CUES(va, was, now) {va, was, now},
#define VOICE_CUE_TABLE(va) {va, kCueTable, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(g_cues))},
#include "game/slot42_voice.inc"
#undef VOICE_CUES
#undef VOICE_CUE_TABLE
};
const Hook kHitHook = {"HITBANK", 0x59CBCE, 5, "\x83\xC0\x0D\x8B\xEA", reinterpret_cast<void*>(Hook_HITBANK)};

// Operands with the number of voices, or that - 1; voice_bank.cpp may have raised them before. The fourth, in
// FUN_0059f2d0, stays: it guards the numbers between the voice file's last and his first.
struct Bound {
  uint32_t va, was, now;
};
constexpr Bound kBounds[] = {{0x59F386, 0xFAF, kFirstId + kClips - 1},
                             {0x59F35B, 0xFB0, kFirstId + kClips},
                             {0x59ECA9, 0xFB0, kFirstId + kClips}};
constexpr uint32_t kBankBound = 0x59F2DA;

// Null, or what is wrong with the file.
const char* ReadVoiceFile(const std::wstring& path) {
  std::ifstream in(path, std::ios::binary | std::ios::ate);
  if (!in) return "cannot be read";
  const uint64_t size = static_cast<uint64_t>(in.tellg());
  struct Head {
    char magic[8];
    uint32_t version, header;
    Range bank[2];
    uint32_t clips;
    Range clip[kClips];
    uint32_t line[std::size(g_lines)];
  } h;
  in.seekg(0);
  if (!in.read(reinterpret_cast<char*>(&h), sizeof(h)) || std::memcmp(h.magic, "DW6VOICE", 8)) return "is not a voice file";
  if (h.version != 1 || h.clips != kClips || h.header < sizeof(h) || h.header > 0x10000) return "has another version";
  const auto inside = [&](const Range& r) {
    return r.offset >= h.header && r.size && static_cast<uint64_t>(r.offset) + r.size <= size;
  };
  for (const Range& r : h.bank)
    if (!inside(r)) return "is damaged";
  for (const Range& r : h.clip)
    if (!inside(r) || r.size > kClipBuffer) return "is damaged";
  uint16_t places = 0;  // of the bank: _HBW header + 14
  in.seekg(h.bank[0].offset + 14);
  if (!in.read(reinterpret_cast<char*>(&places), 2)) return "is damaged";
  g_hits = places == kHitPlace + kHits;
  g_header.resize(h.header);
  in.seekg(0);
  if (!in.read(g_header.data(), h.header)) return "is damaged";
  g_header.back() = 0;
  for (size_t i = 0; i < std::size(g_lines); ++i) {
    if (h.line[i] < sizeof(h) || h.line[i] >= h.header) return "is damaged";
    g_lines[i] = g_header.data() + h.line[i];
  }
  std::copy(std::begin(h.bank), std::end(h.bank), g_bank);
  std::copy(std::begin(h.clip), std::end(h.clip), g_clips);
  return nullptr;
}

bool WriteHook(const Hook& h) {
  uint8_t code[16];
  std::memset(code, 0x90, sizeof(code));
  const bool jump = h.fn == reinterpret_cast<void*>(Hook_SCREAM2D) || h.fn == reinterpret_cast<void*>(Hook_SCREAM3D);
  code[0] = jump ? 0xE9 : 0xE8;
  const uint32_t rel = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(h.fn)) - (h.va + 5);
  std::memcpy(code + 1, &rel, 4);
  return hooks::WriteMemory(reinterpret_cast<void*>(static_cast<uintptr_t>(h.va)), code, h.len);
}

bool InstallHits() {
  if (!hooks::Matches(kHitHook.va, reinterpret_cast<const uint8_t*>(kHitHook.bytes), kHitHook.len)) return false;
  for (const CueEdit& e : kCueEdits)
    if (*reinterpret_cast<const uint32_t*>(static_cast<uintptr_t>(e.va)) != e.was) return false;
  std::copy_n(reinterpret_cast<const int32_t*>(static_cast<uintptr_t>(kCueTable)), kStockCues, g_cues);
  std::fill(g_cues + kStockCues, g_cues + kCues, kNoSound);
  for (uint32_t n = 2; n < kHits; ++n) g_cues[n == 10 ? kCues - 1 : kStockCues + n] = kHitSound + n;
  bool ok = WriteHook(kHitHook);  // first the sounds, then the tables, then the limits
  for (const CueEdit& e : kCueEdits) ok &= hooks::WriteValue(e.va, e.now);
  return ok;
}

}  // namespace

bool InstallSlot42Voice() {
  const std::wstring path = config::GameDir() + L"mods\\guests\\menghuo\\voice.bin";
  if (GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) {
    LOG("menghuo: voice.bin is not installed - using Xu Zhu's voice");
    return false;
  }
  if (const char* why = ReadVoiceFile(path)) {
    LOG("menghuo: voice.bin %s - using Xu Zhu's voice", why);
    return false;
  }
  uint32_t bad = 0;
  for (const Hook& h : kHooks)
    if (!hooks::Matches(h.va, reinterpret_cast<const uint8_t*>(h.bytes), h.len)) bad = h.va;
  for (const ByteEdit& b : kBytes)
    if (!hooks::Matches(b.va, &b.was, 1)) bad = b.va;
  const uint32_t last = *reinterpret_cast<const uint32_t*>(static_cast<uintptr_t>(kBankBound));
  if (last < 0xFAF || last >= kFirstId) bad = kBankBound;
  for (const Bound& b : kBounds)
    if (*reinterpret_cast<const uint32_t*>(static_cast<uintptr_t>(b.va)) != b.was + (last - 0xFAF)) bad = b.va;
  if (bad) {
    LOG("menghuo: 0x%08X does not match - using Xu Zhu's voice", static_cast<unsigned>(bad));
    return false;
  }
  g_file = RegisterVirtualFile(path);
  if (g_file < 0) return false;

  bool ok = true;
  for (const Hook& h : kHooks) ok &= WriteHook(h);
  for (const ByteEdit& b : kBytes) ok &= hooks::WriteValue(b.va, b.now);
  for (const Bound& b : kBounds) ok &= hooks::WriteValue(b.va, b.now);
  if (!ok) {
    LOG("menghuo: a write FAILED - using Xu Zhu's voice");
    return false;
  }
  g_installed = true;
  if (g_hits && !InstallHits()) {
    g_hits = false;
    LOG("menghuo: the sound cues do not match - some of his hits stay silent");
  }
  LOG("menghuo: his voice is ready (%zu hooks, voices %u-%u, hit sounds %s)", std::size(kHooks), kFirstId,
      kFirstId + kClips - 1, g_hits ? "ready" : "missing");
  return true;
}

int32_t Slot42VoiceGroup(int32_t (*units)[18], int count, int32_t stand_in) {
  if (!g_installed) return stand_in;
  // One unused unit type has group 53. It stays as silent as before in 52, which is still never loaded.
  for (int i = 0; i < count; ++i)
    if (units[i][2] == kGuestVoiceGroup) units[i][2] = kGuestVoiceGroup - 1;
  uint32_t offset = 0, size = 0;
  if (!VirtualFileRange(g_file, &offset, &size)) {
    LOG("menghuo: voice.bin is not available - using Xu Zhu's voice");
    return stand_in;
  }
  auto* e = reinterpret_cast<uint32_t*>(addr::LinkArchive + addr::LinkTableOffset) + 5 * kEntry;
  e[0] = size, e[1] = offset, e[2] = 0, e[3] = 0;
  return kGuestVoiceGroup;
}

}  // namespace dw6::game
