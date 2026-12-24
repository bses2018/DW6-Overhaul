// Meng Huo in the 42nd officer slot (docs/re/character_import.md section 11, stage B).
//
// Officer 41, model 73, motion set 65, costume textures 200/201, weapon rows 144-146 and weapon model 147 (the
// "Soldier Rapier", which no unit of the game carries). The engine's own tables end before those numbers, so
// this file extends them, and teaches the places that ask "is this an officer?" by model number about 73.
//
// His files are the player's own, converted from the Empires disc: mods\guests\menghuo\*. The archive has no
// free numbers, but seven entries that hold an empty dummy file; six of them become his.
//
// His pictures (tools/ps3/menghuo_art.py) are in free cells of the shared interface sheets, and his menu pack
// is chara41.lzp; without that file he shows Xu Zhu's pictures. His voice: slot42_voice.cpp.
//
// Approach, numbers and most addresses: SM5MOD (MIT, THIRD_PARTY_NOTICES.md).

#include "game/slot42_content.h"

#include <windows.h>

#include <algorithm>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/slot42.h"
#include "game/slot42_voice.h"

namespace dw6::game {
namespace {

constexpr int kOfficer = 41, kModel = 73, kMotion = 65, kTexture = 200, kStandIn = 17;  // 17 = Xu Zhu
constexpr int kYiJi = 331;  // stock unit 41 moves to this empty row

bool g_on = false;

// ---- files ------------------------------------------------------------------
struct LinkEntry {
  uint32_t size, offset, zsize, chunk_table, loaded_size;
};
static_assert(sizeof(LinkEntry) == 0x14);

enum File { kBody, kTexA, kTexB, kMoves, kPreview, kUiPack, kFiles };
struct FileSlot {
  const wchar_t* name;
  uint32_t entry;     // a dummy.dat entry
  uint32_t stand_in;  // Xu Zhu's own, should his file be unusable
  int id;             // RegisterVirtualFile
  bool bound;
} g_files[kFiles] = {
    {L"body.g1m", 0x3D8, 0x3A6 + kStandIn, -1, false},     {L"costume_a.g1t", 0x46A, 0x3EE + 2 * kStandIn, -1, false},
    {L"costume_b.g1t", 0x46B, 0x3EF + 2 * kStandIn, -1, false}, {L"moves.bin", 0x46C, 0x4A7 + kStandIn, -1, false},
    {L"preview.bin2", 0x46D, 0x4E8 + kStandIn, -1, false}, {L"chara41.lzp", 0x46E, 0x72 + kStandIn, -1, false},
};
constexpr const wchar_t* kSkillFile = L"skill.bin";
constexpr uint32_t kSkillTreeSize = 42 * 49 * 8;  // mods\ui\skill_tree.bin
bool g_art = false;  // chara41.lzp is there, and with it the interface sheets that have his cells

// The archive entry to load for one of his files. The file ranges are known once the archive has been opened,
// which is always before the first model is loaded.
uint32_t __cdecl EntryFor(int which) {
  FileSlot& f = g_files[which];
  if (!f.bound) {
    uint32_t offset = 0, size = 0;
    if (!VirtualFileRange(f.id, &offset, &size)) {
      LOG("menghuo: %ls is not available - using Xu Zhu's", f.name);
      return f.stand_in;
    }
    auto* e = reinterpret_cast<LinkEntry*>(addr::LinkArchive + addr::LinkTableOffset) + f.entry;
    e->size = size;
    e->offset = offset;
    e->zsize = 0;
    e->chunk_table = 0;
    f.bound = true;
  }
  return f.entry;
}

// ---- extended tables ----------------------------------------------------------
uint16_t kStats[42][4];          // attack, defence, life, musou
const char* kWeaponNames[256];
float kHeights[74];
uint32_t kMotionBase[66];
uint16_t kPortrait[42][8];
float kPortraitX[42];
uint32_t kSkills[49];  // the skill on each node of his tree

// Row 41 of unittype.bin. Fields: name, kingdom, voice group, model, motion set, weapon group, attack, defence,
// life, musou, then the AI and speed values; numbers from the PSP Special, as SM5MOD has them.
constexpr int32_t kUnitRow[18] = {kOfficer, 3,   kStandIn, kModel, kMotion, 48, 296, 290, 300,
                                  240,      155, 130,      90,     1,       15, 4,   6,   0};

constexpr uintptr_t kUnitTable = 0x0076AC28;  // int32[467][18], filled by FUN_00423f10

void __cdecl FixUnitTable() {
  auto* row = reinterpret_cast<int32_t(*)[18]>(kUnitTable);
  if (!g_on) {  // InstallYiJiName: only the name
    row[kOfficer][0] = kYiJi;
    return;
  }
  if (row[kOfficer][0] == kOfficer && row[kOfficer][3] == kModel) return;
  std::memcpy(row[kYiJi], row[kOfficer], sizeof(kUnitRow));
  row[kYiJi][0] = kYiJi;  // his name moves with him
  std::memcpy(row[kOfficer], kUnitRow, sizeof(kUnitRow));
  row[kOfficer][2] = Slot42VoiceGroup(row, 467, kStandIn);
  LOG("menghuo: unit types ready (41 Meng Huo, 331 Yi Ji, voice group %d)", row[kOfficer][2]);
}

// ---- hooks ----------------------------------------------------------------------
// Every "inline" hook is a call written over whole instructions; it repeats them for everyone else. The
// functions here follow the registers of the code around them, not a C convention.
#define NAKED __declspec(naked) void

NAKED Hook_BODY() {  // lea esi,[ebp+0x3A6]: model number -> archive entry
  __asm {
    lea esi, [ebp + 0x3A6]
    cmp ebp, 73
    jne done
    pushad
    push kBody
    call EntryFor
    add esp, 4
    mov [esp + 4], eax  // pushad's ESI
    popad
  done:
    ret
  }
}
NAKED Hook_TEX() {  // lea esi,[ebp+0x3EE]
  __asm {
    lea esi, [ebp + 0x3EE]
    cmp ebp, 200
    jl done
    cmp ebp, 201
    jg done
    pushad
    lea eax, [ebp - 199]  // kTexA = 1, kTexB = 2
    push eax
    call EntryFor
    add esp, 4
    mov [esp + 4], eax
    popad
  done:
    ret
  }
}
NAKED Hook_MOTION() {  // lea esi,[ebp+0x4A7]
  __asm {
    lea esi, [ebp + 0x4A7]
    cmp ebp, 65
    jne done
    pushad
    push kMoves
    call EntryFor
    add esp, 4
    mov [esp + 4], eax
    popad
  done:
    ret
  }
}
NAKED Hook_PREVIEW() {  // lea esi,[ebp+0x4E8]
  __asm {
    lea esi, [ebp + 0x4E8]
    cmp ebp, 65
    jne done
    pushad
    push kPreview
    call EntryFor
    add esp, 4
    mov [esp + 4], eax
    popad
  done:
    ret
  }
}

void* g_orig_maptex = nullptr;
NAKED Hook_MAPTEX() {  // FUN_004ef840: ECX = model, EDX = costume -> EAX = texture number
  __asm {
    cmp ecx, 73
    jne stock
    mov eax, edx
    and eax, 1
    add eax, 200
    ret
  stock:
    jmp dword ptr [g_orig_maptex]
  }
}
NAKED Hook_TEXFLAGS() {  // add ebx,1; cmp ebx,0xA1 (then jle: next): textures 0-161, then his two
  __asm {
    add ebx, 1
    cmp ebx, 162
    jne test_end
    mov ebx, 200
  test_end:
    cmp ebx, 201
    ret
  }
}
NAKED Hook_WEAPONLOD() {  // shr eax,31; xor ecx,ecx; add eax,edx: weapon / 3, compared with the players' models
  __asm {
    shr eax, 31
    xor ecx, ecx
    add eax, edx
    cmp eax, 48
    jne done
    mov eax, 73
  done:
    ret
  }
}

// The two functions that copy the players' officer numbers into the model and motion banks (EDI = bank).
void* g_orig_copymodel = nullptr;
void* g_orig_copymotion = nullptr;
NAKED Hook_COPYMODEL() {
  __asm {
    call dword ptr [g_orig_copymodel]
    cmp byte ptr [edi + 0x10], 41
    jne second
    mov byte ptr [edi + 0x10], 73
  second:
    cmp byte ptr [edi + 0x11], 41
    jne done
    mov byte ptr [edi + 0x11], 73
  done:
    ret
  }
}
NAKED Hook_COPYMOTION() {
  __asm {
    call dword ptr [g_orig_copymotion]
    cmp byte ptr [edi + 0x45], 41
    jne second
    mov byte ptr [edi + 0x45], 65
  second:
    cmp byte ptr [edi + 0x46], 41
    jne done
    mov byte ptr [edi + 0x46], 65
  done:
    ret
  }
}

uintptr_t g_hero_both = 0x4F0375, g_hero_66 = 0x4F03B0, g_hero_no = 0x4F03B9;
NAKED Hook_STAGEHERO() {  // jump: cmp esi,0x42; jne. Model 73 takes the officers' way (both costumes)
  __asm {
    cmp esi, 73
    je both
    cmp esi, 0x42
    je is66
    jmp dword ptr [g_hero_no]
  both:
    jmp dword ptr [g_hero_both]
  is66:
    jmp dword ptr [g_hero_66]
  }
}
uintptr_t g_costume_yes = 0x4FD98E, g_costume_no = 0x4FDA0C;
NAKED Hook_COSTUME() {  // jump: cmp edi,0x28; mov edx,[esp+0x34]; ja. The same for picking the costume
  __asm {
    mov edx, [esp + 0x34]
    cmp edi, 0x28
    jbe officer
    cmp edi, 73
    je officer
    jmp dword ptr [g_costume_no]
  officer:
    jmp dword ptr [g_costume_yes]
  }
}
NAKED Hook_UNITMODEL() {  // mov ebx,[ecx+eax+0x8C]: a player's officer number, used as the model
  __asm {
    mov ebx, [ecx + eax + 0x8C]
    cmp ebx, 41
    jne done
    mov ebx, 73
  done:
    ret
  }
}
uintptr_t g_ensure_motion = 0x4EF1C0;
NAKED Hook_UNITMOTION() {  // call FUN_004ef1c0(bank, EBX = that model) for the motion set
  __asm {
    cmp dword ptr [esp + 8], 73
    jne go
    mov dword ptr [esp + 8], 65
  go:
    jmp dword ptr [g_ensure_motion]
  }
}
NAKED Hook_GENERIC() {  // mov edx,[esp+0xC]; mov ecx,[edi+edx*4+4]: riding, swimming, ladders by motion set
  __asm {
    mov edx, [esp + 0x10]
    cmp edx, 65
    jne go
    mov edx, 17
  go:
    mov ecx, [edi + edx * 4 + 4]
    ret
  }
}
NAKED Hook_SORTKEY() {  // mov edi,72; sub edi,ebx (EBX = model): 73 would sort as -1
  __asm {
    cmp ebx, 73
    je his
    mov edi, 72
    sub edi, ebx
    ret
  his:
    mov edi, 73  // 73-95 are free: the weapons start at 96 now
    ret
  }
}

// "Officer model?" tests: flags must read as equal for 73.
#define GATE(name, reg)              \
  NAKED name() {                     \
    __asm movzx eax, byte ptr [reg + 0x0A] \
    __asm cmp eax, 73                \
    __asm je done                    \
    __asm cmp eax, 0x2E              \
    __asm done:                      \
    __asm ret                        \
  }
GATE(Gate_ESI, esi)
GATE(Gate_ECX, ecx)
GATE(Gate_EBX, ebx)
NAKED Hook_GATE1() {  // the same with xorps xmm0,xmm0 in between
  __asm {
    movzx eax, byte ptr [esi + 0x0A]
    xorps xmm0, xmm0
    cmp eax, 73
    je done
    cmp eax, 0x2E
  done:
    ret
  }
}
NAKED Hook_KILLCAM() {  // the slow-motion shot of a beaten officer, by model
  __asm {
    movzx eax, byte ptr [ebp + 0x0A]
    cmp eax, 73
    je done
    cmp eax, 0x28
  done:
    ret
  }
}
NAKED Hook_HORSE() {  // cmp eax,0x2F; jle +9; cmp eax,0x3B (then jne): motion sets that ride
  __asm {
    cmp eax, 0x2F
    jle yes
    cmp eax, 0x3B
    je yes
    cmp eax, 65
    ret
  yes:
    cmp eax, eax
    ret
  }
}
NAKED Hook_MOTIONMEM() {  // cmp edx,0x28; mov edx,[ecx+4]; setbe [esp+0xB]: officer motion sets
  __asm {
    cmp edx, 65
    je yes
    cmp edx, 0x28
  yes:
    mov edx, [ecx + 4]
    setbe byte ptr [esp + 0x0F]
    ret
  }
}
NAKED Hook_STARTWEAPON() {  // lea ecx,[edi+edi*2]; cmp ecx,esi: a fresh record's weapon
  __asm {
    lea ecx, [edi + edi * 2]
    cmp edi, 41
    jne go
    mov ecx, 144
  go:
    cmp ecx, esi
    ret
  }
}
uintptr_t g_load_units = 0x423F10;
NAKED Hook_UNITTABLE() {  // call FUN_00423f10 (loads unittype.bin)
  __asm {
    call dword ptr [g_load_units]
    pushad
    call FixUnitTable
    popad
    ret
  }
}
uintptr_t g_load_ui_pack = 0x572D30;
NAKED Hook_UIPACK() {  // call FUN_00572d30(0x72 + officer): his would be 0x9B, another file
  __asm {
    cmp dword ptr [esp + 4], 0x9B
    jne go
    pushad
    push kUiPack
    call EntryFor
    add esp, 4
    mov [esp + 0x24], eax  // the argument, above pushad's registers and the return address
    popad
  go:
    jmp dword ptr [g_load_ui_pack]
  }
}
void* g_orig_skillrow = nullptr;
NAKED Hook_SKILLROW() {  // FUN_00423c10(officer) -> the skills of his tree; the table has 41 rows
  __asm {
    cmp dword ptr [esp + 4], 41
    jne go
    mov eax, offset kSkills
    ret
  go:
    jmp dword ptr [g_orig_skillrow]
  }
}

// ---- pictures --------------------------------------------------------------------
// station_e.lzp: his cells are 61 (icon and dialogue face), 42 (select strip) and 41 (name plate; no hook).
NAKED Hook_STRIP() {  // mov eax,[edi+eax*4+0x7C0]: officer -> cell; 41 is the highlight ring
  __asm {
    mov eax, [edi + eax * 4 + 0x7C0]
    cmp eax, 41
    jne done
    mov eax, 42
  done:
    ret
  }
}
// EAX = officer or model number. Two callers of each pass model numbers, where 41 is somebody else. The end
// repeats the start of the stock function and joins it behind its own test of the number.
void* g_orig_icon = nullptr;
uintptr_t g_icon_draw = 0x570DBB;
NAKED Hook_ICON() {  // FUN_00570d90: the diamond icon
  __asm {
    cmp byte ptr [g_art], 0
    je stock
    cmp eax, 73
    je his
    cmp eax, 41
    jne stock
    cmp dword ptr [esp], 0x557527  // battle display
    je stock
    cmp dword ptr [esp], 0x5EC125  // officer panel
    je stock
  his:
    push ebp
    mov ebp, esp
    and esp, -8
    sub esp, 8
    push ebx
    mov ebx, [ebp + 0x0C]
    push esi
    mov esi, ecx
    mov eax, 61
    jmp dword ptr [g_icon_draw]
  stock:
    jmp dword ptr [g_orig_icon]
  }
}
void* g_orig_face = nullptr;
uintptr_t g_face_draw = 0x570E61;
NAKED Hook_FACE() {  // FUN_00570e40: the face beside a message
  __asm {
    cmp byte ptr [g_art], 0
    je stock
    cmp eax, 73
    je his
    cmp eax, 41
    jne stock
    cmp dword ptr [esp], 0x56ADF6
    je stock
    cmp dword ptr [esp], 0x56B067
    je stock
  his:
    push ebp
    mov ebp, esp
    and esp, -8
    sub esp, 8
    push ebx
    mov ebx, [ebp + 0x0C]
    push esi
    mov esi, ecx
    mov eax, 61
    jmp dword ptr [g_face_draw]
  stock:
    jmp dword ptr [g_orig_face]
  }
}

void (*const Hook_GATE2)() = Gate_ESI;
void (*const Hook_GATE3)() = Gate_ESI;
void (*const Hook_GATE4)() = Gate_ESI;
void (*const Hook_GATE5)() = Gate_ESI;
void (*const Hook_GATE6)() = Gate_ESI;
void (*const Hook_GATE7)() = Gate_ECX;
void (*const Hook_GATE8)() = Gate_ECX;
void (*const Hook_GATE9)() = Gate_EBX;
void (*const Hook_UIPACK1)() = Hook_UIPACK;
void (*const Hook_UIPACK2)() = Hook_UIPACK;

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
#include "game/slot42_content.inc"
#undef HOOK
};
#define FUNC(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Hook kFuncs[] = {
#include "game/slot42_content.inc"
};
#undef FUNC
void** const kFuncOriginals[] = {&g_orig_maptex, &g_orig_copymodel, &g_orig_copymotion,
                                  &g_orig_skillrow, &g_orig_icon, &g_orig_face};
static_assert(std::size(kFuncs) == std::size(kFuncOriginals));

struct ByteEdit {
  uint32_t va;  // of the byte itself
  uint8_t was, now;
};
constexpr ByteEdit kBytes[] = {
#define BYTE_EDIT(va, off, was, now) {(va) + (off), was, now},
#include "game/slot42_content.inc"
#undef BYTE_EDIT
};
struct TableRef {
  const void* table;
  uint32_t va, was, delta;  // operand address, stock value, offset into the table
};
const TableRef kTables[] = {
#define TABLE_REF(table, va, was, delta) {table, va, was, delta},
#include "game/slot42_content.inc"
#undef TABLE_REF
};

constexpr uint32_t kNoName = 0x0071E1FB;          // ""
constexpr uintptr_t kNames = 0x0074F3C8;          // char*[394], by unit type name
constexpr uint32_t kYiJiName = 0x0071E040;        // "Yi Ji"
constexpr uintptr_t kKingdomCell = 0x00716A2C + 3 * 13 + 5;  // the first empty one of "Other"

void FillTables() {
  std::memcpy(kStats, reinterpret_cast<const void*>(0x0070EA20), 41 * sizeof(kStats[0]));
  for (int i = 0; i < 4; ++i) kStats[kOfficer][i] = static_cast<uint16_t>(kUnitRow[6 + i]);
  // After InstallPs2WeaponNames, which writes to the stock table.
  std::memcpy(kWeaponNames, reinterpret_cast<const void*>(0x00750558), 123 * sizeof(kWeaponNames[0]));
  for (size_t i = 123; i < std::size(kWeaponNames); ++i) kWeaponNames[i] = reinterpret_cast<const char*>(kNoName);
  kWeaponNames[144] = kWeaponNames[145] = kWeaponNames[146] = "Stone Pillar";
  std::memcpy(kHeights, reinterpret_cast<const void*>(0x00756288), 72 * sizeof(kHeights[0]));
  kHeights[72] = kHeights[kModel] = 117.645f;
  std::memcpy(kMotionBase, reinterpret_cast<const void*>(0x00756710), 65 * sizeof(kMotionBase[0]));
  kMotionBase[kMotion] = kModel;
  std::memcpy(kPortrait, reinterpret_cast<const void*>(0x00711CB8), 41 * sizeof(kPortrait[0]));
  // charasel_e.lzp: texture, id, x, y, width, height, sheet size; the sheet's last place is his
  static const uint16_t kHis[8] = {8, 43, 1360, 512, 680, 512, 2048, 1024};
  std::memcpy(kPortrait[kOfficer], g_art ? kHis : kPortrait[kStandIn], sizeof(kHis));
  std::memcpy(kPortraitX, reinterpret_cast<const void*>(0x00711F48), 41 * sizeof(kPortraitX[0]));
  kPortraitX[kOfficer] = g_art ? 0.477f : 0.5f;
}

bool Matches(uint32_t va, const void* bytes, size_t n) {
  if (hooks::Matches(va, static_cast<const uint8_t*>(bytes), n)) return true;
  LOG("menghuo: 0x%08X does not match", static_cast<unsigned>(va));
  return false;
}

bool WriteHook(const Hook& h) {
  uint8_t code[16];
  std::memset(code, 0x90, sizeof(code));
  const bool jump = h.fn == reinterpret_cast<void*>(Hook_STAGEHERO) || h.fn == reinterpret_cast<void*>(Hook_COSTUME);
  code[0] = jump ? 0xE9 : 0xE8;
  const uint32_t rel = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(h.fn)) - (h.va + 5);
  std::memcpy(code + 1, &rel, 4);
  return hooks::WriteMemory(reinterpret_cast<void*>(static_cast<uintptr_t>(h.va)), code, h.len);
}

bool Exists(const std::wstring& path) { return GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES; }

// The 42-row tree file replaces the stock one like any loose file; here only its size is looked at, because the
// game would read past the end of a 41-row file for him.
bool LoadSkills(const std::wstring& tree, const std::wstring& skills) {
  WIN32_FILE_ATTRIBUTE_DATA info;
  if (!GetFileAttributesExW(tree.c_str(), GetFileExInfoStandard, &info) || info.nFileSizeLow != kSkillTreeSize)
    return false;
  std::ifstream in(skills, std::ios::binary);
  uint8_t row[std::size(kSkills)];
  if (!in.read(reinterpret_cast<char*>(row), sizeof(row))) return false;
  std::copy(std::begin(row), std::end(row), kSkills);
  return true;
}

}  // namespace

bool Slot42ContentActive() { return g_on; }

bool InstallSlot42Content() {
  const std::wstring mods = config::GameDir() + L"mods\\", dir = mods + L"guests\\menghuo\\";
  bool ok = Exists(mods + L"action\\weapon\\model\\W147_SoldierRapier0.g1m");
  for (int i = 0; i < kUiPack; ++i) ok &= Exists(dir + g_files[i].name);
  g_art = Exists(dir + g_files[kUiPack].name);
  if (!ok) {
    LOG("menghuo: his files are not installed (mods\\guests\\menghuo, W147_SoldierRapier0) - slot 41 stays locked");
    return false;
  }
  if (!LoadSkills(mods + L"ui\\skill_tree.bin", dir + kSkillFile)) {
    LOG("menghuo: his skill tree is not installed (ui\\skill_tree.bin, skill.bin) - slot 41 stays locked");
    return false;
  }
  if (!g_art) LOG("menghuo: chara41.lzp is not installed - using Xu Zhu's pictures");
  for (const Hook& h : kHooks) ok &= Matches(h.va, h.bytes, h.len);
  for (const Hook& h : kFuncs) ok &= Matches(h.va, h.bytes, h.len);
  for (const ByteEdit& b : kBytes) ok &= Matches(b.va, &b.was, 1);
  for (const TableRef& t : kTables) ok &= Matches(t.va, &t.was, 4);
  ok &= Matches(kNames + 4 * kOfficer, &kYiJiName, 4) && Matches(kNames + 4 * kYiJi, &kNoName, 4);
  const uint8_t none = kOfficerCount;
  ok &= Matches(kKingdomCell, &none, 1);
  if (!ok) {
    LOG("menghuo: nothing patched - slot 41 stays locked");
    return false;
  }
  for (FileSlot& f : g_files) {
    if (&f == &g_files[kUiPack] && !g_art) continue;
    f.id = RegisterVirtualFile(dir + f.name);
    ok &= f.id >= 0;
  }
  if (!ok) return false;

  FillTables();
  // The function detours can fail (no memory near the target); nothing else has been changed at that point,
  // and without the rest they never meet model 73, motion set 65 or officer 41.
  for (size_t i = 0; i < std::size(kFuncs); ++i)
    ok &= hooks::Detour(reinterpret_cast<void*>(static_cast<uintptr_t>(kFuncs[i].va)), kFuncs[i].fn,
                        kFuncOriginals[i], kFuncs[i].name);
  if (!ok) {
    LOG("menghuo: a detour failed - slot 41 stays locked");
    return false;
  }
  for (const Hook& h : kHooks) ok &= WriteHook(h);
  for (const ByteEdit& b : kBytes) ok &= hooks::WriteValue(b.va, b.now);
  for (const TableRef& t : kTables)
    ok &= hooks::WriteValue(t.va, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(t.table)) + t.delta);
  static const char kName[] = "Meng Huo";
  ok &= hooks::WriteValue(kNames + 4 * kOfficer, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(kName)));
  ok &= hooks::WriteValue(kNames + 4 * kYiJi, kYiJiName);
  if (!ok) {
    LOG("menghuo: a write FAILED - slot 41 stays locked, restart with menghuo=0");
    return false;
  }
  hooks::WriteValue(kKingdomCell, static_cast<uint8_t>(kOfficer));  // last: this lists him
  g_on = true;
  InstallSlot42Voice();
  LOG("menghuo: officer 41 is ready (%zu hooks, %zu byte edits, %zu table references)",
      std::size(kHooks) + std::size(kFuncs), std::size(kBytes), std::size(kTables));
  return true;
}

void InstallYiJiName() {
  if (!Exists(config::GameDir() + L"mods\\guests\\menghuo\\body.g1m")) return;
  for (const Hook& h : kHooks) {
    if (h.fn != &Hook_UNITTABLE) continue;
    if (!Matches(h.va, h.bytes, h.len) || !Matches(kNames + 4 * kYiJi, &kNoName, 4)) return;
    if (WriteHook(h) && hooks::WriteValue(kNames + 4 * kYiJi, kYiJiName))
      LOG("menghuo: switched off, his files stay unused");
  }
}

// Scenario files: section 1 lists 36 unit groups of 32 dwords with unit types at dwords 12, 14, ... 30;
// section 2 is one list of 25. Checked in all stock and PS2 scenarios: 41 there is always Yi Ji.
void Slot42FixScenario(uint8_t* file) {
  if (!g_on || !file) return;
  const auto* head = reinterpret_cast<const uint32_t*>(file);
  if (head[0] != 11 || head[4] != 36 * 128 || head[6] != 100) {
    LOG("menghuo: unexpected scenario layout (%u sections) - Yi Ji not moved", head[0]);
    return;
  }
  int moved = 0;
  const auto move = [&moved](int32_t& v) {
    if (v == kOfficer) v = kYiJi, ++moved;
  };
  auto* groups = reinterpret_cast<int32_t*>(file + head[3]);
  for (int g = 0; g < 36; ++g)
    for (int f = 12; f <= 30; f += 2) move(groups[g * 32 + f]);
  auto* list = reinterpret_cast<int32_t*>(file + head[5]);
  for (int i = 0; i < 25; ++i) move(list[i]);
  if (moved) LOG("menghuo: this battle has Yi Ji (%d entries moved to unit type 331)", moved);
}

}  // namespace dw6::game
