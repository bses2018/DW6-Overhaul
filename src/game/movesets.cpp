#include "game/movesets.h"

#include <windows.h>

#include <algorithm>
#include <array>
#include <cstring>
#include <cwctype>
#include <iterator>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/guest_bullets.h"
#include "game/own_files.h"
#include "game/slot42_content.h"
#include "game/weapon_kinds.h"
#include "game/weapon_models.h"

namespace dw6::game {
namespace {

constexpr const wchar_t* kKeys[kStockOfficers] = {
    L"xiahoudun", L"dianwei",   L"simayi",     L"zhangliao", L"caocao",    L"zhouyu",    L"luxun",
    L"sunshangxiang", L"ganning", L"sunjian",  L"zhaoyun",   L"guanyu",    L"zhangfei",  L"zhugeliang",
    L"liubei",    L"diaochan",  L"lubu",       L"xuzhu",     L"xiahouyuan", L"xuhuang",  L"zhanghe",
    L"caoren",    L"caopi",     L"taishici",   L"lumeng",    L"huanggai",  L"zhoutai",   L"lingtong",
    L"sunce",     L"sunquan",   L"machao",     L"huangzhong", L"weiyan",   L"guanping",  L"pangtong",
    L"dongzhuo",  L"yuanshao",  L"zhangjiao",  L"zhenji",    L"xiaoqiao",  L"yueying"};

constexpr int kOfficers = kStockOfficers + kGuests;
constexpr uintptr_t kNameTable = 0x750558;  // weapon names of the 123 rows of the game's officers
// The second one of each rank: only with kWeaponPair.
constexpr const wchar_t* kModelNames[2][4][2] = {{{L"weapon.g1m", L"weapon.g1t"}, {L"weapon_b.g1m", L"weapon_b.g1t"},
                                                  {L"weapon_c.g1m", L"weapon_c.g1t"}, {L"weapon_d.g1m", L"weapon_d.g1t"}},
                                                 {{L"weapon2.g1m", L"weapon2.g1t"}, {L"weapon_b2.g1m", L"weapon_b2.g1t"},
                                                  {L"weapon_c2.g1m", L"weapon_c2.g1t"}, {L"weapon_d2.g1m", L"weapon_d2.g1t"}}};
constexpr uint8_t kArrow = 162;             // the model that the bows of the game have in the right hand
// Files that take the place of an archive entry of a stock officer.
enum { kMoves, kPreview, kCards, kEntries };
constexpr const wchar_t* kEntryNames[kEntries] = {L"moves.bin", L"preview.bin2", L"cards.lzp"};

struct Set {
  bool on = false;
  std::string key;
  std::wstring folder;  // with the last backslash
  bool has_moves = false, has_weapon = false, has_weapon_file = false;
  WeaponFile weapon = {};
  int file[kEntries] = {-1, -1, -1};  // RegisterVirtualFile
};
Set g_sets[kOfficers];
struct Mythic {
  const char* name = nullptr;
  std::wstring card;
} g_mythic[kOfficers];

struct Moved {
  uint32_t entry;
  LinkEntry was;  // what stood there: the game's own file, or a loose one below mods
};
Moved g_moved[kStockOfficers * kEntries];
int g_moved_count = 0;

uint32_t EntryOf(int officer, int which) {
  return which == kMoves ? 0x4A7 + StockMotionSetOf(officer) : which == kPreview ? 0x4E8 + StockMotionSetOf(officer) : 0x72 + officer;
}
std::wstring Lower(std::wstring s) {
  for (wchar_t& c : s) c = static_cast<wchar_t>(std::towlower(c));
  return s;
}
bool SameKey(const wchar_t* a, const char* b) {
  for (; *a && *b; ++a, ++b)
    if (*a != static_cast<unsigned char>(*b)) return false;
  return !*a && !*b;
}
int OfficerOfKey(const std::wstring& key) {
  for (int o = 0; o < kStockOfficers; ++o)
    if (key == kKeys[o]) return o;
  for (int g = 0; g < kGuests; ++g)
    if (SameKey(key.c_str(), kGuestTable[g].key)) return OfficerOf(g);
  return -1;
}

// A number in [Set] of set.ini, 0 if it is not there; the rest of the file is for the launcher.
int SetNumber(const std::wstring& path, const char* key) {
  std::ifstream in(path, std::ios::binary);
  bool here = false;
  for (std::string line; std::getline(in, line);) {
    line.erase(0, line.find_first_not_of(" \t\xEF\xBB\xBF") == std::string::npos ? line.size() : line.find_first_not_of(" \t\xEF\xBB\xBF"));
    line.erase(line.find_last_not_of(" \t\r") + 1);
    if (!line.empty() && line[0] == '[') here = _stricmp(line.c_str(), "[Set]") == 0;
    if (!here || _strnicmp(line.c_str(), key, std::strlen(key))) continue;
    const size_t is = line.find('=');
    if (is != std::string::npos) return std::atoi(line.c_str() + is + 1);
  }
  return 0;
}

// Fills `set`. Not null: why it cannot be used.
const char* Check(int officer, Set* set) {
  const std::wstring& dir = set->folder;
  if (!FileExists(dir)) return "is not there";
  if (!FileExists(dir + L"set.ini")) return "has no set.ini";
  if (SetNumber(dir + L"set.ini", "version") != 1) return "is for another version (set.ini)";
  for (const wchar_t* name : kEntryNames)
    if (FileExists(dir + name) && !WholeFile(dir + name)) return "has a damaged file (moves, preview or cards)";
  set->has_moves = FileExists(dir + kEntryNames[kMoves]);
  if (set->has_moves != FileExists(dir + kEntryNames[kPreview])) return "needs moves.bin and preview.bin2 together";
  if (const char* why = CheckGuestBullets(dir + L"bullets.bin", false)) {
    LOG("movesets: bullets.bin %s", why);
    return "has bullets that cannot be used";
  }
  set->has_weapon = FileExists(dir + kModelNames[0][0][0]);
  for (const auto& ranks : kModelNames)
    for (const auto& [model, texture] : ranks)
      if ((FileExists(dir + model) || FileExists(dir + texture)) && !(WholeFile(dir + model) && WholeFile(dir + texture)))
        return "has a damaged weapon model";
  set->has_weapon_file = FileExists(dir + L"weapon.bin");
  if (set->has_weapon_file)
    if (const char* why = ReadWeaponFile(dir + L"weapon.bin", &set->weapon)) {
      LOG("movesets: weapon.bin %s", why);
      return "has a weapon.bin that cannot be used";
    }
  if (set->has_weapon && !set->has_weapon_file) return "has a weapon without weapon.bin";
  if (set->weapon.flags & (kWeaponBow | kWeaponPair) && officer >= kStockOfficers && HasAddedWeapon(officer - kStockOfficers))
    return "has another weapon in each hand, which this officer cannot hold";
  if (set->weapon.flags & kWeaponPair)
    for (int rank = 0; rank < 4; ++rank)
      if (FileExists(dir + kModelNames[0][rank][0]) != FileExists(dir + kModelNames[1][rank][0])) return "lacks the weapon of one hand";
  // Some have a chain, a whip or several pieces, and the game finds those by the number of the group (weapon_kinds.cpp).
  if (set->has_weapon && officer < kStockOfficers && !CanChangeWeaponKind(officer))
    return "brings a weapon, but the code for this officer's own weapon is not the expected one";
  // Their own moves turn those joints; another weapon has none.
  if (set->has_weapon && !set->has_moves && (officer == 1 || officer == 2 || officer == 13 || officer == 15 || officer == 38))
    return "brings a weapon without moves, but the officer's own moves are for a chain, threads or a whip";
  if (!set->has_moves && !set->has_weapon) return "has neither moves nor weapons";
  return nullptr;
}

void ReadChoice() {
  std::vector<wchar_t> text(32768);
  GetPrivateProfileSectionW(L"Movesets", text.data(), static_cast<DWORD>(text.size()), (config::GameDir() + L"dw6overhaul.ini").c_str());
  for (const wchar_t* p = text.data(); *p; p += std::wcslen(p) + 1) {
    const std::wstring line = p;
    const size_t is = line.find(L'=');
    if (is == std::wstring::npos || line[0] == L';') continue;
    const auto word = [](std::wstring s) {
      s.erase(0, s.find_first_not_of(L" \t") == std::wstring::npos ? s.size() : s.find_first_not_of(L" \t"));
      s.erase(s.find_last_not_of(L" \t") + 1);
      return Lower(s);
    };
    const std::wstring who = word(line.substr(0, is)), key = word(line.substr(is + 1));
    if (key.empty() || key == L"stock") continue;
    const int officer = OfficerOfKey(who);
    if (officer < 0) {
      LOG("movesets: there is no officer '%ls'", who.c_str());
      continue;
    }
    if (g_sets[officer].on) continue;  // the first line counts, as for every other setting
    if (key.find_first_not_of(L"abcdefghijklmnopqrstuvwxyz0123456789_-") != std::wstring::npos) {
      LOG("movesets: '%ls' for %ls is no name of a set", key.c_str(), who.c_str());
      continue;
    }
    Set set;
    set.folder = config::GameDir() + L"mods\\movesets\\" + who + L"\\" + key + L"\\";
    for (const wchar_t c : key) set.key += static_cast<char>(c);
    const char* why = Check(officer, &set);
    if (!why && officer == 16 && config::Get().test_orochi_chain) why = "waits: [Tests] test_orochi_chain uses the same officer";
    if (why) {
      LOG("movesets: %ls\\%ls %s - own moves", who.c_str(), key.c_str(), why);
      continue;
    }
    set.on = true;
    g_sets[officer] = std::move(set);
    LOG("movesets: %ls fights with the set '%ls'", who.c_str(), key.c_str());
  }
}

// False: he keeps his own weapons, and nothing was done.
bool AddWeapons(int officer) {
  Set& set = g_sets[officer];
  // Officers with added rows have numbers of their own for ranks 0-2; slot42_content.cpp takes their files from the set.
  const bool own_rows = officer >= kStockOfficers && HasAddedWeapon(officer - kStockOfficers);
  const int hands = set.weapon.flags & kWeaponPair ? 2 : 1;
  const int group = officer < kStockOfficers ? officer : kGuestTable[officer - kStockOfficers].weapon_group;
  int model[2][3];
  if (set.has_weapon && !own_rows) {
    std::vector<NewWeaponModel> models;
    int which[2][3];
    for (int hand = 0; hand < hands; ++hand)
      for (int rank = 0; rank < 3; ++rank) {
        const auto& [g1m, g1t] = kModelNames[hand][rank];  // a rank without a file of its own has the one before
        if (FileExists(set.folder + g1m)) models.push_back({set.folder + g1m, set.folder + g1t, hand ? set.weapon.second_box : set.weapon.box, -1});
        which[hand][rank] = static_cast<int>(models.size()) - 1;
      }
    const WeaponModels done = AddWeaponModels(group, models);
    if (done != WeaponModels::kAdded) {
      LOG("movesets: %s - %s of officer %d stays off",
          done == WeaponModels::kNoNumbers ? "too many sets with weapons are on" : "the weapons cannot be used", set.key.c_str(), officer);
      return false;
    }
    for (int hand = 0; hand < hands; ++hand)
      for (int rank = 0; rank < 3; ++rank) model[hand][rank] = models[which[hand][rank]].number;
  }
  if (set.has_weapon_file && officer < kStockOfficers) {
    if (hooks::WriteMemory(reinterpret_cast<void*>(kNameTable + 4 * 3 * group),
                           std::array<const char*, 3>{set.weapon.names[0], set.weapon.names[1], set.weapon.names[2]}.data(), 12))
      LOG("movesets: %s / %s / %s", set.weapon.names[0], set.weapon.names[1], set.weapon.names[2]);
  }
  if (!set.has_weapon) return true;
  if (!own_rows) {
    for (int rank = 0; rank < 3; ++rank) {
      const auto id = static_cast<uint8_t>(model[0][rank]);
      const bool left = set.weapon.flags & (kWeaponLeft | kWeaponBow | kWeaponPair);
      const uint8_t right = set.weapon.flags & kWeaponBow ? kArrow : hands == 2 ? static_cast<uint8_t>(model[1][rank]) : id;
      SetWeaponRow(3 * group + rank, left ? id : uint8_t{0xFF}, right, static_cast<uint8_t>(set.weapon.style));
    }
    SetWeaponKind(group, set.weapon.flags & kWeaponTwoEnds ? WeaponKind::kTwoEnds
                         : set.weapon.flags & kWeaponFans  ? WeaponKind::kFans
                                                           : WeaponKind::kPlain);
  }
  if (FileExists(set.folder + L"card_d.dds")) g_mythic[officer].card = set.folder + L"card_d.dds";
  return true;
}

// The archive is open: the entries of the officers with a set lead to the set's files from here on. All of a set or
// nothing, because moves without their preview or the other way round belong to different weapons.
void MoveEntries() {
  for (int o = 0; o < kStockOfficers; ++o) {
    Set& set = g_sets[o];
    if (!set.on) continue;
    LinkEntry now[kEntries] = {};
    bool ok = true;
    for (int i = 0; i < kEntries; ++i)
      if (set.file[i] >= 0) ok &= VirtualFileRange(set.file[i], &now[i].offset, &now[i].size);
    if (!ok) {
      LOG("movesets: no address space for the files of %ls - own moves, but the weapons of the set", kKeys[o]);
      set.has_moves = false;
      continue;
    }
    for (int i = 0; i < kEntries; ++i) {
      if (set.file[i] < 0) continue;
      LinkEntry& e = ArchiveEntries()[EntryOf(o, i)];
      g_moved[g_moved_count++] = {EntryOf(o, i), e};
      e = now[i];
    }
    if (set.has_moves && FileExists(set.folder + L"bullets.bin")) AddGuestBullets(StockMotionSetOf(o), set.folder + L"bullets.bin");
  }
}

}  // namespace

void InstallMovesets() {
  ReadChoice();
  if (!AnyMoveset()) return;
  bool stock = false;
  for (int o = 0; o < kOfficers; ++o) {
    Set& set = g_sets[o];
    if (!set.on) continue;
    if (!AddWeapons(o)) {
      set = {};
      continue;
    }
    if (o >= kStockOfficers) continue;
    for (int i = 0; i < kEntries; ++i)
      if (FileExists(set.folder + kEntryNames[i])) set.file[i] = RegisterVirtualFile(set.folder + kEntryNames[i]);
    stock = true;
  }
  if (stock) OnArchiveOpened(MoveEntries);
  InstallWeaponKinds();
}

const char* ActiveMoveset(int officer) {
  return officer >= 0 && officer < kOfficers && g_sets[officer].on ? g_sets[officer].key.c_str() : nullptr;
}
bool AnyMoveset() {
  return std::any_of(std::begin(g_sets), std::end(g_sets), [](const Set& s) { return s.on; });
}

std::wstring MovesetFile(int officer, const wchar_t* name) {
  if (!ActiveMoveset(officer)) return {};
  const Set& set = g_sets[officer];
  const std::wstring path = set.folder + name;
  if (FileExists(path)) return path;
  return set.has_weapon && !std::wcsncmp(name, L"weapon", 6) && std::wcscmp(name, L"weapon.bin") ? path : std::wstring();
}

void InstallMovesetSounds(bool (*install)(const char* who, const std::wstring& path)) {
  for (int o = 0; o < kOfficers; ++o) {
    const Set& set = g_sets[o];
    if (!set.on || !set.has_moves) continue;
    if (FileExists(set.folder + L"sounds.bin")) install(set.key.c_str(), set.folder + L"sounds.bin");
    else if (SetNumber(set.folder + L"set.ini", "sounds"))
      LOG("movesets: there is no sounds.bin for the set '%s' - its attacks have no sounds of their own", set.key.c_str());
  }
}

uint32_t MovesetMoves(int motion_set) {
  int officer = motion_set == StockMotionSetOf(39) ? 39 : motion_set;
  if (motion_set >= kFirstMotionSet) officer = motion_set - kFirstMotionSet + kStockOfficers;
  else if (officer >= kStockOfficers || StockMotionSetOf(officer) != motion_set) return 0;
  return ActiveMoveset(officer) && g_sets[officer].has_moves ? kMovesTriangleBranch | kMovesTriangleDropLast : 0;
}

uint32_t EntryWithoutSet(uint32_t entry) {
  for (int i = 0; i < g_moved_count; ++i)
    if (g_moved[i].entry == entry) return EntryNumber(&g_moved[i].was);
  return entry;
}

std::vector<std::wstring> MovesetTextureFolders() {
  std::vector<std::wstring> out;
  for (const Set& s : g_sets)
    if (s.on && FileExists(s.folder + L"textures")) out.push_back(s.folder + L"textures");
  return out;
}

const wchar_t* OfficerKey(int officer) { return officer >= 0 && officer < kStockOfficers ? kKeys[officer] : nullptr; }

void SetMythicWeapon(int officer, const char* name) {
  if (officer >= 0 && officer < kOfficers) g_mythic[officer].name = name;
}

bool LookUpWeapon(int officer, int rank, WeaponLook* out) {
  if (officer < 0 || officer >= kOfficers || rank < 0 || rank > 3) return false;
  const bool stock = officer < kStockOfficers;
  const int group = stock ? officer : kGuestTable[officer - kStockOfficers].weapon_group;
  const Set& set = g_sets[officer];
  *out = {group * 3 + (rank < 3 ? rank : 0), nullptr, {}};
  if (rank == 3) out->card = g_mythic[officer].card;
  if (set.on && set.has_weapon_file) out->name = set.weapon.names[rank];
  else if (rank == 3 && g_mythic[officer].name) out->name = g_mythic[officer].name;
  else if (stock) out->name = reinterpret_cast<const char* const*>(kNameTable)[out->row];
  else out->name = Slot42WeaponName(officer - kStockOfficers, rank);
  if (!out->name) out->name = "";
  return true;
}

}  // namespace dw6::game
