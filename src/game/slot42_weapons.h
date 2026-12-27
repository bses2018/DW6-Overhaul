#pragma once
// Part of slot42_content.cpp: weapon rows and weapon models of an added officer's own.
//
// WeaponData (archive entry 0x603) has 174 rows of 16 bytes, three per weapon group, and row 174 is "no weapon" in
// every record. A group is free only from 59 on: 58 holds row 174, and the unused looking 52 and 55-57 are set by the
// game itself while a battle runs. So the table gets longer when the game has loaded it, and the places that test
// "below 174" now test "is not 174" (slot42_content.inc, second part). Rows stay below 255: every reader takes them
// from a byte, without a sign.
//
// The models are numbers of the stock WeaponModelData that no stock row uses. Their row in it is filled in place, and
// their files come from the officer's folder, for any rank without a file of its own from the first one.

constexpr int kStockWeaponRows = 174, kWeaponRows = 255, kWeaponRow = 16, kWeaponModelRow = 32;
constexpr uint8_t kNoWeapon = 174;

struct WeaponModelRow {
  float v[8];
};
static_assert(sizeof(WeaponModelRow) == kWeaponModelRow);

// ---- weapon.bin, may be missing: another weapon than that of the officer's row in slot42_guests.h
// With it two complete sets of files for the same officer can take turns, each with its own kind of weapon.
// Written by tools/newchars/kit.py, read by own_files.h. Without it nothing changes. A moveset set brings its own.
struct Weapon {
  AddedWeapon added;
  bool two_ends, fans;
  const char* names[4];
} g_weapon[kMaxGuests];
WeaponFile g_weapon_file[kMaxGuests];

// Fills g_weapon. Not null: what is wrong with the file.
const char* LoadWeapon(int guest, const std::wstring& path) {
  const GuestInfo& who = kGuestTable[guest];
  Weapon& w = g_weapon[guest];
  w = {who.weapon, false, HasAddedWeapon(guest) && who.stand_in == kXiaoQiao, {}};
  std::copy(std::begin(who.weapon_names), std::end(who.weapon_names), w.names);
  if (!FileExists(path)) return nullptr;
  WeaponFile& f = g_weapon_file[guest];
  if (const char* why = ReadWeaponFile(path, &f)) return why;
  for (int i = 0; i < 4; ++i) w.names[i] = f.names[i];
  if (!HasAddedWeapon(guest)) return nullptr;  // rows of the game's own table: movesets.cpp
  if (f.flags & (kWeaponBow | kWeaponPair)) return "has another weapon in each hand";  // these rows have one model
  w.added.left = f.flags & kWeaponLeft;
  w.added.style = static_cast<uint8_t>(f.style);
  std::copy(std::begin(f.box), std::end(f.box), w.added.box);
  w.two_ends = f.flags & kWeaponTwoEnds;
  w.fans = f.flags & kWeaponFans;
  return nullptr;
}

// The game's own heap, because FUN_004ef680 gives the table back to it.
__declspec(naked) void* __cdecl GameAlloc(uint32_t /*size*/) {
  __asm {
    push ebx
    push esi
    push edi
    mov eax, 0x00403120  // the heap
    call eax
    mov ecx, eax
    mov eax, [esp + 0x10]
    push 0x10
    mov edx, 0x00402F50
    call edx
    pop edi
    pop esi
    pop ebx
    ret
  }
}
__declspec(naked) void __cdecl GameFree(void* /*p*/) {
  __asm {
    push ebx
    push esi
    push edi
    mov eax, 0x00403120
    call eax
    mov esi, eax
    mov ecx, [esp + 0x10]
    mov edx, 0x00402FA0
    call edx
    pop edi
    pop esi
    pop ebx
    ret
  }
}

void __cdecl ExtendWeaponTable(uint8_t* bank) {  // the weapon bank of FUN_004ef5d0
  auto& rows = *reinterpret_cast<uint8_t**>(bank + 0x98);
  auto* models = *reinterpret_cast<uint8_t**>(bank + 0x9C);
  if (!rows || !models) return;
  if (ArchiveEntries()[0x603].size < kStockWeaponRows * kWeaponRow || ArchiveEntries()[0x604].size < 0xC0 * kWeaponModelRow) {
    LOG("slot42: the weapon tables are shorter than expected - the added weapons have no data");
    return;
  }
  auto* now = static_cast<uint8_t*>(GameAlloc(kWeaponRows * kWeaponRow));
  if (!now) {
    LOG("slot42: no memory for the added weapon rows");
    return;
  }
  std::memcpy(now, rows, kStockWeaponRows * kWeaponRow);
  std::memset(now + kStockWeaponRows * kWeaponRow, 0, (kWeaponRows - kStockWeaponRows) * kWeaponRow);
  for (int g = 0; g < kGuests; ++g) {
    if (!(g_active >> g & 1) || !HasAddedWeapon(g)) continue;
    const AddedWeapon& weapon = g_weapon[g].added;
    WeaponModelRow box = {};
    std::copy(std::begin(weapon.box), std::end(weapon.box), box.v);
    for (int rank = 0; rank < 3; ++rank) {
      static constexpr uint8_t kRank[3] = {60, 70, 50};
      const uint8_t model = kGuestTable[g].weapon_model[rank];
      // left hand (0xFF: empty), right hand, and what every stock row of its rank has
      const uint8_t head[4] = {weapon.left ? model : uint8_t{0xFF}, model, weapon.style, kRank[rank]};
      std::memcpy(now + (kGuestTable[g].weapon_group * 3 + rank) * kWeaponRow, head, sizeof(head));
      std::memcpy(models + model * kWeaponModelRow, &box, kWeaponModelRow);
    }
  }
  GameFree(rows);
  rows = now;
}

NAKED Hook_WEAPONDATA() {  // mov [edi+0x9C],eax: the second of the two tables is there
  __asm {
    mov [edi + 0x9C], eax
    pushad
    push edi
    call ExtendWeaponTable
    add esp, 4
    popad
    ret
  }
}

// Weapon model -> archive entry, 0 for one of the game's own.
uint32_t __cdecl WeaponEntry(int model, int texture) {
  for (int g = 0; g < kGuests; ++g) {
    if (!(g_active >> g & 1) || !HasAddedWeapon(g)) continue;
    for (int rank = 0; rank < 3; ++rank)
      if (kGuestTable[g].weapon_model[rank] == model)
        return EntryFor(g, kWeapon + 2 * (g_files[g][kWeapon + 2 * rank].id < 0 ? 0 : rank) + texture);
  }
  return 0;
}
uintptr_t g_weapon_model_entry = 0x4EF760, g_weapon_texture_entry = 0x4EF7D0;
#define WEAPON_ENTRY(name, texture, stock)  \
  NAKED name() {                            \
    __asm push eax                          \
    __asm push texture                      \
    __asm push eax                          \
    __asm call WeaponEntry                  \
    __asm add esp, 8                        \
    __asm test eax, eax                     \
    __asm jne own                           \
    __asm pop eax                           \
    __asm jmp dword ptr [stock]             \
    __asm own:                              \
    __asm add esp, 4                        \
    __asm ret                               \
  }
WEAPON_ENTRY(Hook_WEAPONG1M, 0, g_weapon_model_entry)
WEAPON_ENTRY(Hook_WEAPONG1T, 1, g_weapon_texture_entry)
