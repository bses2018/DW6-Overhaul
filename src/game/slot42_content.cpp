// The added officers behind the game's 41 (docs/re/character_import.md, sections 11 and 12).
//
// Guest g of slot42_guests.h is officer 41 + g with model 73 + g, motion set 65 + g, costume textures 200 + 2g and
// 201 + 2g. The engine's own tables end before those numbers, so this file extends them, and teaches the places that
// ask "is this an officer?" by model or motion set about them. How far that goes follows from the guests that are
// there (g_count), so with Meng Huo alone every byte is what it was before there was a second one.
//
// The files are the player's own: mods\guests\<name>\*. The archive has no free numbers. Meng Huo uses seven entries
// that hold an empty dummy file; everyone after him has records of the archive's kind in this DLL, under a number that
// leads the loader's arithmetic to them (EntryNumber).
//
// The pictures (tools/ps3/menghuo_art.py, tools/wo3u/orochi_kit.py) are in free cells of the shared interface sheets,
// and each has his menu pack; without that file he shows his stand-in's pictures. Voices: slot42_voice.cpp.
//
// Three parts of their own: slot42_battles.h (the unit types that were there before), slot42_weapons.h, slot42_lists.h.
//
// Approach, numbers and most addresses: SM5MOD (MIT, THIRD_PARTY_NOTICES.md).

#include "game/slot42_content.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/guest_bullets.h"
#include "game/movesets.h"
#include "game/own_files.h"
#include "game/slot42.h"
#include "game/slot42_voice.h"
#include "game/weapon_kinds.h"

namespace dw6::game {
namespace {

// For the assembler below, which follows the numbers of guest 0; the others come right behind.
enum { kXiaoQiao = 39 };
enum { kOfficer0 = kStockOfficers, kModel0 = kFirstModel, kMotion0 = kFirstMotionSet, kTexture0 = kFirstTexture };

bool g_on = false;
uint32_t g_active = 0;  // a bit per guest who is there
int g_count = 0;        // the last of them, counted from 1
// The same as last numbers. Below the first one while nobody is there.
uint32_t g_last_officer = kOfficer0 - 1, g_last_model = kModel0 - 1, g_last_motion = kMotion0 - 1,
         g_last_texture = kTexture0 - 1;

// ---- files ------------------------------------------------------------------
// kWeapon: model and texture of the three ranks
enum File { kBody, kTexA, kTexB, kMoves, kPreview, kUiPack, kWeapon, kFiles = kWeapon + 6 };
struct FileInfo {
  const wchar_t* name;    // null: GuestInfo::ui_pack
  uint32_t stand_in, by;  // archive entry of officer 0's own and the step to the next officer
};
constexpr FileInfo kFileInfo[kFiles] = {
    {L"body.g1m", 0x3A6, 1}, {L"costume_a.g1t", 0x3EE, 2}, {L"costume_b.g1t", 0x3EF, 2},
    {L"moves.bin", 0x4A7, 1}, {L"preview.bin2", 0x4E8, 1}, {nullptr, 0x72, 1},
    {L"weapon.g1m"}, {L"weapon.g1t"}, {L"weapon_b.g1m"}, {L"weapon_b.g1t"}, {L"weapon_c.g1m"}, {L"weapon_c.g1t"}};
constexpr uint32_t kDummyEntries[] = {0x3D8, 0x46A, 0x46B, 0x46C, 0x46D, 0x46E};  // dummy.dat, Meng Huo's

struct FileSlot {
  int id = -1;  // RegisterVirtualFile
  bool bound = false;
  LinkEntry own = {};
} g_files[kGuests][kFiles];

constexpr const wchar_t* kSkillFile = L"skill.bin";
constexpr uint32_t kSkillNodes = 49, kSkillTreeRow = kSkillNodes * 8;  // mods\ui\skill_tree.bin

// The archive entry to load for one of his files, 0 if the file is not available. The file ranges are known once
// the archive has been opened, which is always before the first model is loaded.
uint32_t EntryFor(int guest, int which) {
  FileSlot& f = g_files[guest][which];
  auto* e = guest == 0 ? ArchiveEntries() + kDummyEntries[which] : &f.own;
  if (!f.bound) {
    uint32_t offset = 0, size = 0;
    if (f.id < 0 || !VirtualFileRange(f.id, &offset, &size)) return 0;
    e->size = size;
    e->offset = offset;
    e->zsize = 0;
    e->chunk_table = 0;
    f.bound = true;
  }
  return guest == 0 ? kDummyEntries[which] : EntryNumber(e);
}
uint32_t EntryOrStandIn(int guest, int which) {
  if (const uint32_t entry = EntryFor(guest, which)) return entry;
  LOG("%s: file %d is not available - using his stand-in's", kGuestTable[guest].key, which);
  const int lends = which == kMoves ? StockMotionSetOf(kGuestTable[guest].stand_in) : kGuestTable[guest].stand_in;
  return EntryWithoutSet(kFileInfo[which].stand_in + kFileInfo[which].by * lends);
}
uint32_t __cdecl BodyEntry(int model) { return EntryOrStandIn(model - kFirstModel, kBody); }
uint32_t __cdecl TextureEntry(int texture) {
  return EntryOrStandIn((texture - kFirstTexture) / 2, texture & 1 ? kTexB : kTexA);
}
uint32_t __cdecl MovesEntry(int motion_set) { return EntryOrStandIn(motion_set - kFirstMotionSet, kMoves); }
uint32_t __cdecl PreviewEntry(int motion_set) { return EntryOrStandIn(motion_set - kFirstMotionSet, kPreview); }
uint32_t __cdecl UiPackEntry(int pack) { return EntryOrStandIn(pack - 0x9B, kUiPack); }

// ---- extended tables ----------------------------------------------------------
constexpr int kOfficers = kStockOfficers + kMaxGuests;
uint16_t kStats[kOfficers][4];          // attack, defence, life, musou
const char* kWeaponNames[256];
float kHeights[kFirstModel + kMaxGuests];
uint32_t kMotionBase[kFirstMotionSet + kMaxGuests];
uint16_t kPortrait[kOfficers][8];
float kPortraitX[kOfficers];
uint32_t kSkills[kMaxGuests][kSkillNodes];  // the skill on each node of his tree
// Only used with a guest behind the first: the stock ones have three bytes of padding, one of them is Meng Huo's.
uint8_t kSpecialSkill[kOfficers], kIconA[kOfficers], kIconB[kOfficers], kIconC[kOfficers];
uint8_t kWeaponAttack[256];

// What the hooks look up, by guest or as noted.
uint8_t g_stand_in[kMaxGuests], g_stand_in_motion[kMaxGuests];  // his number, and his motion set
uint8_t g_icon_cell[kMaxGuests], g_face_cell[kMaxGuests];  // 0: no pictures of his own. kOwnSheet + guest: SheetFor
uint8_t g_strip_cell[kMaxGuests];
bool g_art[kMaxGuests];                 // his pictures are installed
uint32_t g_start_weapon[kMaxGuests];
uint8_t g_group_model[256 / 3 + 1];     // weapon group -> model of who carries it
const char* g_stock_names[kMaxGuests];  // of unit types 41, 42, ...

#define NAKED __declspec(naked) void
#include "game/slot42_battles.h"
#include "game/slot42_weapons.h"

void __cdecl FixUnitTable() {
  UnitRow* row = Units();
  if (!g_on) {  // InstallYiJiName: only the name
    row[kStockOfficers][0] = kYiJi;
    return;
  }
  if (row[kYiJi][0] == kYiJi) return;  // already done
  std::memcpy(g_stock_units, row[kStockOfficers], sizeof(g_stock_units));
  std::memset(g_moved, 0, sizeof(g_moved));  // the table is new, so nothing is borrowed any more
  std::memcpy(row[kYiJi], g_stock_units[0], sizeof(UnitRow));
  row[kYiJi][0] = kYiJi;  // his name moves with him
  for (int g = 0; g < g_count; ++g) {
    if (!(g_active >> g & 1)) continue;
    const GuestInfo& who = kGuestTable[g];
    int32_t* his = row[OfficerOf(g)];
    std::memcpy(his, row[who.stand_in], sizeof(UnitRow));
    his[0] = OfficerOf(g);
    his[1] = who.kingdom;
    his[3] = ModelOf(g);
    his[4] = MotionSetOf(g);
    his[5] = who.weapon_group;
    if (who.values[0]) std::copy(std::begin(who.values), std::end(who.values), his + 6);
    his[2] = Slot42VoiceGroup(g, row, kUnitTypes, who.stand_in);
    LOG("%s: unit type %d is ready (voice group %d)", who.key, OfficerOf(g), his[2]);
  }
}

// ---- hooks ----------------------------------------------------------------------
// Every "inline" hook is a call written over whole instructions; it repeats them for everyone else. The
// functions here follow the registers of the code around them, not a C convention.
NAKED Hook_BODY() {  // lea esi,[ebp+0x3A6]: model number -> archive entry
  __asm {
    lea esi, [ebp + 0x3A6]
    cmp ebp, kModel0
    jl done
    cmp ebp, [g_last_model]
    jg done
    pushad
    push ebp
    call BodyEntry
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
    cmp ebp, kTexture0
    jl done
    cmp ebp, [g_last_texture]
    jg done
    pushad
    push ebp
    call TextureEntry
    add esp, 4
    mov [esp + 4], eax  // pushad's ESI
    popad
  done:
    ret
  }
}
NAKED Hook_MOTION() {  // lea esi,[ebp+0x4A7]
  __asm {
    lea esi, [ebp + 0x4A7]
    cmp ebp, kMotion0
    jl done
    cmp ebp, [g_last_motion]
    jg done
    pushad
    push ebp
    call MovesEntry
    add esp, 4
    mov [esp + 4], eax  // pushad's ESI
    popad
  done:
    ret
  }
}
NAKED Hook_PREVIEW() {  // lea esi,[ebp+0x4E8]
  __asm {
    lea esi, [ebp + 0x4E8]
    cmp ebp, kMotion0
    jl done
    cmp ebp, [g_last_motion]
    jg done
    pushad
    push ebp
    call PreviewEntry
    add esp, 4
    mov [esp + 4], eax  // pushad's ESI
    popad
  done:
    ret
  }
}

void* g_orig_maptex = nullptr;
NAKED Hook_MAPTEX() {  // FUN_004ef840: ECX = model, EDX = costume -> EAX = texture number
  __asm {
    cmp ecx, kModel0
    jl stock
    cmp ecx, [g_last_model]
    jg stock
    mov eax, edx
    and eax, 1
    lea eax, [eax + ecx * 2 + kTexture0 - 2 * kModel0]
    ret
  stock:
    jmp dword ptr [g_orig_maptex]
  }
}
NAKED Hook_TEXFLAGS() {  // add ebx,1; cmp ebx,0xA1 (then jle: next): textures 0-161, then the guests'
  __asm {
    add ebx, 1
    cmp ebx, 162
    jne test_end
    mov ebx, kTexture0
  test_end:
    cmp ebx, [g_last_texture]
    ret
  }
}
NAKED Hook_WEAPONLOD() {  // shr eax,31; xor ecx,ecx; add eax,edx: weapon / 3, compared with the players' models
  __asm {
    shr eax, 31
    xor ecx, ecx
    add eax, edx
    cmp eax, 255 / 3
    ja done
    movzx eax, byte ptr g_group_model[eax]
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
    push eax
    movzx eax, byte ptr [edi + 0x10]
    cmp eax, kOfficer0
    jb second
    cmp eax, [g_last_officer]
    ja second
    add byte ptr [edi + 0x10], kModel0 - kOfficer0
  second:
    movzx eax, byte ptr [edi + 0x10 + 1]
    cmp eax, kOfficer0
    jb done
    cmp eax, [g_last_officer]
    ja done
    add byte ptr [edi + 0x10 + 1], kModel0 - kOfficer0
  done:
    pop eax
    ret
  }
}
NAKED Hook_COPYMOTION() {
  __asm {
    call dword ptr [g_orig_copymotion]
    push eax
    movzx eax, byte ptr [edi + 0x45]
    cmp eax, kOfficer0
    jb second
    cmp eax, [g_last_officer]
    ja second
    add byte ptr [edi + 0x45], kMotion0 - kOfficer0
  second:
    movzx eax, byte ptr [edi + 0x45 + 1]
    cmp eax, kOfficer0
    jb done
    cmp eax, [g_last_officer]
    ja done
    add byte ptr [edi + 0x45 + 1], kMotion0 - kOfficer0
  done:
    pop eax
    ret
  }
}

uintptr_t g_hero_both = 0x4F0375, g_hero_66 = 0x4F03B0, g_hero_no = 0x4F03B9;
NAKED Hook_STAGEHERO() {  // jump: cmp esi,0x42; jne. The guests take the officers' way (both costumes)
  __asm {
    cmp esi, kModel0
    jl stock
    cmp esi, [g_last_model]
    jle both
  stock:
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
    cmp edi, kModel0
    jb other
    cmp edi, [g_last_model]
    jbe officer
  other:
    jmp dword ptr [g_costume_no]
  officer:
    jmp dword ptr [g_costume_yes]
  }
}
NAKED Hook_UNITMODEL() {  // mov ebx,[ecx+eax+0x8C]: a player's officer number, used as the model
  __asm {
    mov ebx, [ecx + eax + 0x8C]
    cmp ebx, kOfficer0
    jb done
    cmp ebx, [g_last_officer]
    ja done
    add ebx, kModel0 - kOfficer0
  done:
    ret
  }
}
uintptr_t g_ensure_motion = 0x4EF1C0;
NAKED Hook_UNITMOTION() {  // call FUN_004ef1c0(bank, EBX = that model) for the motion set
  __asm {
    push eax
    mov eax, [esp + 12]
    cmp eax, kModel0
    jb go
    cmp eax, [g_last_model]
    ja go
    sub dword ptr [esp + 12], kModel0 - kMotion0
  go:
    pop eax
    jmp dword ptr [g_ensure_motion]
  }
}
NAKED Hook_GENERIC() {  // mov edx,[esp+0xC]; mov ecx,[edi+edx*4+4]: riding, swimming, ladders by motion set
  __asm {
    mov edx, [esp + 0x10]
    cmp edx, kMotion0
    jb go
    cmp edx, [g_last_motion]
    ja go
    movzx edx, byte ptr g_stand_in_motion[edx - kMotion0]
  go:
    mov ecx, [edi + edx * 4 + 4]
    ret
  }
}
NAKED Hook_SORTKEY() {  // mov edi,72; sub edi,ebx (EBX = model): 73 would sort as -1
  __asm {
    cmp ebx, kModel0
    jb stock
    cmp ebx, [g_last_model]
    jbe his
  stock:
    mov edi, 72
    sub edi, ebx
    ret
  his:
    mov edi, ebx  // 73-95 are free: the weapons start at 96 now
    ret
  }
}

// "Officer model?" tests: flags must read as equal for the guests.
#define GATE(name, reg)              \
  NAKED name() {                     \
    __asm movzx eax, byte ptr [reg + 0x0A] \
    __asm cmp eax, kModel0           \
    __asm jb stock                   \
    __asm cmp eax, [g_last_model]    \
    __asm ja stock                   \
    __asm cmp eax, eax               \
    __asm ret                        \
    __asm stock:                     \
    __asm cmp eax, 0x2E              \
    __asm ret                        \
  }
GATE(Gate_ESI, esi)
GATE(Gate_ECX, ecx)
GATE(Gate_EBX, ebx)
NAKED Hook_GATE1() {  // the same with xorps xmm0,xmm0 in between
  __asm {
    movzx eax, byte ptr [esi + 0x0A]
    xorps xmm0, xmm0
    cmp eax, kModel0
    jb stock
    cmp eax, [g_last_model]
    ja stock
    cmp eax, eax
    ret
  stock:
    cmp eax, 0x2E
    ret
  }
}
NAKED Hook_KILLCAM() {  // the slow-motion shot of a beaten officer, by model
  __asm {
    movzx eax, byte ptr [ebp + 0x0A]
    cmp eax, kModel0
    jb stock
    cmp eax, [g_last_model]
    ja stock
    cmp eax, eax
    ret
  stock:
    cmp eax, 0x28
    ret
  }
}
NAKED Hook_HORSE() {  // cmp eax,0x2F; jle +9; cmp eax,0x3B (then jne): motion sets that ride
  __asm {
    cmp eax, 0x2F
    jle yes
    cmp eax, 0x3B
    je yes
    cmp eax, kMotion0
    jb no
    cmp eax, [g_last_motion]
    jbe yes
  no:
    cmp eax, 0x3B  // not equal, it was asked above
    ret
  yes:
    cmp eax, eax
    ret
  }
}
NAKED Hook_MOTIONMEM() {  // cmp edx,0x28; mov edx,[ecx+4]; setbe [esp+0xB]: officer motion sets
  __asm {
    cmp edx, kMotion0
    jb stock
    cmp edx, [g_last_motion]
    jbe yes
  stock:
    cmp edx, 0x28
  yes:
    mov edx, [ecx + 4]
    setbe byte ptr [esp + 0x0F]
    ret
  }
}
NAKED Hook_STARTWEAPON() {  // lea ecx,[edi+edi*2]; cmp ecx,esi (then jg: none): a fresh record's weapon
  __asm {
    lea ecx, [edi + edi * 2]
    cmp edi, kOfficer0
    jb stock
    cmp edi, [g_last_officer]
    ja stock
    mov ecx, dword ptr g_start_weapon[edi * 4 - 4 * kOfficer0]
    cmp ecx, ecx  // ESI is 174, and the added rows are behind it
    ret
  stock:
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
NAKED Hook_UIPACK() {  // call FUN_00572d30(0x72 + officer): theirs would be 0x9B and up, other files
  __asm {
    pushad
    mov eax, [esp + 0x24]  // the argument, above pushad's registers and the return address
    lea ecx, [eax - 0x72]
    cmp ecx, kOfficer0
    jb go
    cmp ecx, [g_last_officer]
    ja go
    push eax
    call UiPackEntry
    add esp, 4
    mov [esp + 0x24], eax
  go:
    popad
    jmp dword ptr [g_load_ui_pack]
  }
}
void* g_orig_skillrow = nullptr;
NAKED Hook_SKILLROW() {  // FUN_00423c10(officer) -> the skills of his tree; the table has 41 rows
  __asm {
    mov eax, [esp + 4]
    cmp eax, kOfficer0
    jb go
    cmp eax, [g_last_officer]
    ja go
    sub eax, kOfficer0
    imul eax, eax, 49 * 4
    add eax, offset kSkills
    ret
  go:
    jmp dword ptr [g_orig_skillrow]
  }
}

// ---- pictures --------------------------------------------------------------------
// station_e.lzp: the cells for icon, dialogue face and select strip are in the guest table; the name plate is the cell
// of the officer's number and needs no hook. From the third added officer on there is no room in them: SheetFor.
NAKED Hook_STRIP() {  // mov eax,[edi+eax*4+0x7C0]: officer -> cell; 41 is the highlight ring
  __asm {
    mov eax, [edi + eax * 4 + 0x7C0]
    cmp eax, kOfficer0
    jb done
    cmp eax, [g_last_officer]
    ja done
    movzx eax, byte ptr g_strip_cell[eax - kOfficer0]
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
    cmp eax, kModel0
    jb by_officer
    cmp eax, [g_last_model]
    ja stock
    cmp byte ptr g_icon_cell[eax - kModel0], 0
    je stock
    sub eax, kModel0
    jmp his
  by_officer:
    cmp eax, kOfficer0
    jb stock
    cmp eax, [g_last_officer]
    ja stock
    cmp dword ptr [esp], 0x557527  // battle display
    je stock
    cmp dword ptr [esp], 0x5EC125  // officer panel
    je stock
    cmp byte ptr g_icon_cell[eax - kOfficer0], 0
    je stock
    sub eax, kOfficer0
  his:
    push ebp
    mov ebp, esp
    and esp, -8
    sub esp, 8
    push ebx
    mov ebx, [ebp + 0x0C]
    push esi
    mov esi, ecx
    movzx eax, byte ptr g_icon_cell[eax]
    jmp dword ptr [g_icon_draw]
  stock:
    jmp dword ptr [g_orig_icon]
  }
}
void* g_orig_face = nullptr;
uintptr_t g_face_draw = 0x570E61;
NAKED Hook_FACE() {  // FUN_00570e40: the face beside a message
  __asm {
    cmp eax, kModel0
    jb by_officer
    cmp eax, [g_last_model]
    ja stock
    cmp byte ptr g_face_cell[eax - kModel0], 0
    je stock
    sub eax, kModel0
    jmp his
  by_officer:
    cmp eax, kOfficer0
    jb stock
    cmp eax, [g_last_officer]
    ja stock
    cmp dword ptr [esp], 0x56ADF6
    je stock
    cmp dword ptr [esp], 0x56B067
    je stock
    cmp byte ptr g_face_cell[eax - kOfficer0], 0
    je stock
    sub eax, kOfficer0
  his:
    push ebp
    mov ebp, esp
    and esp, -8
    sub esp, 8
    push ebx
    mov ebx, [ebp + 0x0C]
    push esi
    mov esi, ecx
    movzx eax, byte ptr g_face_cell[eax]
    jmp dword ptr [g_face_draw]
  stock:
    jmp dword ptr [g_orig_face]
  }
}

// Icon, face and plate are drawn by one function, which takes the sheet from a 16-byte template whose first word is
// the texture number. For the officers on sheets of their own it gets a copy with that number, and the cell in there.
// Without the sheets or without his pictures it is the stand-in's cell of the stock sheet.
constexpr uint32_t kFaceSheet = 0x713558, kPlateSheet = 0x7135A8;
struct SheetTemplate {
  uint16_t texture, rest[7];
};
int TextureCount(const void* pack) { return *reinterpret_cast<const int32_t*>(static_cast<const uint8_t*>(pack) + 8); }

const void* __cdecl SheetFor(const SheetTemplate* stock, const void* pack, uint32_t* cell) {
  const uint32_t which = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(stock));
  const bool plate = which == kPlateSheet;
  const int guest = static_cast<int>(plate ? *cell - kStockOfficers : *cell - kOwnSheet);
  if (guest < kFirstOnOwnSheet || guest >= kGuests) return stock;
  if (!g_art[guest] || TextureCount(pack) <= kSheetPlate) {
    *cell = g_stand_in[guest];
    return stock;
  }
  static SheetTemplate s_own[3];  // main thread only
  SheetTemplate& own = s_own[plate ? 2 : which == kFaceSheet];
  own = *stock;
  own.texture = static_cast<uint16_t>(plate ? kSheetPlate : which == kFaceSheet ? kSheetFace : kSheetIcon);
  *cell = OwnCell(guest);
  return &own;
}
uintptr_t g_draw_cell = 0x566BA0;
NAKED Hook_SHEET() {  // call FUN_00566ba0(columns, rows, cell), ECX = template, EDX = pack, ESI = sprite
  __asm {
    push edx
    lea eax, [esp + 16]  // the cell
    push eax
    push edx
    push ecx
    call SheetFor
    add esp, 12
    mov ecx, eax
    pop edx
    jmp dword ptr [g_draw_cell]
  }
}
void (*const Hook_SHEETICON)() = Hook_SHEET;
void (*const Hook_SHEETFACE)() = Hook_SHEET;
void (*const Hook_SHEETPLATE)() = Hook_SHEET;

NAKED Hook_STRIPSHEET() {  // mov edx,[edx+0x84]: the strips' texture. EAX = cell; the SSE registers are in use here
  __asm {
    test eax, kOwnSheet
    je stock
    push ecx
    and eax, 0x7F  // the guest
    mov ecx, ds:[0x75C588]  // the pack that EDX belongs to
    mov ecx, [ecx]
    cmp dword ptr [ecx + 8], kSheetPlate
    jle stand_in
    cmp byte ptr g_art[eax], 0
    je stand_in
    sub eax, kFirstOnOwnSheet
    mov edx, [edx + 4 * kSheetStrip]
    pop ecx
    ret
  stand_in:
    movzx eax, byte ptr g_stand_in[eax]
    pop ecx
  stock:
    mov edx, [edx + 0x84]
    ret
  }
}

NAKED Hook_STRIPCHOSEN() {  // mov eax,[eax+0x84]: the chosen face at its full size; ESI - 4 = the sheet of the small one
  __asm {
    mov eax, [esi - 4]
    ret
  }
}

// The large portrait of officer select. His pack can be there while charasel_e.lzp is another mod's: then his row names
// a texture that does not exist, and the stock function would not notice.
const void* __cdecl PortraitRow(const uint16_t* row, const void* pack, int officer) {
  const int guest = officer - kStockOfficers;
  return row[0] < TextureCount(pack) || guest < 0 || guest >= kGuests ? row : kPortrait[g_stand_in[guest]];
}
uintptr_t g_draw_portrait = 0x566A20;
NAKED Hook_PORTRAIT() {  // call FUN_00566a20(pack), EAX = row, ECX = sprite, EDI = officer
  __asm {
    push ecx
    push edi
    push [esp + 12]
    push eax
    call PortraitRow
    add esp, 12
    pop ecx
    jmp dword ptr [g_draw_portrait]
  }
}

// ---- Xiao Qiao as the stand-in ---------------------------------------------------
// The petals at the end of her Musou (action 0x194, effect 264) go by the number of her motion set. They belong to the fans:
// an officer with her as the stand-in and another weapon has none. The wide trail of the fans: weapon_kinds.cpp.
bool IsFanMotion(uint32_t set) {
  return set == static_cast<uint32_t>(StockMotionSetOf(kXiaoQiao)) ||
         (set >= kMotion0 && set <= g_last_motion && g_weapon[set - kMotion0].fans);
}
uint32_t __cdecl NotFanMotion(uint32_t set) { return !IsFanMotion(set & 0xFF); }
NAKED Hook_FANEFFECT1() {  // cmp byte [esi+0xC],0x2F; pop esi (then sete al)
  __asm {
    push eax
    push ecx
    push edx
    push [esi + 0x0C]
    call NotFanMotion
    add esp, 4
    test eax, eax
    mov eax, [esp + 12]  // the way back, over the ESI that the stock code would have popped
    mov esi, [esp + 16]
    mov [esp + 16], eax
    pop edx
    pop ecx
    pop eax
    lea esp, [esp + 4]
    ret
  }
}
NAKED Hook_FANEFFECT2() {  // cmp byte [eax+0xC],0x2F; sete al
  __asm {
    push eax
    push ecx
    push edx
    push [eax + 0x0C]
    call NotFanMotion
    add esp, 4
    test eax, eax
    pop edx
    pop ecx
    pop eax
    sete al
    ret
  }
}
#include "game/slot42_lists.h"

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
#define HOOK(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Hook kHooks[] = {
#include "game/slot42_content.inc"
};
#undef HOOK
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
  uint8_t was, now, grow;  // `now` is the value for one guest, `grow` what each further one adds
};
#define BYTE_EDIT(va, off, was, now, grow) {(va) + (off), was, now, grow},
constexpr ByteEdit kBytes[] = {
#include "game/slot42_content.inc"
};
#undef BYTE_EDIT
struct TableRef {
  const void* table;
  uint32_t va, was, delta;  // operand address, stock value, offset into the table
};
#define TABLE_REF(table, va, was, delta) {table, va, was, delta},
const TableRef kTables[] = {
#include "game/slot42_content.inc"
};
#undef TABLE_REF

// The second part: only with a guest behind the first one.
#define HOOK_2(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Hook kHooks2[] = {
#include "game/slot42_content.inc"
};
#undef HOOK_2
#define BYTE_EDIT_2(va, off, was, now) {(va) + (off), was, now, 0},
constexpr ByteEdit kBytes2[] = {
#include "game/slot42_content.inc"
};
#undef BYTE_EDIT_2
#define TABLE_REF_2(table, va, was, delta) {table, va, was, delta},
const TableRef kTables2[] = {
#include "game/slot42_content.inc"
};
#undef TABLE_REF_2
// Only with an officer on the sheets of their own, only with one whose stand-in is Xiao Qiao, and only with a kingdom
// of more than 13 officers.
#define HOOK_SHEETS(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Hook kSheetHooks[] = {
#include "game/slot42_content.inc"
};
#undef HOOK_SHEETS
#define HOOK_FANS(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Hook kFanHooks[] = {
#include "game/slot42_content.inc"
};
#undef HOOK_FANS
#define HOOK_LISTS(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Hook kListHooks[] = {
#include "game/slot42_content.inc"
};
#undef HOOK_LISTS
#define FUNC_SHEETS(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Hook kSheetFuncs[] = {
#include "game/slot42_content.inc"
};
#undef FUNC_SHEETS
#define FUNC_LISTS(name, va, len, bytes) {#name, va, len, bytes, reinterpret_cast<void*>(Hook_##name)},
const Hook kListFuncs[] = {
#include "game/slot42_content.inc"
};
#undef FUNC_LISTS
void** const kSheetFuncOriginals[] = {&g_orig_nextofficer, &g_orig_pagemenu};
void** const kListFuncOriginals[] = {&g_orig_kingdom};
static_assert(std::size(kSheetFuncs) == std::size(kSheetFuncOriginals) && std::size(kListFuncs) == std::size(kListFuncOriginals));

constexpr uint32_t kNoName = 0x0071E1FB;          // ""
constexpr uint32_t kYiJiName = 0x0071E040;        // "Yi Ji"

template <class T>
void CopyStock(T* to, uint32_t va, size_t n) {
  std::memcpy(to, reinterpret_cast<const void*>(static_cast<uintptr_t>(va)), n * sizeof(T));
}

void FillTables() {
  CopyStock(kStats, 0x0070EA20, kStockOfficers);
  // After InstallPs2WeaponNames, which writes to the stock table.
  CopyStock(kWeaponNames, 0x00750558, 123);
  for (size_t i = 123; i < std::size(kWeaponNames); ++i) kWeaponNames[i] = reinterpret_cast<const char*>(kNoName);
  CopyStock(kHeights, 0x00756288, 72);
  kHeights[72] = kGuestTable[0].height;
  CopyStock(kMotionBase, 0x00756710, kFirstMotionSet);
  CopyStock(kPortrait, 0x00711CB8, kStockOfficers);
  CopyStock(kPortraitX, 0x00711F48, kStockOfficers);
  CopyStock(kWeaponAttack, 0x00716F78, 176);
  for (size_t i = 0; i < std::size(g_group_model); ++i) g_group_model[i] = static_cast<uint8_t>(i);
  for (int i = 0; i < kPictures; ++i) g_name_pictures[i] = static_cast<uint16_t>(i);
  for (int g = 0; g < kMaxGuests; ++g) g_stock_names[g] = Names()[OfficerOf(g)];

  for (int g = 0; g < kGuests; ++g) {
    const GuestInfo& who = kGuestTable[g];
    const int officer = OfficerOf(g), lends = who.stand_in, row = who.weapon_group * 3;
    const bool art = g_files[g][kUiPack].id >= 0, own_sheet = who.icon == kOwnSheet;
    for (int i = 0; i < 4; ++i)
      kStats[officer][i] = who.values[0] ? static_cast<uint16_t>(who.values[i]) : kStats[lends][i];
    kHeights[ModelOf(g)] = who.height > 0 ? who.height : kHeights[lends];
    kMotionBase[MotionSetOf(g)] = ModelOf(g);
    // charasel_e.lzp: texture, id, x, y, width, height, sheet size
    const uint16_t his[8] = {who.portrait[0], who.portrait[1], who.portrait[2], who.portrait[3], 680, 512, 2048, 1024};
    std::memcpy(kPortrait[officer], art ? his : kPortrait[lends], sizeof(his));
    kPortraitX[officer] = art ? who.portrait_x : kPortraitX[lends];
    for (int rank = 0; rank < 3; ++rank) {
      kWeaponNames[row + rank] = g_active >> g & 1 ? g_weapon[g].names[rank] : who.weapon_names[rank];
      kWeaponAttack[row + rank] = kWeaponAttack[lends * 3 + rank];
    }
    g_stand_in[g] = who.stand_in;
    g_stand_in_motion[g] = static_cast<uint8_t>(StockMotionSetOf(who.stand_in));
    g_art[g] = art;
    if (own_sheet) {
      g_icon_cell[g] = g_face_cell[g] = g_strip_cell[g] = static_cast<uint8_t>(kOwnSheet + g);
    } else {
      g_icon_cell[g] = art ? who.icon : 0;
      g_face_cell[g] = art ? who.face : 0;
      g_strip_cell[g] = who.strip;
    }
    g_start_weapon[g] = row;
    if (!(g_active >> g & 1)) continue;
    g_group_model[who.weapon_group] = static_cast<uint8_t>(ModelOf(g));
    if (HasAddedWeapon(g))
      SetWeaponKind(who.weapon_group, g_weapon[g].two_ends ? WeaponKind::kTwoEnds : g_weapon[g].fans ? WeaponKind::kFans : WeaponKind::kStock);
    g_name_pictures[officer] = art || !own_sheet ? who.name_picture : who.stand_in;
  }
}

bool Matches(uint32_t va, const void* bytes, size_t n) {
  if (hooks::Matches(va, static_cast<const uint8_t*>(bytes), n)) return true;
  LOG("slot42: 0x%08X does not match", static_cast<unsigned>(va));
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

// Which of the two smaller parts are needed.
bool NeedsSheets(uint32_t guests) { return CountUpTo(guests) > kFirstOnOwnSheet; }
bool NeedsFans(uint32_t guests) {
  for (int g = 0; g < kGuests; ++g)
    if ((guests >> g & 1) && kGuestTable[g].stand_in == kXiaoQiao) return true;
  return false;
}

template <class Hooks>
bool MatchesHooks(const Hooks& hooks) {
  bool ok = true;
  for (const Hook& h : hooks) ok &= Matches(h.va, h.bytes, h.len);
  return ok;
}
template <class Funcs, class Originals>
bool DetourAll(const Funcs& funcs, const Originals& originals) {
  bool ok = true;
  for (size_t i = 0; i < std::size(funcs); ++i)
    ok &= hooks::Detour(reinterpret_cast<void*>(static_cast<uintptr_t>(funcs[i].va)), funcs[i].fn, originals[i],
                        funcs[i].name);
  return ok;
}
template <class Hooks, class Bytes, class Tables>
bool MatchesAll(const Hooks& hooks, const Bytes& bytes, const Tables& tables) {
  bool ok = MatchesHooks(hooks);
  for (const ByteEdit& b : bytes) ok &= Matches(b.va, &b.was, 1);
  for (const TableRef& t : tables) ok &= Matches(t.va, &t.was, 4);
  return ok;
}
template <class Hooks, class Bytes, class Tables>
bool WriteAll(const Hooks& hooks, const Bytes& bytes, const Tables& tables) {
  bool ok = true;
  for (const Hook& h : hooks) ok &= WriteHook(h);
  for (const ByteEdit& b : bytes) ok &= hooks::WriteValue(b.va, static_cast<uint8_t>(b.now + b.grow * (g_count - 1)));
  for (const TableRef& t : tables)
    ok &= hooks::WriteValue(t.va, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(t.table)) + t.delta);
  return ok;
}

std::wstring Mods() { return config::GameDir() + L"mods\\"; }
std::wstring Folder(int guest) { return Mods() + L"guests\\" + kGuestTable[guest].folder + L"\\"; }
// A file of his folder, or of his active moveset set if that brings one.
std::wstring FileOf(int guest, const wchar_t* name, const wchar_t* in_set) {
  const std::wstring set = MovesetFile(OfficerOf(guest), in_set);
  return set.empty() ? Folder(guest) + name : set;
}
std::wstring FileOf(int guest, const wchar_t* name) { return FileOf(guest, name, name); }
std::wstring PathOf(int guest, int which) {
  return kFileInfo[which].name ? FileOf(guest, kFileInfo[which].name) : FileOf(guest, kGuestTable[guest].ui_pack, L"cards.lzp");
}
bool Exists(const std::wstring& path) { return FileExists(path); }

// Meng Huo's files are only asked to exist, as before.
bool Usable(int guest, int which) {
  const std::wstring path = PathOf(guest, which);
  if (guest == 0 || !Exists(path)) return Exists(path);
  return WholeFile(path);
}

// The longer tree file replaces the stock one like any loose file; here only its size is looked at, because the
// game would read past the end of a file without his row.
bool LoadSkills(int guest) {
  WIN32_FILE_ATTRIBUTE_DATA info;
  if (!GetFileAttributesExW((Mods() + L"ui\\skill_tree.bin").c_str(), GetFileExInfoStandard, &info) ||
      info.nFileSizeLow % kSkillTreeRow || info.nFileSizeLow < (OfficerOf(guest) + 1) * kSkillTreeRow)
    return false;
  std::ifstream in(Folder(guest) + kSkillFile, std::ios::binary);
  uint8_t row[kSkillNodes];
  if (!in.read(reinterpret_cast<char*>(row), sizeof(row))) return false;
  std::copy(std::begin(row), std::end(row), kSkills[guest]);
  return true;
}

bool Installed(int guest) {
  const GuestInfo& who = kGuestTable[guest];
  if (who.weapon_file && !Exists(Mods() + who.weapon_file)) {
    LOG("%s: %ls is not installed - officer %d stays locked", who.key, who.weapon_file, OfficerOf(guest));
    return false;
  }
  for (int i = 0; i < kFiles; ++i) {
    if (i == kUiPack || (i >= kWeapon && who.weapon_file) || i >= kWeapon + 2) continue;
    if (Usable(guest, i)) continue;
    LOG("%s: mods\\guests\\%ls\\%ls is missing or damaged - officer %d stays locked", who.key, who.folder,
        kFileInfo[i].name, OfficerOf(guest));
    return false;
  }
  if (!LoadSkills(guest)) {
    LOG("%s: his skill tree is not installed (ui\\skill_tree.bin, skill.bin) - officer %d stays locked", who.key,
        OfficerOf(guest));
    return false;
  }
  if (const char* why = CheckGuestBullets(FileOf(guest, L"bullets.bin"), (who.moves & kMovesOwnBullets) != 0)) {
    LOG("%s: mods\\guests\\%ls\\bullets.bin %s - officer %d stays locked", who.key, who.folder, why, OfficerOf(guest));
    return false;
  }
  if (const char* why = LoadWeapon(guest, FileOf(guest, L"weapon.bin"))) {
    LOG("%s: mods\\guests\\%ls\\weapon.bin %s - officer %d stays locked", who.key, who.folder, why, OfficerOf(guest));
    return false;
  }
  return true;
}

bool RegisterFiles(int guest) {
  const GuestInfo& who = kGuestTable[guest];
  const auto add = [guest](int i) {
    g_files[guest][i].id = RegisterVirtualFile(PathOf(guest, i));
    return g_files[guest][i].id >= 0;
  };
  bool ok = true;
  for (int i = 0; i < kUiPack; ++i) ok &= add(i);
  if (Usable(guest, kUiPack))
    ok &= add(kUiPack);
  else
    LOG("%s: %ls is not installed - using his stand-in's pictures", who.key, who.ui_pack);
  if (who.weapon_file) return ok;
  for (int i = kWeapon; i < kFiles; i += 2)
    if (Usable(guest, i) && Usable(guest, i + 1)) ok &= add(i) && add(i + 1);
  return ok;
}

// The first free place of his row in the officer list, or null.
uint8_t* ListPlace(int guest, uint8_t nobody) {
  auto* row = reinterpret_cast<uint8_t*>(kKingdoms) + kGuestTable[guest].kingdom * kKingdomRow;
  for (int i = 0; i < kKingdomRow; ++i)
    if (row[i] == nobody) return row + i;
  return nullptr;
}

}  // namespace

bool Slot42ContentActive() { return g_on; }
bool Slot42GuestActive(int officer) {
  const int g = officer - kStockOfficers;
  return g_on && g >= 0 && g < kGuests && (g_active >> g & 1);
}
const char* Slot42WeaponName(int guest, int rank) {
  if (guest < 0 || guest >= kGuests || rank < 0 || rank > 3) return nullptr;
  return g_active >> guest & 1 ? g_weapon[guest].names[rank] : kGuestTable[guest].weapon_names[rank];
}
int Slot42LastOfficer() { return g_on ? static_cast<int>(g_last_officer) : kStockOfficers - 1; }

uint32_t Slot42GuestsInstalled(uint32_t guests) {
  uint32_t there = 0;
  for (int g = 0; g < kGuests; ++g)
    if ((guests >> g & 1) && Installed(g)) there |= 1u << g;
  return there;
}

bool InstallSlot42Content(uint32_t guests) {
  const uint32_t active = Slot42GuestsInstalled(guests);
  if (!active) return false;
  const bool more = CountUpTo(active) > 1;
  bool ok = MatchesAll(kHooks, kBytes, kTables);
  ok &= MatchesHooks(kFuncs);
  if (more) ok &= MatchesAll(kHooks2, kBytes2, kTables2);
  const bool sheets = NeedsSheets(active), fans = NeedsFans(active),
             long_lists = !MakeLists(active);
  if (sheets) ok &= MatchesHooks(kSheetHooks) && MatchesHooks(kSheetFuncs);
  if (fans) ok &= MatchesHooks(kFanHooks);
  if (long_lists) ok &= MatchesHooks(kListHooks) && MatchesHooks(kListFuncs);
  ok &= Matches(kNames + 4 * kStockOfficers, &kYiJiName, 4) && Matches(kNames + 4 * kYiJi, &kNoName, 4);
  const auto nobody = static_cast<uint8_t>(NobodyFor(guests));
  if (!ok) {
    LOG("slot42: nothing of the added officers patched - they stay locked");
    return false;
  }
  for (int g = 0; g < kGuests; ++g)
    if (active >> g & 1) ok &= RegisterFiles(g);
  if (!ok) return false;

  g_active = active;
  g_count = CountUpTo(active);
  FillTables();
  // The function detours can fail (no memory near the target); nothing else has been changed at that point,
  // and without the rest they never meet a guest's officer, model or motion set.
  ok &= DetourAll(kFuncs, kFuncOriginals);
  if (sheets) ok &= DetourAll(kSheetFuncs, kSheetFuncOriginals);
  if (long_lists) ok &= DetourAll(kListFuncs, kListFuncOriginals);
  if (!ok) {
    LOG("slot42: a detour failed - the added officers stay locked");
    return false;
  }
  g_last_officer = OfficerOf(g_count - 1);
  g_last_model = ModelOf(g_count - 1);
  g_last_motion = MotionSetOf(g_count - 1);
  g_last_texture = TextureOf(g_count - 1) + 1;
  ok &= WriteAll(kHooks, kBytes, kTables);
  if (more) {
    // Meng Huo's values are in the padding of the stock tables now.
    CopyStock(kSpecialSkill, 0x0070E9F4, kStockOfficers + 1);
    CopyStock(kIconA, 0x00716E24, kStockOfficers + 1);
    CopyStock(kIconB, 0x00716F20, kStockOfficers + 1);
    CopyStock(kIconC, 0x00716F4C, kStockOfficers + 1);
    for (int g = 1; g < kGuests; ++g)
      for (uint8_t* t : {kSpecialSkill, kIconA, kIconB, kIconC}) t[OfficerOf(g)] = t[kGuestTable[g].stand_in];
    // Where name_e.lzp has no cell of Meng Huo's yet, Yi Ji's picture is still in its old place.
    if (!Exists(PathOf(0, kBody))) g_name_pictures[kYiJi] = kStockOfficers;
    ok &= WriteAll(kHooks2, kBytes2, kTables2);
  }
  if (sheets) for (const Hook& h : kSheetHooks) ok &= WriteHook(h);
  if (fans) for (const Hook& h : kFanHooks) ok &= WriteHook(h);
  InstallWeaponKinds();
  if (long_lists) for (const Hook& h : kListHooks) ok &= WriteHook(h);
  for (int g = 0; g < g_count; ++g)
    if (active >> g & 1)
      ok &= hooks::WriteValue(kNames + 4 * OfficerOf(g),
                              static_cast<uint32_t>(reinterpret_cast<uintptr_t>(kGuestTable[g].name)));
  ok &= hooks::WriteValue(kNames + 4 * kYiJi, kYiJiName);
  if (!ok) {
    LOG("slot42: a write FAILED - the added officers stay locked, restart with their settings at 0");
    return false;
  }
  for (int g = 0; g < g_count; ++g) {  // last: this lists them
    if (!(active >> g & 1)) continue;
    // Null: the row of the game's table is full, and the lists come from slot42_lists.h.
    if (uint8_t* place = ListPlace(g, nobody))
      hooks::WriteValue(reinterpret_cast<uintptr_t>(place), static_cast<uint8_t>(OfficerOf(g)));
    LOG("%s: officer %d is ready", kGuestTable[g].key, OfficerOf(g));
  }
  g_on = true;
  for (int g = 0; g < kGuests; ++g)
    if (active >> g & 1) AddGuestBullets(MotionSetOf(g), FileOf(g, L"bullets.bin"));
  InstallSlot42Voice(active);
  LOG("slot42: %zu hooks, %zu byte edits, %zu table references",
      std::size(kHooks) + std::size(kFuncs) + (more ? std::size(kHooks2) : 0) + (fans ? std::size(kFanHooks) : 0) +
          (sheets ? std::size(kSheetHooks) + std::size(kSheetFuncs) : 0) +
          (long_lists ? std::size(kListHooks) + std::size(kListFuncs) : 0),
      std::size(kBytes) + (more ? std::size(kBytes2) : 0), std::size(kTables) + (more ? std::size(kTables2) : 0));
  return true;
}

void InstallYiJiName() {
  if (g_on || !Exists(PathOf(0, kBody))) return;
  for (const Hook& h : kHooks) {
    if (h.fn != &Hook_UNITTABLE) continue;
    if (!Matches(h.va, h.bytes, h.len) || !Matches(kNames + 4 * kYiJi, &kNoName, 4)) return;
    if (WriteHook(h) && hooks::WriteValue(kNames + 4 * kYiJi, kYiJiName))
      LOG("menghuo: switched off, his files stay unused");
  }
}

void Slot42FixScenario(uint8_t* file) {
  if (g_on && file) MoveUnitTypes(file);
}

}  // namespace dw6::game
