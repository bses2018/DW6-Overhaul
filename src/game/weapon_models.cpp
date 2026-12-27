#include "game/weapon_models.h"

#include <windows.h>

#include <algorithm>
#include <cstring>
#include <iterator>
#include <utility>
#include <vector>

#include "core/hooks.h"
#include "core/log.h"
#include "game/own_files.h"

namespace dw6::game {
namespace {

constexpr int kModels = 0xC3, kRow = 16, kModelRow = 32, kRows = 174;
// Free numbers: no row of WeaponData.bin has them, no added officer, no chain, none of the mythic weapons'
// and no projectile (the table at 0x74D758, always loaded).
constexpr uint8_t kFree[] = {55,  56,  58,  59,  61,  62,  67,  68,  76,  77,  79,  80,  82,  83,
                             88,  89,  91,  92,  133, 134, 136, 137, 145, 146, 151, 152, 154,
                             155, 157, 158, 164, 166, 167, 169, 170, 172, 173, 175, 176,
                             178, 179, 184, 185, 187, 188, 190, 191};

struct Model {
  int id[2] = {-1, -1};  // RegisterVirtualFile: model, texture
  LinkEntry entry[2] = {};
  float box[6] = {};
};
Model g_models[kModels];
int g_used = 0;               // of kFree
std::vector<uint8_t> g_own;   // numbers of officers whose set has replaced their three rows, not used again yet
constexpr int kKept = 4;  // for looks: two players with a different one in each hand
// What the two functions below look at: 0, or the number for the loader. By model number, model then texture.
uint32_t g_entry[kModels][2];

// The numbers that only the three rows of this group name, in the game's table and in that of the PS2 weapons. Not those with
// joints or a chain (Dian Wei, Sima Yi, Zhuge Liang, Diao Chan, Zhen Ji, Ling Tong's PS2 staff), nor the fans of Xiao Qiao,
// whose mythic ones have a fixed number, Yue Ying's, and Meng Huo's pillar (147: slot42_content.cpp writes its box itself).
std::vector<uint8_t> NumbersOf(int group) {
  if (group == 1 || group == 2 || group == 13 || group == 15 || group == 27 || group > 37) return {};
  if (group == 14) return {42, 43, 44, 45, 46, 47};  // Liu Bei: a sword in each hand
  const auto first = static_cast<uint8_t>(3 * group + (group > 14 ? 3 : 0));
  if (group < 17) return {first, static_cast<uint8_t>(first + 1), static_cast<uint8_t>(first + 2)};
  if (group == 20 || group == 22 || group == 23 || group == 30)  // the PS2 has a model for each rank
    return {first, static_cast<uint8_t>(first + 1), static_cast<uint8_t>(first + 2)};
  return {first};  // one model for all ranks; the next two numbers are in kFree
}

// Looks: from the end of kFree, while AddWeaponModels takes from its start.
struct Look {
  int id[2];
  LinkEntry entry[2];
  bool ready;
  int number;  // -1: none now
};
std::vector<Look> g_looks;
int g_look_of[kModels];         // by number: the look in it, plus 1
uint8_t g_like[kModels];        // by number: the stock model that a look stands for, plus 1

struct RowEdit {
  bool on;
  uint8_t left, right, style;
};
RowEdit g_rows[kRows];

// The archive is open now, so the files have their places.
void Bind() {
  for (Look& it : g_looks) {
    it.ready = true;
    for (int i = 0; i < 2; ++i) {
      uint32_t offset = 0, size = 0;
      it.ready &= VirtualFileRange(it.id[i], &offset, &size);
      it.entry[i] = {size, offset, 0, 0, 0};
    }
  }
  for (int m = 0; m < kModels; ++m) {
    Model& it = g_models[m];
    if (it.id[0] < 0) continue;
    bool ok = true;
    for (int i = 0; i < 2; ++i) {
      uint32_t offset = 0, size = 0;
      ok &= VirtualFileRange(it.id[i], &offset, &size);
      it.entry[i] = {size, offset, 0, 0, 0};
    }
    if (!ok) {
      LOG("weapons: the files of model %d have no place - its number shows the game's own weapon", m);
      continue;
    }
    for (int i = 0; i < 2; ++i) g_entry[m][i] = EntryNumber(&it.entry[i]);
    // Below 0x36 the game does not ask the two functions below: FUN_004ef2c0 and FUN_004ef360 take these entries at once.
    if (m < 0x36) ArchiveEntries()[0x51C + m] = it.entry[0], ArchiveEntries()[0x585 + m] = it.entry[1];
  }
}

// FUN_004ef760 and FUN_004ef7d0: weapon model -> archive entry of its model and of its texture, both in EAX.
void* g_orig_model = nullptr;
void* g_orig_texture = nullptr;
#define ENTRY_OF(name, which, stock)                       \
  __declspec(naked) void name() {                          \
    __asm cmp eax, kModels                                 \
    __asm jae go                                           \
    __asm cmp dword ptr g_entry[eax * 8 + 4 * which], 0    \
    __asm je go                                            \
    __asm mov eax, dword ptr g_entry[eax * 8 + 4 * which]  \
    __asm ret                                              \
    __asm go:                                              \
    __asm jmp dword ptr [stock]                            \
  }
ENTRY_OF(Hook_ModelEntry, 0, g_orig_model)
ENTRY_OF(Hook_TextureEntry, 1, g_orig_texture)

void __cdecl EditTables(uint8_t* bank) {  // the weapon bank of FUN_004ef5d0
  auto* rows = *reinterpret_cast<uint8_t**>(bank + 0x98);
  auto* boxes = *reinterpret_cast<uint8_t**>(bank + 0x9C);
  if (!rows || !boxes) return;
  if (ArchiveEntries()[0x603].size < kRows * kRow || ArchiveEntries()[0x604].size < 0xC0 * kModelRow) {
    LOG("weapons: the weapon tables are shorter than expected - no other models");
    return;
  }
  for (int m = 0; m < kModels; ++m) {
    const Model& it = g_models[m];
    if (it.id[0] < 0 || !g_entry[m][0]) continue;  // without its files the number is still the stock weapon
    std::memset(boxes + m * kModelRow, 0, kModelRow);
    std::memcpy(boxes + m * kModelRow, it.box, sizeof it.box);
  }
  const auto there = [](uint8_t model) { return model == 0xFF || g_models[model].id[0] < 0 || g_entry[model][0]; };
  for (int r = 0; r < kRows; ++r) {
    const RowEdit& e = g_rows[r];
    if (!e.on || !there(e.left) || !there(e.right)) continue;
    rows[r * kRow] = e.left;
    rows[r * kRow + 1] = e.right;
    if (e.style) rows[r * kRow + 2] = e.style;
  }
}

void* g_orig_load = nullptr;
__declspec(naked) void Hook_LoadTables() {  // FUN_004ef5d0: EAX = bank
  __asm {
    push eax
    call dword ptr [g_orig_load]
    pushad
    push dword ptr [esp + 32]
    call EditTables
    add esp, 4
    popad
    add esp, 4
    ret
  }
}

// FUN_00502110 keeps where the joints of a weapon were in the last frame, for the hits. Which joints it says by model
// number (instance + 0x566): 6-8 and 180-182 Sima Yi, 39-41 Zhuge Liang, 84-86 the staff of the PS2 (ps2hits.cpp).
void* g_orig_joints = nullptr;
void __stdcall Hook_Joints(uint8_t* instance) {
  uint8_t& model = instance[0x566];
  const uint8_t was = model;
  const bool weapon = instance[0x56C] == 3 && was < kModels && g_like[was];
  if (weapon) model = static_cast<uint8_t>(g_like[was] - 1);
  reinterpret_cast<void(__stdcall*)(uint8_t*)>(g_orig_joints)(instance);
  if (weapon) model = was;
}
// Three more places ask for the number: a chain that hangs down belongs to 3-5 (Dian Wei), 48-50 (Diao Chan) and 117-119
// (Zhen Ji). They get the number that a look stands for: FUN_004f95a0 (eax) from its only call at 0x4FDFA5, and the
// flags of the drawn weapon at 0x5076FD (slot42_content.inc changes the instruction in front of it) and 0x507C35.
#define STANDS_FOR(done)                      \
  __asm cmp eax, kModels                      \
  __asm jae done                              \
  __asm cmp byte ptr g_like[eax], 0           \
  __asm je done                               \
  __asm movzx eax, byte ptr g_like[eax]       \
  __asm dec eax                               \
  __asm done:
constexpr uintptr_t kChain = 0x004F95A0;
__declspec(naked) void ChainOf() {
  STANDS_FOR(done)
  __asm push kChain
  __asm ret
}
__declspec(naked) void NewFlags() {  // xor ebx,ebx; cmp eax,3
  STANDS_FOR(done)
  __asm xor ebx, ebx
  __asm cmp eax, 3
  __asm ret
}
__declspec(naked) void OtherFlags() {  // movzx eax,[esi+0xA]; cmp eax,3
  __asm movzx eax, byte ptr [esi + 0xA]
  STANDS_FOR(done)
  __asm cmp eax, 3
  __asm ret
}
struct NumberCall {
  uintptr_t at;
  uint8_t size, stock[7];
  void (*ours)();
};
constexpr NumberCall kNumberCalls[] = {{0x004FDFA5, 5, {0xE8, 0xF6, 0xB5, 0xFF, 0xFF}, ChainOf},
                                       {0x005076FD, 5, {0x33, 0xDB, 0x83, 0xF8, 0x03}, NewFlags},
                                       {0x00507C35, 7, {0x0F, 0xB6, 0x46, 0x0A, 0x83, 0xF8, 0x03}, OtherFlags}};

bool InstallLooks() {
  static int s_state = 0;
  if (s_state) return s_state == 1;
  s_state = 2;
  constexpr uint8_t kJoints[] = {0x55, 0x8B, 0x6C, 0x24, 0x08, 0x0F, 0xB7, 0x85, 0x64, 0x05, 0x00, 0x00};
  bool stock = hooks::Matches(0x502110, kJoints, sizeof kJoints);
  for (const NumberCall& c : kNumberCalls) stock &= hooks::Matches(c.at, c.stock, c.size);
  if (!stock) {
    LOG("weapons: the code that asks for weapon numbers is not the expected one - no looks of the mythic weapons");
    return false;
  }
  if (!hooks::Detour(reinterpret_cast<void*>(0x502110), reinterpret_cast<void*>(&Hook_Joints), &g_orig_joints, "WeaponJoints")) return false;
  for (const NumberCall& c : kNumberCalls) {
    uint8_t code[7] = {0xE8, 0, 0, 0, 0, 0x90, 0x90};
    const uint32_t distance = reinterpret_cast<uint32_t>(c.ours) - (c.at + 5);
    std::memcpy(code + 1, &distance, 4);
    if (!hooks::WriteMemory(reinterpret_cast<void*>(c.at), code, c.size)) return false;
  }
  s_state = 1;
  return true;
}

// Whether the bank holds a model or a texture under this number: two lists of {pointer, number, size}.
bool Holds(const uint8_t* bank, int number) {
  for (const auto [count, list] : {std::pair{0x4C, 0x54}, std::pair{0x60, 0x68}}) {
    const auto* at = *reinterpret_cast<const int* const*>(bank + list);
    const int n = *reinterpret_cast<const int*>(bank + count);
    for (int i = 0; at && i < n; ++i)
      if (at[3 * i + 1] == number) return true;
  }
  return false;
}

bool Install() {
  static int s_state = 0;  // 1: in place, 2: not possible
  if (s_state) return s_state == 1;
  s_state = 2;
  constexpr uint8_t kLoad[] = {0x51, 0x53, 0x57, 0x8B, 0xF8, 0xE8}, kEntry[] = {0x8D, 0x88, 0x4C, 0xFF, 0xFF, 0xFF};
  if (!hooks::Matches(0x4EF5D0, kLoad, sizeof kLoad) || !hooks::Matches(0x4EF760, kEntry, sizeof kEntry) ||
      !hooks::Matches(0x4EF7D0, kEntry, sizeof kEntry)) {
    LOG("weapons: the code that loads weapons is not the expected one - no other models");
    return false;
  }
  if (!hooks::Detour(reinterpret_cast<void*>(0x4EF760), &Hook_ModelEntry, &g_orig_model, "WeaponModelEntry") ||
      !hooks::Detour(reinterpret_cast<void*>(0x4EF7D0), &Hook_TextureEntry, &g_orig_texture, "WeaponTextureEntry") ||
      !hooks::Detour(reinterpret_cast<void*>(0x4EF5D0), &Hook_LoadTables, &g_orig_load, "LoadWeaponTables"))
    return false;
  OnArchiveOpened(Bind);
  s_state = 1;
  return true;
}

}  // namespace

int FreeWeaponModels() { return static_cast<int>(std::size(kFree)) - kKept - g_used + static_cast<int>(g_own.size()); }

WeaponModels AddWeaponModels(int group, std::span<NewWeaponModel> models) {
  const std::vector<uint8_t> his = NumbersOf(group);
  if (static_cast<int>(models.size()) > FreeWeaponModels() + static_cast<int>(his.size())) return WeaponModels::kNoNumbers;
  std::vector<std::pair<int, int>> ids;
  for (const NewWeaponModel& it : models) {
    if (!WholeFile(it.g1m) || !WholeFile(it.g1t) || !Install()) return WeaponModels::kBadFile;
    ids.emplace_back(RegisterVirtualFile(it.g1m), RegisterVirtualFile(it.g1t));
    if (ids.back().first < 0 || ids.back().second < 0) return WeaponModels::kBadFile;
  }
  g_own.insert(g_own.begin(), his.begin(), his.end());
  for (size_t i = 0; i < models.size(); ++i) {
    int& number = models[i].number;
    if (g_own.empty()) {
      number = kFree[g_used++];
    } else {
      number = g_own.front();
      g_own.erase(g_own.begin());
    }
    Model& it = g_models[number];
    it.id[0] = ids[i].first, it.id[1] = ids[i].second;
    std::memcpy(it.box, models[i].box, sizeof it.box);
  }
  return WeaponModels::kAdded;
}

int AddWeaponLook(const std::wstring& g1m, const std::wstring& g1t) {
  if (!WholeFile(g1m) || !WholeFile(g1t) || !Install() || !InstallLooks()) return -1;
  const int a = RegisterVirtualFile(g1m), b = RegisterVirtualFile(g1t);
  if (a < 0 || b < 0) return -1;
  g_looks.push_back({{a, b}, {}, false, -1});
  return static_cast<int>(g_looks.size()) - 1;
}

int ShowWeaponLook(int look, int like, int fixed, const uint8_t* bank, std::span<const uint8_t> given) {
  auto* boxes = *reinterpret_cast<uint8_t* const*>(bank + 0x9C);
  if (look < 0 || look >= static_cast<int>(g_looks.size()) || like < 0 || like >= kModels || !boxes) return -1;
  Look& it = g_looks[look];
  if (!it.ready) return -1;
  int number = fixed >= 0 ? fixed : it.number;
  if (number < 0) {
    // One that nothing has had yet; else one of a look that this bank has let go.
    for (const bool used : {false, true})
      for (int i = static_cast<int>(std::size(kFree)); number < 0 && --i >= g_used;)
        if ((g_look_of[kFree[i]] != 0) == used && !Holds(bank, kFree[i]) && std::find(given.begin(), given.end(), kFree[i]) == given.end())
          number = kFree[i];
    if (number < 0) {
      LOG("weapons: no number is free for the look of a mythic weapon - the game's own model");
      return -1;
    }
    if (const int old = g_look_of[number]) g_looks[old - 1].number = -1;
  }
  it.number = number;
  g_look_of[number] = look + 1;
  g_like[number] = static_cast<uint8_t>(like + 1);
  std::memcpy(boxes + number * kModelRow, boxes + like * kModelRow, kModelRow);
  for (int i = 0; i < 2; ++i) g_entry[number][i] = EntryNumber(&it.entry[i]);  // it: g_looks is complete since the start
  return number;
}

bool WeaponLookReady(int look) { return look >= 0 && look < static_cast<int>(g_looks.size()) && g_looks[look].ready; }

void SetWeaponRow(int row, uint8_t left, uint8_t right, uint8_t style) {
  if (row >= 0 && row < kRows && Install()) g_rows[row] = {true, left, right, style};
}

}  // namespace dw6::game
