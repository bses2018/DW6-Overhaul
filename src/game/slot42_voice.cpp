// Own voices of the added officers (docs/re/character_import.md section 11, stage D, and section 13).
//
// The voice group in a unit's row picks three things: the sound bank with its 15 battle shouts (13 + group), the
// voices of the victory and defeat screens, and the spoken lines. Officers are groups 0-46, soldiers 47-50.
// Groups 51-53 have sounds in se.bin, but the game never loads them by itself: 53 becomes Meng Huo's, 52 Orochi's.
// Officers after them get new groups from 55 on, for which the limits of the sound code are raised. 54 stays
// unused: its first sound would be number 0x53E, the game's "none".
//
// All of a voice comes from one file, mods\guests\<name>\voice.bin (tools/ps3/menghuo_voice.py, tools/wo3u/
// guest_voice.py, from the player's own games). The files lie one behind the other past the archive, and the last
// free dummy entry, 0x46F, covers them all. So the English and the Japanese voice files stay as they are. Spoken
// clips have the voice numbers 8000 + 53 * guest and up, far behind any voice file; the lines carry the number at
// their end like the stock ones ("...@08000").
//
// Meng Huo's bank also has his hit sounds. A move names its sounds by cue (0-0xF4, table at 0x712440). His have ten
// more, 0xF7-0x101; the table grows by them, to the sounds of voice group 51, which no unit has and the game never
// loads. Those are looked up in his bank instead, from place 19 on. As sounds of a group above 46 they get the same
// random pitch, limits and range as other hits.
//
// Sounds of a moveset set (docs/re/moveset_sets.md section 22): mods\movesets\<officer>\<set>\sounds.bin, a bank of the
// same form with up to three sounds, for cues 0x102 to 0x104. They are the sounds of group 51 that Meng Huo leaves
// free, and the bank is the one of that group, 64, which the game never loads. battle_sound.cpp loads it.
//
// voice.bin is the English voice and voice_jp.bin the Japanese one (tools/newchars/guest_voices.py). The one of
// [Audio] voice_language is used, and the other when it is missing. Without both Meng Huo keeps Xu Zhu's voice, an
// officer with kMovesOwnVoice is silent, and one without that flag uses the stand-in's voice. Which line fits which occasion, and which parts of the sound code matter: SM5MOD (MIT,
// THIRD_PARTY_NOTICES.md).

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
#include "game/slot42_guests.h"

namespace dw6::game {
namespace {

constexpr uint32_t kEntry = 0x46F;       // an empty dummy file
constexpr uint32_t kFirstId = 8000;
constexpr uint32_t kClips = 53, kLines = 30 + 14 + 7;  // the lines, victory, defeat; message_e.bin blocks 3, 4, 5
constexpr uint32_t kClipBuffer = 0x4EF84;  // what the game reads a clip into
constexpr int kGroups = VoiceGroupOf(kMaxGuests - 1) + 1, kBanks = 13 + kGroups;
constexpr int kFirstBank = 13 + 51;
static_assert(VoiceGroupOf(0) == 53 && VoiceGroupOf(1) == 52 && VoiceGroupOf(2) == 55);
// for the assembly
enum : uint32_t { kGroupEnd = kGroups, kBank0 = kFirstBank, kBankEnd = kBanks - kFirstBank, kBankRow0 = kFirstBank * 16,
                  kClipEnd = kMaxGuests * kClips };

struct Range {
  uint32_t offset, size;
};
struct Voice {                           // of one officer, as in his file
  bool active, ready;                    // has a group of his own; has a file
  int file;                              // RegisterVirtualFile
  Range bank[2];                         // _HBW, _DBW
  Range clip[kClips];
  std::vector<char> header;
  const char* line[kLines];
} g_voices[kMaxGuests];
// What the hooks read. Offsets count from the start of the archive entry; size 0: not there.
Range g_banks[kBanks - kFirstBank][2];
Range g_clips[kClipEnd];
uint32_t g_first[kGroups];               // by group: his first voice number, 0 = not an added officer
const char* const* g_lines[kGroups];
struct Block {                           // as the game holds a block of message_e.bin
  uint32_t unused, count;
  const char* const* lines;
};
Block g_block4[kGroups], g_block5[kGroups];
uint8_t g_silent[kBanks - kFirstBank];   // banks without a file: nothing to load
// The game adds 8 / 0x10 and 16 * bank to the start of the index.
const uint8_t* const g_bank_index = reinterpret_cast<const uint8_t*>(g_banks) - kBankRow0 - 8;

// Hit sounds: cue 0xF5 + n is place 19 + n of the bank, played as sound 1285 + n (group 51). 0xFF means "no cue" in
// the moves, so the tenth is cue 0x101. The first two are not his: silent, as before.
constexpr uint32_t kStockCues = 0xF5, kCues = 0x105;
constexpr uint32_t kHitSound = 0x13C + 51 * 19, kHitPlace = 19, kHits = 12;
constexpr int32_t kNoSound = 0x53E;
constexpr uint32_t kCueTable = 0x712440;
int32_t g_cues[kCues];
bool g_hits = false;                     // an older voice.bin has none

// The sounds of a set: place in the bank and number behind sound 1285. Places 2-11 are Meng Huo's; 15 and 16 are the
// columns of spoken clips.
constexpr uint32_t kSetPlaces[] = {0, 1, 14}, kSetCue = 0x102;
static_assert(kSetCue + std::size(kSetPlaces) == kCues);
struct SetSounds {
  int file = -1;                         // RegisterVirtualFile
  Range bank[2] = {};
  bool cue[std::size(kSetPlaces)] = {};  // has a sound
} g_set;

bool g_installed = false, g_others = false;  // g_others: somebody after Meng Huo has a group

// ---- hooks ----------------------------------------------------------------------
// Calls written over whole instructions, which they repeat for everyone else (SCREAM2D, SCREAM3D: jumps).
#define NAKED __declspec(naked) void

// FUN_0059c7b0 loads a sound bank: ESI = bank * 16, the index of se.bin at [EBX+8].
NAKED Hook_BANKHEAD() {
  __asm {
    shl esi, 4
    cmp esi, kBankRow0
    jb stock
    mov eax, g_bank_index
    cmp dword ptr [eax + esi + 0xC], 0
    jne done
  stock:
    mov eax, [ebx + 8]
  done:
    ret
  }
}
NAKED Hook_BANKDATA() {
  __asm {
    cmp esi, kBankRow0
    jb stock
    mov eax, g_bank_index
    cmp dword ptr [eax + esi + 0xC], 0
    jne done
  stock:
    mov eax, [ebx + 8]
  done:
    mov edi, [eax + esi + 0x14]
    ret
  }
}
uintptr_t g_read_entry = 0x4026A0;
NAKED Hook_BANKREAD() {  // call FUN_004026a0(entry 2 = se.bin, buffer, offset, size)
  __asm {
    cmp esi, kBankRow0
    jb go
    push eax
    mov eax, g_bank_index
    cmp dword ptr [eax + esi + 0xC], 0
    pop eax
    je go
    mov dword ptr [esp + 4], 0x46F
  go:
    jmp dword ptr [g_read_entry]
  }
}
void (*const Hook_BANKREAD1)() = Hook_BANKREAD;
void (*const Hook_BANKREAD2)() = Hook_BANKREAD;

// FUN_0059c9c0(sound manager), EDI = bank: finds a place for a bank and loads it. A battle stops loading banks at the
// first one that fails, so the bank of an officer without a file counts as loaded.
NAKED Hook_LOADBANK() {
  __asm {
    lea eax, [edi - kBank0]
    cmp eax, kBankEnd
    jae stock
    cmp byte ptr g_silent[eax], 0
    je stock
    add esp, 4
    mov al, 1
    ret 4
  stock:
    pop eax
    push ebx
    mov ebx, [esp + 8]
    jmp eax
  }
}

uintptr_t g_group_of = 0x59DFF0;
NAKED Hook_ONEATATIME() {  // call FUN_0059dff0: sound -> group; officers (up to 46) say one thing at a time
  __asm {
    call dword ptr [g_group_of]
    cmp eax, kGroupEnd
    jae done
    cmp dword ptr g_first[eax * 4], 0
    je done
    xor eax, eax
  done:
    ret
  }
}

// Columns 15 and 16 of a group are clips of voice.bin: 0xE5D + 2 * group and the next. The group is within the limits.
uintptr_t g_2d_check = 0x59E160, g_2d_play = 0x59E167, g_2d_none = 0x59E1CF;
NAKED Hook_SCREAM2D() {  // EAX = group, ECX = column
  __asm {
    cmp dword ptr g_first[eax * 4], 0
    jne his
    cmp eax, 0x2E
    jg none
    lea eax, [ecx + eax * 2 + 0xE4E]
    jmp dword ptr [g_2d_check]
  his:
    mov eax, dword ptr g_first[eax * 4]
    lea eax, [ecx + eax + 51 - 15]
    jmp dword ptr [g_2d_play]
  none:
    jmp dword ptr [g_2d_none]
  }
}
uintptr_t g_3d_check = 0x59E200, g_3d_play = 0x59E208, g_3d_none = 0x59E262;
NAKED Hook_SCREAM3D() {  // ECX = group, EDX = column
  __asm {
    cmp dword ptr g_first[ecx * 4], 0
    jne his
    cmp ecx, 0x2E
    jg none
    lea ecx, [edx + ecx * 2 + 0xE4E]
    jmp dword ptr [g_3d_check]
  his:
    mov ecx, dword ptr g_first[ecx * 4]
    lea ecx, [edx + ecx + 51 - 15]
    jmp dword ptr [g_3d_play]
  none:
    jmp dword ptr [g_3d_none]
  }
}

// The victory and defeat screens: EAX = group -> EBX = voice number, EAX / ECX = frames shown at least.
NAKED Hook_VICTORY() {
  __asm {
    cmp eax, kGroupEnd
    jae stock
    mov ebx, dword ptr g_first[eax * 4]
    test ebx, ebx
    jne his
  stock:
    lea ebx, [eax + eax + 0xE5D]
    mov eax, [eax * 4 + 0x717028]
    ret
  his:
    add ebx, 51
    mov eax, 90
    ret
  }
}
NAKED Hook_DEFEAT() {
  __asm {
    cmp eax, kGroupEnd
    jae stock
    mov ebx, dword ptr g_first[eax * 4]
    test ebx, ebx
    jne his
  stock:
    mov ecx, [eax * 4 + 0x717100]
    lea ebx, [eax + eax + 0xE5E]
    ret
  his:
    mov ecx, 90
    add ebx, 52
    ret
  }
}

// FUN_0059f370 plays a voice number. First it looks for the file and the place in its index ...
uintptr_t g_find_clip = 0x59F2D0;
NAKED Hook_CLIPFIND() {  // call FUN_0059f2d0(EAX = number, &file, &place), both 0 beforehand
  __asm {
    lea ecx, [eax - 8000]
    cmp ecx, kClipEnd
    jae stock
    cmp dword ptr g_clips[ecx * 8 + 4], 0
    je stock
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
    cmp ecx, kClipEnd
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
    cmp eax, kGroupEnd
    jae stock
    cmp ebx, 30
    jae stock
    mov ecx, dword ptr g_lines[eax * 4]
    test ecx, ecx
    je stock
    mov ecx, [ecx + ebx * 4]
    add esp, 4
    jmp dword ptr [g_line3_done]
  stock:
    cmp eax, 0x2E
    ret
  }
}
// Blocks 4 and 5 have 6 sets of 7 lines per group: set 0 or 1 for anybody (by the other officer's kingdom), the
// rest for a certain other officer. An added one has sets 0 and 1 of block 4 and one of block 5.
NAKED Hook_GROUP4() {
  __asm {
    mov ebp, [eax + 8]
    cmp ebp, kGroupEnd
    jae stock
    cmp dword ptr g_lines[ebp * 4], 0
    je stock
    cmp ebp, ebp
    ret
  stock:
    cmp ebp, 0x2E
    ret
  }
}
NAKED Hook_LINE4() {  // EAX = place of the set, EDI = set, args: block, line
  __asm {
    mov ecx, [esp + 0x18]
    cmp dword ptr g_lines[ebp * 4], 0
    jne his
    add eax, [esp + 0x1C]
    ret
  his:
    xor eax, eax
    cmp edi, 1
    jne first
    mov eax, 7
  first:
    add eax, [esp + 0x1C]
    lea ecx, [ebp + ebp * 2]
    lea ecx, g_block4[ecx * 4]
    ret
  }
}
NAKED Hook_GROUP5() {
  __asm {
    mov ebx, [eax + 8]
    cmp ebx, kGroupEnd
    jae stock
    cmp dword ptr g_lines[ebx * 4], 0
    je stock
    cmp ebx, ebx
    ret
  stock:
    cmp ebx, 0x2E
    ret
  }
}
NAKED Hook_LINE5() {
  __asm {
    mov ecx, [esp + 0x18]
    cmp dword ptr g_lines[ebx * 4], 0
    jne his
    add eax, [esp + 0x1C]
    ret
  his:
    mov eax, [esp + 0x1C]
    lea ecx, [ebx + ebx * 2]
    lea ecx, g_block5[ecx * 4]
    ret
  }
}
static_assert(sizeof(Block) == 12);

// FUN_0059cb90 finds bank and place of a sound: EAX = group, EDX = place -> EAX = bank 13 + group, EBP = place.
// Places 2 to 11 of group 51 are Meng Huo's.
NAKED Hook_HITBANK() {
  __asm {
    add eax, 13
    mov ebp, edx
    cmp eax, 13 + 51
    jne done
    cmp edx, 2
    jb done
    cmp edx, 12
    jae done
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
// Only with officers from group 55 on: the limits of the sound code for groups, banks and sound numbers.
struct Limit {
  uint32_t va;
  int size;
  uint32_t was, now;
};
constexpr uint32_t kSounds = 0x13C + kGroups * 19;
constexpr Limit kLimits[] = {
#define VOICE_GROUPS(va, was) {va, 1, was, kGroups + (was) - 0x36},
#define VOICE_BANKS(va, was) {va, 1, was, kBanks + (was) - 0x43},
#define VOICE_SOUNDS(va, was) {va, 4, was, kSounds + (was) - 0x53E},
#include "game/slot42_voice.inc"
#undef VOICE_GROUPS
#undef VOICE_BANKS
#undef VOICE_SOUNDS
};
static_assert(kBanks < 0x80 && kSounds < 0x3FFF);  // signed bytes; the 14 bits of a playing sound
const Hook kLoadHook = {"LOADBANK", 0x59C9C0, 5, "\x53\x8B\x5C\x24\x08", reinterpret_cast<void*>(Hook_LOADBANK)};
const Hook kHitHook = {"HITBANK", 0x59CBCE, 5, "\x83\xC0\x0D\x8B\xEA", reinterpret_cast<void*>(Hook_HITBANK)};

// Operands with the number of voices, or that - 1; voice_bank.cpp may have raised them before. The fourth, in
// FUN_0059f2d0, stays: it guards the numbers between the voice file's last and the first of an added officer.
struct Bound {
  uint32_t va, was;
};
constexpr Bound kBounds[] = {{0x59F386, 0xFAF}, {0x59F35B, 0xFB0}, {0x59ECA9, 0xFB0}};
constexpr uint32_t kBankBound = 0x59F2DA;

// Null, or what is wrong with the file.
const char* ReadVoiceFile(const std::wstring& path, int guest) {
  Voice& v = g_voices[guest];
  std::ifstream in(path, std::ios::binary | std::ios::ate);
  if (!in) return "cannot be read";
  const uint64_t size = static_cast<uint64_t>(in.tellg());
  struct Head {
    char magic[8];
    uint32_t version, header;
    Range bank[2];
    uint32_t clips;
    Range clip[kClips];
    uint32_t line[kLines];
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
  if (guest == 0) g_hits = places == kHitPlace + kHits;
  v.header.resize(h.header);
  in.seekg(0);
  if (!in.read(v.header.data(), h.header)) return "is damaged";
  v.header.back() = 0;
  for (size_t i = 0; i < kLines; ++i) {
    if (h.line[i] < sizeof(h) || h.line[i] >= h.header) return "is damaged";
    v.line[i] = v.header.data() + h.line[i];
  }
  std::copy(std::begin(h.bank), std::end(h.bank), v.bank);
  std::copy(std::begin(h.clip), std::end(h.clip), v.clip);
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

// The longer cue table, for Meng Huo or for a set.
bool InstallCues() {
  static bool done = false;
  if (done) return true;
  if (!hooks::Matches(kHitHook.va, reinterpret_cast<const uint8_t*>(kHitHook.bytes), kHitHook.len)) return false;
  for (const CueEdit& e : kCueEdits)
    if (*reinterpret_cast<const uint32_t*>(static_cast<uintptr_t>(e.va)) != e.was) return false;
  std::copy_n(reinterpret_cast<const int32_t*>(static_cast<uintptr_t>(kCueTable)), kStockCues, g_cues);
  std::fill(g_cues + kStockCues, g_cues + kCues, kNoSound);
  bool ok = WriteHook(kHitHook);  // first the sounds, then the tables, then the limits
  for (const CueEdit& e : kCueEdits) ok &= hooks::WriteValue(e.va, e.now);
  return done = ok;
}

bool InstallHits() {
  if (!InstallCues()) return false;
  for (uint32_t n = 2; n < kHits; ++n) g_cues[n == 10 ? 0x101 : kStockCues + n] = kHitSound + n;
  return true;
}

bool Same(const Hook& h) { return hooks::Matches(h.va, reinterpret_cast<const uint8_t*>(h.bytes), h.len); }

// Fills what the hooks read, from the files that are there. The place of the files is known once the archive is open.
bool PlaceFiles() {
  uint32_t offset[kMaxGuests] = {}, first = 0xFFFFFFFF, end = 0;
  for (int g = 0; g < kMaxGuests; ++g) {
    uint32_t size = 0;
    if (!g_voices[g].ready) continue;
    if (!VirtualFileRange(g_voices[g].file, &offset[g], &size)) return false;
    first = (std::min)(first, offset[g]);
    end = (std::max)(end, offset[g] + size);
  }
  uint32_t set_at = 0, set_size = 0;
  if (g_set.file >= 0 && VirtualFileRange(g_set.file, &set_at, &set_size))
    first = (std::min)(first, set_at), end = (std::max)(end, set_at + set_size);
  if (first >= end) return true;  // no file at all
  if (end - first > 0x7FFFFFFF) return false;
  for (int g = 0; g < kMaxGuests; ++g) {
    const Voice& v = g_voices[g];
    if (!v.ready) continue;
    const auto placed = [&](Range r) { return Range{r.offset + offset[g] - first, r.size}; };
    std::transform(std::begin(v.bank), std::end(v.bank), g_banks[13 + VoiceGroupOf(g) - kFirstBank], placed);
    std::transform(std::begin(v.clip), std::end(v.clip), g_clips + g * kClips, placed);
  }
  if (set_size)
    for (int i = 0; i < 2; ++i) g_banks[0][i] = {g_set.bank[i].offset + set_at - first, g_set.bank[i].size};
  auto* e = reinterpret_cast<uint32_t*>(addr::LinkArchive + addr::LinkTableOffset) + 5 * kEntry;
  e[0] = end - first, e[1] = first, e[2] = 0, e[3] = 0;
  return true;
}

}  // namespace

bool InstallSlot42Voice(uint32_t guests) {
  bool any = false, others = false, wide = false;
  for (int g = 0; g < kGuests; ++g) {
    if (!(guests >> g & 1)) continue;
    const GuestInfo& who = kGuestTable[g];
    const bool own = who.moves & kMovesOwnVoice;
    Voice& v = g_voices[g];
    // The player's voice language first, the other one when that file is not there or not good.
    const bool japanese = config::Get().voice_language == 1;
    for (const wchar_t* name : {japanese ? L"voice_jp.bin" : L"voice.bin", japanese ? L"voice.bin" : L"voice_jp.bin"}) {
      const std::wstring path = config::GameDir() + L"mods\\guests\\" + who.folder + L"\\" + name;
      if (GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) continue;
      const char* why = ReadVoiceFile(path, g);
      if (!why && (v.file = RegisterVirtualFile(path)) < 0) why = "cannot be used";
      v.ready = !why;
      if (why) LOG("%s: %ls %s", who.key, name, why);
      if (v.ready) LOG("%s: %s voice, %ls", who.key, name[5] == L'_' ? "Japanese" : "English", name);
      if (v.ready) break;
    }
    v.active = v.ready || (g > 0 && own);
    if (!v.ready) LOG("%s: no voice.bin or voice_jp.bin - %s", who.key, v.active ? "silent" : "using the stand-in's voice");
    if (!v.active) continue;
    any = true, others |= g > 0, wide |= g > 1;
  }
  if (!any) return false;

  uint32_t bad = 0;
  for (const Hook& h : kHooks)
    if (!Same(h)) bad = h.va;
  for (const ByteEdit& b : kBytes)
    if (!hooks::Matches(b.va, &b.was, 1)) bad = b.va;
  if (others && !Same(kLoadHook)) bad = kLoadHook.va;
  if (wide)
    for (const Limit& l : kLimits)
      if (!hooks::Matches(l.va, reinterpret_cast<const uint8_t*>(&l.was), l.size)) bad = l.va;
  const uint32_t last = *reinterpret_cast<const uint32_t*>(static_cast<uintptr_t>(kBankBound));
  if (last < 0xFAF || last >= kFirstId) bad = kBankBound;
  for (const Bound& b : kBounds)
    if (*reinterpret_cast<const uint32_t*>(static_cast<uintptr_t>(b.va)) != b.was + (last - 0xFAF)) bad = b.va;
  if (bad) {
    LOG("slot42: 0x%08X does not match - the added officers use their stand-ins' voices", static_cast<unsigned>(bad));
    return false;
  }

  // From group 54 on nothing is in the game's own sound file: a bank that no officer has must not be looked for there.
  std::fill(g_silent + (13 + 54 - kFirstBank), std::end(g_silent), uint8_t{1});
  static const char* no_line[kLines];
  std::fill(std::begin(no_line), std::end(no_line), "...@99999");  // a number behind all voices: silent
  for (int g = 0; g < kGuests; ++g) {
    const Voice& v = g_voices[g];
    if (!v.active) continue;
    const int group = VoiceGroupOf(g);
    g_first[group] = kFirstId + g * kClips;
    g_lines[group] = v.ready ? v.line : no_line;
    g_block4[group] = {0, 14, g_lines[group] + 30};
    g_block5[group] = {0, 7, g_lines[group] + 44};
    g_silent[13 + group - kFirstBank] = !v.ready;
  }
  bool ok = true;
  for (const Hook& h : kHooks) ok &= WriteHook(h);
  if (others) ok &= WriteHook(kLoadHook);
  // The four bytes end the range of the soldiers' groups: at 52 for Meng Huo alone, else at 51.
  for (const ByteEdit& b : kBytes) ok &= hooks::WriteValue(b.va, static_cast<uint8_t>(b.now - others));
  if (wide)
    for (const Limit& l : kLimits)
      ok &= l.size == 1 ? hooks::WriteValue(l.va, static_cast<uint8_t>(l.now)) : hooks::WriteValue(l.va, l.now);
  const uint32_t ids = kFirstId + (others ? kClipEnd : kClips);
  for (const Bound& b : kBounds) ok &= hooks::WriteValue(b.va, ids + b.was - 0xFB0);
  if (!ok) {
    LOG("slot42: a write FAILED - the added officers use their stand-ins' voices");
    return false;
  }
  g_installed = true, g_others = others;
  g_hits &= g_voices[0].ready;
  if (g_hits && !InstallHits()) {
    g_hits = false;
    LOG("menghuo: the sound cues do not match - some of his hits stay silent");
  }
  for (int g = 0; g < kGuests; ++g)
    if (g_voices[g].ready)
      LOG("%s: his voice is ready (group %d, voices %u-%u%s)", kGuestTable[g].key, VoiceGroupOf(g), kFirstId + g * kClips,
          kFirstId + g * kClips + kClips - 1, g ? "" : g_hits ? ", hit sounds ready" : ", hit sounds missing");
  return true;
}

// Null, or what is wrong with the file.
static const char* ReadSetSounds(const std::wstring& path) {
  std::ifstream in(path, std::ios::binary | std::ios::ate);
  if (!in) return "cannot be read";
  const uint64_t size = static_cast<uint64_t>(in.tellg());
  struct Head {
    char magic[8];
    uint32_t version, header;
    Range bank[2];
  } h;
  in.seekg(0);
  if (!in.read(reinterpret_cast<char*>(&h), sizeof(h)) || std::memcmp(h.magic, "DW6SOUND", 8)) return "is not a sound file";
  if (h.version != 1 || h.header != sizeof(h)) return "has another version";
  for (const Range& r : h.bank)
    if (r.offset < h.header || !r.size || static_cast<uint64_t>(r.offset) + r.size > size) return "is damaged";
  // _HBW: "_HBW0000", its size, two halfwords (0, places), the size of the sounds, then where each place starts
  std::vector<uint32_t> bank(h.bank[0].size / 4);
  in.seekg(h.bank[0].offset);
  if (bank.size() < 5 || !in.read(reinterpret_cast<char*>(bank.data()), bank.size() * 4) || std::memcmp(bank.data(), "_HBW0000", 8) ||
      bank[3] >> 16 > bank.size() - 5)
    return "is damaged";
  const uint32_t places = bank[3] >> 16;
  bool any = false;
  for (size_t i = 0; i < std::size(kSetPlaces); ++i) any |= g_set.cue[i] = kSetPlaces[i] < places && bank[5 + kSetPlaces[i]];
  if (!any) return "has no sounds";
  g_set.bank[0] = h.bank[0], g_set.bank[1] = h.bank[1];
  return nullptr;
}

bool InstallSetSounds(const char* who, const std::wstring& path) {
  const char* why = g_set.file >= 0 ? "is the second one, and only one can be used" : ReadSetSounds(path);
  if (!why && !g_installed)  // the four hooks that load a bank, else already there
    for (int i = 0; i < 4; ++i)
      if (!Same(kHooks[i])) why = "cannot be used (another exe)";
  if (!why && !InstallCues()) why = "cannot be used (another exe)";
  if (!why && !g_installed) {
    for (int i = 0; i < 4; ++i)
      if (!WriteHook(kHooks[i])) why = "cannot be used (a write failed)";
  }
  if (!why && (g_set.file = RegisterVirtualFile(path)) < 0) why = "cannot be used";
  if (why) {
    LOG("movesets: sounds.bin of %s %s - no sounds of its own", who, why);
    return false;
  }
  for (size_t i = 0; i < std::size(kSetPlaces); ++i)
    if (g_set.cue[i]) g_cues[kSetCue + i] = kHitSound + kSetPlaces[i];
  OnArchiveOpened([] {
    if (!PlaceFiles()) LOG("movesets: sounds.bin is not available");
  });
  LOG("movesets: %s has the sounds of its attacks", who);
  return true;
}

bool VoiceBankSource(int bank, int which, uint32_t* offset, uint32_t* size) {
  if (bank < kFirstBank || bank >= kBanks || !g_banks[bank - kFirstBank][which].size) return false;
  *offset = g_banks[bank - kFirstBank][which].offset, *size = g_banks[bank - kFirstBank][which].size;
  return true;
}

int32_t Slot42VoiceGroup(int guest, int32_t (*units)[18], int count, int32_t stand_in) {
  if (!g_installed || !g_voices[guest].active) return stand_in;
  // Three unused unit types have the groups 52 and 53. They move to one that is still never loaded.
  const int from = g_others ? 52 : 53;
  for (int i = kStockOfficers + kMaxGuests; i < count; ++i)
    if (units[i][2] == from || units[i][2] == 53) units[i][2] = from - 1;
  if (!PlaceFiles()) {
    LOG("%s: the voice file is not available - using his stand-in's voice", kGuestTable[guest].key);
    return stand_in;
  }
  return VoiceGroupOf(guest);
}

}  // namespace dw6::game
