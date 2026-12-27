// SPDX-License-Identifier: GPL-2.0-or-later
// docs/formats/save.md has the layout, where each number comes from, and what is not known.
#include "save_edit.h"

#include <algorithm>
#include <bit>
#include <cstring>
#include <fstream>

#include "ps2_card.h"
#include "save_names.h"

namespace save_edit {
namespace {

// ---- the layout ------------------------------------------------------------------------------------------------------------
enum File { kSave, kPs2, kGuests, kGuests2, kOutfits };
constexpr size_t kSaveSize = 0x33D18, kVersionAt = 0x33D14, kInterimAt = 0x33D08, kPlayerAt[2] = {0x335C, 0x3360};
constexpr uint32_t kSaveVersion = 0x07090400;
constexpr size_t kRecordsAt = 0xB58, kRecord = 0xA8;
// Of an officer record.
constexpr size_t kSkillsAt = 0, kWeaponsAt = 8, kNumberAt = 0x88, kTitleAt = 0x90, kLevelAt = 0x94, kExperienceAt = 0x98, kEquippedAt = 0xA0, kOpenAt = 0xA4;
// save_guests.dat, save_guests2.dat: eight records each, officers 41-48 and 49-56.
constexpr size_t kGuestSize = 1424, kTieAt = 16, kNotesAt = 20, kGuestInterimAt = 73, kGuestRecordsAt = 0x4C;
constexpr int kPerFile = 8, kFirstOf[2] = {41, 49};
constexpr size_t kPs2Size = 1400, kOutfitsSize = 84;

constexpr uint64_t kAllSkills = (1ull << 49) - 1;
constexpr int kNodes = 49;
constexpr uint32_t kTopExperience = 99999, kPrizeMark = 0x5A4D0000, kHigh = 0xFFFF0000, kKnownBits = (1u << kAttributes) - 1;

// How many titles each level has to choose from (table at 0x70EC30); the last one has a title of its own.
constexpr uint8_t kTitles[kTopLevel - 1] = {1, 1, 1, 1, 4, 4, 2, 2, 2, 2, 4, 4, 4, 2, 2, 4, 4, 4, 2, 2, 4, 4, 4, 4, 4,
                                            2, 2, 4, 4, 4, 4, 4, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 3};
constexpr uint32_t kTopTitle = 153;
constexpr int kZhangJiao = 37;

uint32_t Get(const std::string& s, size_t at) {
  uint32_t v;
  std::memcpy(&v, s.data() + at, sizeof v);
  return v;
}
void Put(std::string& s, size_t at, uint32_t v) { std::memcpy(s.data() + at, &v, sizeof v); }
uint64_t GetLong(const std::string& s, size_t at) {
  uint64_t v;
  std::memcpy(&v, s.data() + at, sizeof v);
  return v;
}

uint32_t Crc(const char* data, size_t n) {
  uint32_t c = ~0u;
  for (size_t i = 0; i < n; ++i) {
    c ^= uint8_t(data[i]);
    for (int k = 0; k < 8; ++k) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
  }
  return ~c;
}
uint32_t Crc(const std::string& s) { return Crc(s.data(), s.size()); }
uint32_t OwnCrc(const std::string& s) { return Crc(s.data(), s.size() - 4); }  // of a side file: the last four bytes

struct Place {
  int file;
  size_t at;
};
Place PlaceOf(int officer) {
  if (officer < kStock) return {kSave, kRecordsAt + size_t(officer) * kRecord};
  const int second = officer >= kFirstOf[1];
  return {second ? kGuests2 : kGuests, kGuestRecordsAt + size_t(officer - kFirstOf[second]) * kRecord};
}

Weapon WeaponAt(const std::string& s, size_t record, int slot) {
  const size_t at = record + kWeaponsAt + size_t(slot) * 16;
  return {Get(s, at), Get(s, at + 4), Get(s, at + 8), Get(s, at + 12)};
}
void PutWeapon(std::string& s, size_t record, int slot, const Weapon& w) {
  const size_t at = record + kWeaponsAt + size_t(slot) * 16;
  Put(s, at, w.row), Put(s, at + 4, w.bonus), Put(s, at + 8, w.element), Put(s, at + 12, w.attributes);
}

uint32_t FirstTitle(int level) {  // level counts from 1
  uint32_t at = 0;
  for (int i = 0; i < level - 1; ++i) at += kTitles[i];
  return at;
}
uint32_t TitleFor(int officer, int level) { return level < kTopLevel ? FirstTitle(level) : kTopTitle + (officer == kZhangJiao); }

// An added officer who had no files when the save was made has a weapon nobody can carry. The overhaul gives such a record its
// first weapon only as long as nothing else in it was changed, so whoever changes it has to do that.
uint32_t PlaceholderRow(int officer) { return officer > kStock ? 144 + 3 * uint32_t(officer - kStock) : kNoWeapon; }
bool IsPlaceholder(int officer, const Weapon& w) { return officer > kStock && w == Weapon{PlaceholderRow(officer), 0, kNoElement, 0}; }

// The officers in the battle that was interrupted, if there is one.
bool InBattle(const Set& s, int officer) {
  bool interim = Get(s.file[kSave], kInterimAt) != 0;
  if (s.there[kGuests]) interim |= s.file[kGuests][kGuestInterimAt] != 0;
  if (!interim) return false;
  for (size_t p = 0; p < 2; ++p) {
    if (officer < kStock && Get(s.file[kSave], kPlayerAt[p]) == uint32_t(officer)) return true;  // 41 there: nobody, or see the notes
    for (int f : {kGuests, kGuests2})
      if (s.there[size_t(f)] && uint8_t(s.file[size_t(f)][kNotesAt + 1 + p]) == officer) return true;
  }
  return false;
}

Officer Parse(const Set& s, int officer) {
  Officer o;
  const Place at = PlaceOf(officer);
  if (!s.there[size_t(at.file)]) return o;
  const std::string& f = s.file[size_t(at.file)];
  o.skills = GetLong(f, at.at + kSkillsAt);
  o.experience = Get(f, at.at + kExperienceAt);
  const uint32_t level = Get(f, at.at + kLevelAt), equipped = Get(f, at.at + kEquippedAt);
  bool good = level < kTopLevel && o.experience <= kTopExperience && !(o.skills & ~kAllSkills) && Get(f, at.at + kNumberAt) == uint32_t(officer);
  o.level = good ? int(level) + 1 : 1;
  bool ended = false;
  for (int i = 0; i < kSlots; ++i) {
    Weapon w = WeaponAt(f, at.at, i);
    if (w.row == kNoWeapon) {
      ended = true;
      good &= w == Weapon{};
      continue;
    }
    good &= !ended;  // the game looks no further than the first free place
    if (i == 0 && IsPlaceholder(officer, w)) w.row = RowOf(officer, 0);
    o.weapons.push_back(w);
  }
  good &= equipped < o.weapons.size();
  o.equipped = good ? int(equipped) : 0;
  o.unlocked = f[at.at + kOpenAt] != 0;
  const bool open = o.unlocked || officer >= kStock;  // an added officer is there as soon as the content is
  o.state = !good ? State::kStrange : InBattle(s, officer) ? State::kInBattle : open ? State::kOpen : State::kLocked;
  return o;
}

std::string CheckSide(const std::string& s, size_t size, const char* magic, const char* name) {
  const std::string broken = std::string(name) + " is damaged, or of a version this launcher does not know. Nothing was changed. You can go back to a backup on the Saves page.";
  if (s.size() != size || std::memcmp(s.data(), magic, 8) || Get(s, 8) != 1 || Get(s, 12) != size || Get(s, size - 4) != OwnCrc(s)) return broken;
  return {};
}

void Understand(Set& s) {
  s.problem.clear();
  if (!s.there[kSave]) {
    s.problem = "There is no save yet. Start the game, save once, and close it again.";
    return;
  }
  if (s.file[kSave].size() != kSaveSize || Get(s.file[kSave], kVersionAt) != kSaveVersion) {
    s.problem = "save.dat is damaged, or of a version this launcher does not know. Nothing was changed. You can go back to a backup on the Saves page.";
    return;
  }
  if (s.problem.empty() && s.there[kPs2]) s.problem = CheckSide(s.file[kPs2], kPs2Size, "DW6PS2SV", kSaveFiles[kPs2]);
  if (s.problem.empty() && s.there[kGuests]) s.problem = CheckSide(s.file[kGuests], kGuestSize, "DW6GUEST", kSaveFiles[kGuests]);
  if (s.problem.empty() && s.there[kGuests2]) s.problem = CheckSide(s.file[kGuests2], kGuestSize, "DW6GUEST", kSaveFiles[kGuests2]);
  if (s.problem.empty() && s.there[kOutfits]) s.problem = CheckSide(s.file[kOutfits], kOutfitsSize, "DW6OUTFT", kSaveFiles[kOutfits]);
  if (!s.problem.empty()) return;
  for (int o = 0; o < kOfficers; ++o) s.officer[size_t(o)] = Parse(s, o);
}

// ---- the skill tree --------------------------------------------------------------------------------------------------------
struct Nodes {
  const uint8_t* at;
  const uint8_t* Node(int i) const { return at + i * 8; }
  bool Free(uint64_t had, int i) const {  // FUN_005b7d60: not learned, and at the start of the tree or next to a learned one
    if (had >> i & 1) return false;
    const uint8_t* n = Node(i);
    if (n[0] == 0xFF && n[1] == 0xFF && n[2] == 0xFF) return true;
    for (int k = 0; k < 3; ++k)
      if (n[k] != 0xFF && (had >> n[k] & 1)) return true;
    return false;
  }
  int Next(uint64_t had, uint64_t among) const {  // FUN_005b8710: where the game's cursor goes. -1: none
    int best = -1;
    for (int i = 0; i < kNodes; ++i) {
      if (!(among >> i & 1) || !Free(had, i)) continue;
      if (best < 0 || std::pair(Node(i)[6], Node(i)[7]) < std::pair(Node(best)[6], Node(best)[7])) best = i;
    }
    return best;
  }
};
constexpr size_t kTreeRow = kNodes * 8;

// ---- what a record may become ---------------------------------------------------------------------------------------------
// `at` in both files. Everything not named here must be the same.
std::string ForbiddenRecord(const Set& before, const Set& after, int officer) {
  const Place place = PlaceOf(officer);
  const std::string &a = before.file[size_t(place.file)], &b = after.file[size_t(place.file)];
  const size_t at = place.at;
  if (!std::memcmp(a.data() + at, b.data() + at, kRecord)) return {};
  const Officer was = Parse(before, officer);
  if (was.state != State::kOpen) return "an officer who cannot be edited was changed";
  std::string rest = a.substr(at, kRecord);
  for (const auto& [from, size] : {std::pair<size_t, size_t>{kSkillsAt, 8}, {kWeaponsAt, 16 * kSlots}, {kTitleAt, 4}, {kLevelAt, 4}, {kExperienceAt, 4}, {kEquippedAt, 4}})
    std::memcpy(rest.data() + from, b.data() + at + from, size);
  if (rest.compare(0, kRecord, b, at, kRecord)) return "something else in an officer's record was changed";

  const auto field = [&](const std::string& s, size_t off) { return Get(s, at + off); };
  const uint64_t skills = GetLong(b, at + kSkillsAt);
  if (skills != was.skills || field(a, kTitleAt) != field(b, kTitleAt) || field(a, kLevelAt) != field(b, kLevelAt) || field(a, kExperienceAt) != field(b, kExperienceAt)) {
    const uint32_t level = field(b, kLevelAt);
    if (level >= kTopLevel || level == field(a, kLevelAt)) return "the level is not one of 1 to 50, or its values changed without it";
    const int shown = int(level) + 1;
    if (skills & ~kAllSkills || std::popcount(skills) != int(level)) return "the skills do not fit the level";
    if (field(b, kExperienceAt) != ExperienceFor(shown)) return "the experience does not fit the level";
    if (field(b, kTitleAt) != TitleFor(officer, shown)) return "the title does not fit the level";
  }

  std::vector<Weapon> old = was.weapons;
  size_t count = 0;
  bool ended = false;
  for (int i = 0; i < kSlots; ++i) {
    const Weapon w = WeaponAt(b, at, i);
    if (w.row == kNoWeapon) {
      if (!(w == Weapon{})) return "a free place is not empty";
      ended = true;
      continue;
    }
    if (ended) return "there is a gap between the weapons";
    ++count;
    const Kind kind = KindOf(officer, w);
    const auto same = std::find(old.begin(), old.end(), w);
    if (kind != Kind::kOrdinary) {  // only what was there, each as often as it was there
      if (same == old.end()) return kind == Kind::kPrize ? "a mythic weapon can only be won in the game" : "a weapon is stronger than the game can make it";
      old.erase(same);
    }
  }
  for (const Weapon& w : old)
    if (KindOf(officer, w) == Kind::kPrize || KindOf(officer, w) == Kind::kUnknown) return "a weapon that was won in a challenge would be lost";
  if (!count) return "an officer needs a weapon";
  if (field(b, kEquippedAt) >= count) return "the weapon in hand is not there";
  return {};
}

// ---- building the new set -------------------------------------------------------------------------------------------------
bool Tied(const Set& s, int guests) { return s.there[size_t(guests)] && Get(s.file[size_t(guests)], kTieAt) == Crc(s.file[kSave]); }

// The side files with officers name the save.dat they belong to. One that did not fit before does not fit afterwards either:
// the overhaul ignores its notes about that other save.dat, and they must not become valid again.
void Retie(const Set& now, Set* out) {
  const uint32_t crc = Crc(out->file[kSave]);
  for (const int g : {kGuests, kGuests2}) {
    if (!now.there[size_t(g)]) continue;
    std::string& f = out->file[size_t(g)];
    if (Tied(now, g)) Put(f, kTieAt, crc);
    if (f != now.file[size_t(g)]) Put(f, kGuestSize - 4, OwnCrc(f));
  }
}

std::string Build(const Set& now, const Tree& tree, const std::vector<Change>& changes, Set* out) {
  *out = now;
  std::array<bool, kOfficers> done{};
  for (const Change& c : changes) {
    if (c.officer < 0 || c.officer >= kOfficers || done[size_t(c.officer)]) return "there is no such officer";
    done[size_t(c.officer)] = true;
    const Officer& was = now.officer[size_t(c.officer)];
    const bool level = c.level != 0 && c.level != was.level;
    const bool weapons = c.change_weapons && (c.weapons != was.weapons || c.equipped != was.equipped);
    if (!level && !weapons) continue;
    if (was.state != State::kOpen) return "this officer cannot be edited";
    const Place at = PlaceOf(c.officer);
    std::string& f = out->file[size_t(at.file)];
    if (level) {
      if (c.level < 1 || c.level > kTopLevel) return "the level goes from 1 to 50";
      if (!tree.Has(c.officer)) return "the skill tree of this officer was not found in the game folder";
      const uint64_t skills = SkillsFor(tree, c.officer, was.skills, c.level);
      std::memcpy(f.data() + at.at + kSkillsAt, &skills, sizeof skills);
      Put(f, at.at + kLevelAt, uint32_t(c.level - 1));
      Put(f, at.at + kExperienceAt, ExperienceFor(c.level));
      Put(f, at.at + kTitleAt, TitleFor(c.officer, c.level));
    }
    const std::vector<Weapon>& list = weapons ? c.weapons : was.weapons;
    if (list.empty() || list.size() > kSlots) return "an officer has one to eight weapons";
    if (std::any_of(list.begin(), list.end(), [](const Weapon& w) { return w.row == kNoWeapon; })) return "an empty place is no weapon";
    for (int i = 0; i < kSlots; ++i) PutWeapon(f, at.at, i, size_t(i) < list.size() ? list[size_t(i)] : Weapon{});
    if (weapons) Put(f, at.at + kEquippedAt, uint32_t(c.equipped));
  }
  Retie(now, out);
  Understand(*out);
  return out->problem;
}

// ---- writing ---------------------------------------------------------------------------------------------------------------
fs::path Fresh(const fs::path& folder, size_t i) { return folder / (std::string(kSaveFiles[i]) + ".new"); }

bool WriteFresh(const fs::path& path, const std::string& bytes) {
  const HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  DWORD put = 0;
  const bool ok = ::WriteFile(h, bytes.data(), DWORD(bytes.size()), &put, nullptr) && put == bytes.size() && FlushFileBuffers(h);
  CloseHandle(h);
  std::string back;
  return ok && ReadFile(path, back) && back == bytes;
}
bool Take(const fs::path& from, const fs::path& to) { return MoveFileExW(from.c_str(), to.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH) != 0; }

// All or nothing: the new files stand next to the old ones first, then take their places one after the other.
std::string WriteAll(const fs::path& folder, const Set& now, const Set& after, const std::function<bool()>& game_runs) {
  std::vector<size_t> list;
  for (size_t i = 0; i < 5; ++i)
    if (now.there[i] && after.file[i] != now.file[i]) list.push_back(i);
  const auto clean = [&] { for (size_t i : list) DeleteFileW(Fresh(folder, i).c_str()); };
  for (size_t i : list)
    if (!WriteFresh(Fresh(folder, i), after.file[i])) return clean(), std::string("Could not write ") + kSaveFiles[i] + ". Your saves were not changed.";
  if (game_runs()) return clean(), "The game was started in the meantime. Your saves were not changed.";
  size_t moved = 0;
  while (moved < list.size() && Take(Fresh(folder, list[moved]), folder / kSaveFiles[list[moved]])) ++moved;
  std::string failed = moved < list.size() ? kSaveFiles[list[moved]] : "";
  if (failed.empty()) {
    std::string back;
    for (size_t i : list)
      if (failed.empty() && (!ReadFile(folder / kSaveFiles[i], back) || back != after.file[i])) failed = kSaveFiles[i];
    if (failed.empty()) return {};
  }
  bool undone = true;
  for (size_t i = 0; i < moved; ++i) undone &= WriteFresh(Fresh(folder, list[i]), now.file[list[i]]) && Take(Fresh(folder, list[i]), folder / kSaveFiles[list[i]]);
  clean();
  return "Could not replace " + failed + (undone ? ". Your saves are as they were before." : ". Restore the newest backup on the Saves page to go back.");
}

// The state this program wrote last, and the backup from before its first change: changes in a row need one backup.
struct Last {
  fs::path folder, backup;
  std::array<std::string, 5> file;
} g_last;

// ---- the game's files -----------------------------------------------------------------------------------------------------
bool ReadPart(const fs::path& path, uint64_t at, size_t size, std::string* out) {
  std::ifstream in(path, std::ios::binary);
  out->assign(size, '\0');
  return in && in.seekg(std::streamoff(at)) && in.read(out->data(), std::streamsize(size));
}

// Not every officer of the game has a mod file: then the tree is entry 18 of the archive, stored as it is.
bool TreeFromArchive(const fs::path& game, std::string* out) {
  constexpr size_t kEntry = 18, kStep = 0x800;
  std::string index;
  if (!ReadPart(game / L"LINKDATA_UK.IDX", 0, (kEntry + 1) * 12, &index)) return false;
  uint64_t at = 0;
  for (size_t i = 0; i < kEntry; ++i) {  // {size, packed size or 0, 0}
    const uint32_t size = Get(index, i * 12), packed = Get(index, i * 12 + 4);
    at += (uint64_t(packed ? packed : size) + kStep - 1) / kStep * kStep;
  }
  return Get(index, kEntry * 12) == kStock * kTreeRow && !Get(index, kEntry * 12 + 4) && ReadPart(game / L"LINKDATA_UK.BIN", at, kStock * kTreeRow, out);
}
bool GoodTree(const std::string& t) {
  if (t.empty() || t.size() % kTreeRow) return false;
  for (size_t i = 0; i < t.size(); i += 8)
    for (size_t k = 0; k < 3; ++k)
      if (uint8_t(t[i + k]) >= kNodes && uint8_t(t[i + k]) != 0xFF) return false;
  return true;
}

// The 123 names of the game's weapons, from the pointer table of its program. Anything unexpected: none at all.
bool StockNames(const fs::path& exe, std::array<std::array<std::string, 4>, kOfficers>* names) {
  constexpr uint32_t kTable = 0x750558, kCount = 3 * kStock;
  std::string f;
  if (!ReadFile(exe, f) || f.size() < 0x1000 || f.compare(0, 2, "MZ")) return false;
  const uint32_t pe = Get(f, 0x3C);
  if (pe > 0x800 || f.compare(pe, 4, std::string("PE\0\0", 4))) return false;
  const uint32_t sections = Get(f, pe + 4) >> 16, optional = Get(f, pe + 20) & 0xFFFF, base = Get(f, pe + 24 + 28);
  if (sections > 40 || optional > 0x200) return false;
  const auto offset = [&](uint32_t address, uint32_t size) -> size_t {
    for (uint32_t i = 0; i < sections; ++i) {
      const size_t at = pe + 24 + optional + 40 * i;
      const uint64_t start = uint64_t(base) + Get(f, at + 12), bytes = Get(f, at + 16), from = Get(f, at + 20);
      if (address >= start && uint64_t(address) + size <= start + bytes && from + bytes <= f.size()) return size_t(from + address - start);
    }
    return 0;
  };
  const size_t table = offset(kTable, kCount * 4);
  if (!table) return false;
  std::vector<std::string> found;
  for (uint32_t i = 0; i < kCount; ++i) {
    const size_t at = offset(Get(f, table + i * 4), 2);
    std::string text;
    for (size_t k = at; at && k < f.size() && f[k] && text.size() < 48; ++k) text += f[k];
    if (text.empty() || text.size() >= 48 || std::any_of(text.begin(), text.end(), [](char c) { return uint8_t(c) < 32 || uint8_t(c) > 126; })) return false;
    found.push_back(text);
  }
  for (size_t i = 0; i < found.size(); ++i) (*names)[i / 3][i % 3] = found[i];
  return true;
}

// weapon.bin of a moveset or an added officer (docs/content_contract.md): four names of 32 characters.
bool NamesFile(const fs::path& path, std::array<std::string, 4>* names) {
  std::string f;
  if (!ReadFile(path, f) || (f.size() != 168 && f.size() != 192) || f.compare(0, 4, "DW6W") || Get(f, 4) != 1) return false;
  std::array<std::string, 4> out;
  for (size_t i = 0; i < 4; ++i) {
    const std::string field = f.substr(40 + i * 32, 32);
    out[i] = field.substr(0, field.find('\0'));
    if (out[i].empty() || out[i].size() == 32) return false;
  }
  *names = out;
  return true;
}

}  // namespace

// ---- weapons ----------------------------------------------------------------------------------------------------------------
uint32_t RowOf(int officer, int rank) { return (officer < kStock ? uint32_t(officer) : kAddedNames[officer - kStock].group) * 3 + uint32_t(rank); }
int RankOf(int officer, const Weapon& w) {
  const uint32_t first = RowOf(officer, 0);
  return w.row >= first && w.row < first + 3 ? int(w.row - first) : -1;
}
int CountAttributes(const Weapon& w) { return std::popcount(w.attributes & kKnownBits); }

Kind KindOf(int officer, const Weapon& w) {
  if (w.row == kNoWeapon) return Kind::kNone;
  if ((w.attributes & kHigh) == kPrizeMark) return Kind::kPrize;
  if (RankOf(officer, w) < 0 || w.element > kNoElement || w.attributes & ~kKnownBits) return Kind::kUnknown;
  if (w.bonus > MostBonus(RankOf(officer, w)) || CountAttributes(w) > kMostAttributes || (w.attributes & kMysticSeal && w.element == kNoElement)) return Kind::kBeyond;
  return Kind::kOrdinary;
}
int AttackOf(int officer, const Weapon& w) {
  const int rank = RankOf(officer, w);
  const uint32_t most = KindOf(officer, w) == Kind::kPrize ? 150 : 100;
  return int(std::min(most, uint32_t(kBaseAttack[rank < 0 ? 0 : rank]) + std::min(w.bonus, 1000u)));
}
Weapon MakeOrdinary(int officer, Weapon w) {
  if (KindOf(officer, w) != Kind::kBeyond) return w;
  w.bonus = std::min(w.bonus, MostBonus(RankOf(officer, w)));
  if (w.element == kNoElement) w.attributes &= ~kMysticSeal;
  for (int i = kAttributes - 1; i >= 0 && CountAttributes(w) > kMostAttributes; --i) w.attributes &= ~(1u << i);
  return w;
}

// ---- levels ----------------------------------------------------------------------------------------------------------------
uint32_t ExperienceFor(int level) {  // table at 0x70EB6C: what the level before needs to end
  if (level <= 1) return 0;
  const uint32_t n = uint32_t(level) - 1;
  if (level >= kTopLevel) return kTopExperience;
  return n <= 16 ? n * 1000 : n <= 32 ? 16000 + (n - 16) * 2000 : 48000 + (n - 32) * 3000;
}

bool Tree::Has(int officer) const { return officer >= 0 && nodes.size() >= size_t(officer + 1) * kTreeRow; }

uint64_t SkillsFor(const Tree& tree, int officer, uint64_t had, int level) {
  if (!tree.Has(officer)) return had;
  const Nodes nodes{reinterpret_cast<const uint8_t*>(tree.nodes.data()) + size_t(officer) * kTreeRow};
  const int want = std::clamp(level, 1, kTopLevel) - 1;
  had &= kAllSkills;
  uint64_t now = had;
  if (std::popcount(had) > want) {  // from the start again, but only through skills the officer had
    now = 0;
    for (int next; std::popcount(now) < want && (next = nodes.Next(now, had)) >= 0;) now |= 1ull << next;
  }
  for (int next; std::popcount(now) < want && (next = nodes.Next(now, kAllSkills)) >= 0;) now |= 1ull << next;
  return now;
}

// ---- reading and writing ---------------------------------------------------------------------------------------------------
const char* KeyOf(int officer) { return officer < 0 || officer >= kOfficers ? "" : officer < kStock ? kStockNames[officer].key : kAddedNames[officer - kStock].key; }

Set Read(const fs::path& folder) {
  Set s;
  for (size_t i = 0; i < 5; ++i) {
    if (!Exists(folder / kSaveFiles[i])) continue;
    s.there[i] = true;
    if (!ReadFile(folder / kSaveFiles[i], s.file[i])) return s.problem = std::string(kSaveFiles[i]) + " could not be read. Nothing was changed.", s;
  }
  Understand(s);
  return s;
}

std::string Forbidden(const Set& before, const Set& after) {
  const auto size = [&](size_t i) { return after.there[i] == before.there[i] && after.file[i].size() == before.file[i].size(); };
  for (size_t i = 0; i < 5; ++i)
    if (!size(i)) return "a file has another size";
  if (after.file[kPs2] != before.file[kPs2] || after.file[kOutfits] != before.file[kOutfits]) return "a file was changed that the editor has no business with";
  Set known = before;  // not what the caller says about it
  Understand(known);
  if (!known.problem.empty()) return "the saves are damaged";
  for (int o = 0; o < kOfficers; ++o)
    if (known.there[size_t(PlaceOf(o).file)])
      if (const std::string why = ForbiddenRecord(known, after, o); !why.empty()) return why;
  // Everything outside the officers' records.
  const size_t end = kRecordsAt + kStock * kRecord;
  if (after.file[kSave].compare(0, kRecordsAt, before.file[kSave], 0, kRecordsAt) || after.file[kSave].compare(end, std::string::npos, before.file[kSave], end, std::string::npos))
    return "something in save.dat was changed that the editor has no business with";
  for (const int g : {kGuests, kGuests2}) {
    if (!before.there[size_t(g)]) continue;
    const std::string &a = before.file[size_t(g)], &b = after.file[size_t(g)];
    const int mine = std::min(kPerFile, kOfficers - kFirstOf[g == kGuests2]);
    const size_t last = kGuestRecordsAt + size_t(mine) * kRecord;
    if (a.compare(0, kTieAt, b, 0, kTieAt) || a.compare(kTieAt + 4, kGuestRecordsAt - kTieAt - 4, b, kTieAt + 4, kGuestRecordsAt - kTieAt - 4) || a.compare(last, kGuestSize - 4 - last, b, last, kGuestSize - 4 - last))
      return "something about the added officers was changed that the editor has no business with";
    if (Get(b, kTieAt) != (Tied(before, g) ? Crc(after.file[kSave]) : Get(a, kTieAt))) return "the added officers would not fit the save any more";
    if (Get(b, kGuestSize - 4) != OwnCrc(b)) return "a checksum is wrong";
  }
  return {};
}

namespace {
Outcome Commit(const Folders& folders, const Set& now, const Set& after, const char* note, const std::function<bool()>& game_runs);
}
Outcome Save(const Folders& folders, const Set& seen, const Tree& tree, const std::vector<Change>& changes, const std::function<bool()>& game_runs) {
  const auto no = [](std::string why) { return Outcome{false, false, std::move(why), {}}; };
  if (game_runs()) return no("The game is running. Close it first.");
  const Set now = Read(folders.saves);
  if (!now.problem.empty()) return no(now.problem);
  if (now.there != seen.there || now.file != seen.file) return no("Your saves have changed since they were shown here. Nothing was written: look at them again.");
  Set after;
  if (const std::string why = Build(now, tree, changes, &after); !why.empty()) return no("Nothing was changed: " + why + ".");
  if (const std::string why = Forbidden(now, after); !why.empty()) return no("Nothing was changed: " + why + ".");
  return Commit(folders, now, after, "before changing officers", game_runs);
}

namespace {
Outcome Commit(const Folders& folders, const Set& now, const Set& after, const char* note, const std::function<bool()>& game_runs) {
  const auto no = [](std::string why) { return Outcome{false, false, std::move(why), {}}; };
  if (after.file == now.file) return {true, false, "There was nothing to change.", {}};
  fs::path backup;
  if (g_last.folder == folders.saves && g_last.file == now.file && Exists(g_last.backup / L"save.dat")) {
    backup = g_last.backup;
  } else {
    std::string text;
    // No kind, like a backup by hand: PruneBackups never deletes it, and it takes no place of those made before a start.
    if (!BackUpSaves(folders, note, "", &text, &backup)) return no(text + " Nothing was changed.");
    // The backup is a copy of the disk: if that is not what was looked at, somebody else is writing there.
    for (size_t i = 0; i < 5; ++i) {
      std::string copy;
      if (now.there[i] && (!ReadFile(backup / kSaveFiles[i], copy) || copy != now.file[i])) return no("Your saves changed while they were copied. Nothing was written: try again.");
    }
  }
  if (const std::string why = WriteAll(folders.saves, now, after, game_runs); !why.empty()) return {false, false, why, backup};
  g_last = {folders.saves, backup, after.file};
  return {true, true, "Saved. Your saves from before are in the backup " + PathText(backup), backup};
}
}  // namespace

#include "save_ps2.inc"  // progress from the PlayStation 2

// ---- the game folder ------------------------------------------------------------------------------------------------------
GameFiles ReadGame(const fs::path& game, const Ini& ini) {
  GameFiles g;
  static const char* const kPlain[4] = {"Standard weapon", "Strength weapon", "Skill weapon", "Mythic weapon"};
  for (auto& names : g.names)
    for (size_t i = 0; i < 4; ++i) names[i] = kPlain[i];
  if (game.empty() || !Exists(game / L"DW6_WIN.exe")) return g.problem = "Choose the game folder under Your games first: the skill trees and the names of the weapons are read from there.", g;
  const fs::path mods = game / L"mods";
  if (!ReadFile(mods / L"ui" / L"skill_tree.bin", g.tree.nodes) || !GoodTree(g.tree.nodes) || !g.tree.Has(kStock - 1))
    if (!TreeFromArchive(game, &g.tree.nodes) || !GoodTree(g.tree.nodes)) g.tree.nodes.clear(), g.problem = "The skill trees were not found in the game folder, so the levels cannot be changed.";
  StockNames(game / L"DW6_WIN.exe", &g.names);
  for (int o = 0; o < kStock; ++o) g.names[size_t(o)][3] = kStockNames[o].mythic;
  for (const Ps2Names& n : kPs2Names)
    if (Exists(mods / L"action" / L"weapon" / L"model" / n.model))
      for (size_t i = 0; i < 3; ++i) g.names[size_t(n.officer)][i] = n.names[i];
  for (int o = kStock; o < kOfficers; ++o) {
    const AddedNames& n = kAddedNames[o - kStock];
    for (size_t i = 0; i < 4; ++i) g.names[size_t(o)][i] = n.names[i];
    std::array<std::string, 4> own;
    if (NamesFile(mods / L"guests" / n.key / L"weapon.bin", &own)) {
      if (o == kStock) own[3] = n.names[3];  // the overhaul names Meng Huo's itself
      g.names[size_t(o)] = own;
    }
  }
  for (int o = 0; o < kOfficers; ++o) {  // a moveset brings the names of its weapon
    std::string set = ini.Get("Movesets", KeyOf(o));
    std::transform(set.begin(), set.end(), set.begin(), [](char c) { return c >= 'A' && c <= 'Z' ? char(c + 32) : c; });
    if (set.empty() || set == "stock" || set.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_-") != std::string::npos) continue;
    const fs::path folder = mods / L"movesets" / KeyOf(o) / set;
    Ini about;
    about.Load(folder / L"set.ini");
    if (std::atoi(about.Get("Set", "version").c_str()) == 1) NamesFile(folder / L"weapon.bin", &g.names[size_t(o)]);
  }
  return g;
}

}  // namespace save_edit
