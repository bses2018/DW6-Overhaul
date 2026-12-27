// More than two outfits per officer ([Content] extra_outfits, docs/re/more_outfits.md).
//
// Outfits 1 and 2 are the game's own. Slots 3-9 are pairs of files, mods\outfits\<officer, 2 digits>\<slot>\body.g1m
// and texture.g1t. The outfit button goes through all that exist and are unlocked. An extra outfit changes the look
// only: weapon, moves, voice, name and portrait stay the officer's.
//
// The game never learns about them. The officer record (and with it the save), the flow object and the unit keep the
// stock officer and outfit 0 or 1, the last stock choice. The extra choice is in g_choice and in save_outfits.dat
// next to the save. An extra body is a second entry in the game's resource banks, under a key of our own (Key below),
// and the places that look bodies and textures up ask us first.
//
// An added officer (slot42_guests.h) has his extra outfits in his own folder, by look: kLooks. He is told by his officer
// number everywhere but in the unit, which has his model.
//
// The transformation in battle ([Content] transform; more_outfits.md 13) is at the end of the lookups: a player in outfit
// 1 or 2 wears his evolved look while a Musou attack or a Tome runs.
#include "game/extra_outfits.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/evolved_aura.h"
#include "game/game.h"
#include "game/king_horses.h"
#include "game/outfit_files.h"
#include "game/ps2content.h"
#include "game/slot42.h"
#include "game/slot42_content.h"
#include "game/transform_clip.h"

namespace dw6::game {
namespace {

constexpr int kFirstExtra = 3;
constexpr uint32_t kRecOutfit = 0x8C, kRecLevel = 0x94;  // in an officer record; the level counts from 0
constexpr uintptr_t kFlow = 0x775018;                    // both players' records, their officers at +0x69C
constexpr uint32_t kFlowOfficer = 0x69C, kSaveRecords = 0xB58;

constexpr uintptr_t kLoadPlayers = 0x4EEAB0, kLoadPreview = 0x4EED40, kFindBody = 0x50B3C0, kFindTexture = 0x4FFC90;
constexpr uintptr_t kStartPreview = 0x5003E0, kDrawDiamonds = 0x56D7A0;
constexpr uintptr_t kMirageOwner = 0x4D6FE0;
constexpr uintptr_t kAborted = 0x402B70, kStopGame = 0x402C20, kFreeGame = 0x402C70;

template <typename T>
T& At(uintptr_t address) {
  return *reinterpret_cast<T*>(address);
}

bool Enabled() { return config::Get().extra_outfits != 0; }

// ---- which outfits there are ------------------------------------------------------------------------------------
constexpr int kOfficers = kStockOfficers + kMaxGuests, kChoices = 64;
std::atomic<uint32_t> g_there[kOfficers];  // bit n: slot n has files, and nothing wrong was found in them
bool g_one_colour[kMaxGuests];  // his two stock outfits have the same texture: the second is not offered
// 3-9, or 0: the stock outfit of the record. All bytes of the file, also of officers who are off or unknown to this
// version, so that they are still there when it is written again. The last byte is no officer's: kTurnedNoted.
std::atomic<uint8_t> g_choice[kChoices];

bool Known(int officer) { return (officer >= 0 && officer < kStockOfficers) || Slot42GuestActive(officer); }
int OfficerOfModel(int model) {  // -1: no officer
  const int officer = model < kStockOfficers ? model : OfficerOf(model - kFirstModel);
  return (model < kStockOfficers || model >= kFirstModel) && Known(officer) ? officer : -1;
}

// The looks of the added officers, by slot as with the stock officers. Outfits 1 and 2 are body.g1m and costume_a/_b in
// his folder. `other`: what the slot has when the first folder is not there. Jiang Wei and Da Qiao wear the look of Dynasty
// Warriors 7 as outfits 1 and 2 (it is the one of Strikeforce 2, which their transformation starts from), and that of Dynasty
// Warriors 6 as the sixth. In kits from before 2026-12-26 it was the other way round, with a folder dw7.
struct Look {
  int slot;
  const wchar_t *folder, *other;
};
constexpr Look kLooks[] = {{3, L"dw3"}, {4, L"dw4"}, {5, L"dw5"}, {6, L"dw7", L"dw6"}, {7, L"dw8"}, {8, L"evolved"}};
constexpr int kTurned[] = {43, 44};  // the officers whose outfits changed places

bool Exists(const std::wstring& file) {
  const DWORD a = GetFileAttributesW(file.c_str());
  return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

std::wstring GuestFolder(int officer) {
  return config::GameDir() + L"mods\\guests\\" + kGuestTable[officer - kStockOfficers].folder + L"\\";
}

// Empty: an added officer has no such slot.
std::wstring Folder(int officer, int slot) {
  if (officer >= kStockOfficers) {
    for (const Look& l : kLooks) {
      if (l.slot != slot) continue;
      const std::wstring looks = GuestFolder(officer) + L"outfits\\", folder = looks + l.folder + L"\\";
      return l.other && !Exists(folder + L"body.g1m") ? looks + l.other + L"\\" : folder;
    }
    return {};
  }
  wchar_t name[40];
  swprintf_s(name, L"mods\\outfits\\%02d\\%d\\", officer, slot);
  return config::GameDir() + name;
}

bool SameFile(const std::wstring& a, const std::wstring& b) {
  std::ifstream one(a, std::ios::binary | std::ios::ate), two(b, std::ios::binary | std::ios::ate);
  if (!one || !two || one.tellg() != two.tellg()) return false;
  one.seekg(0), two.seekg(0);
  std::vector<char> x(0x10000), y(x.size());
  while (one.read(x.data(), x.size()), two.read(y.data(), y.size()), one.gcount() == two.gcount()) {
    if (std::memcmp(x.data(), y.data(), static_cast<size_t>(one.gcount()))) return false;
    if (!one) return one.eof();
  }
  return false;
}

void FindFiles() {
  int outfits = 0, officers = 0;
  int guests = 0;
  for (int o = 0; o < kOfficers; ++o) {
    uint32_t there = 0;
    if (!Known(o)) continue;
    if (o >= kStockOfficers) {
      bool& one = g_one_colour[o - kStockOfficers];
      one = SameFile(GuestFolder(o) + L"costume_a.g1t", GuestFolder(o) + L"costume_b.g1t");
      if (one) LOG("extra_outfits: officer %d has one colour, no second outfit", o);
    }
    for (int slot = kFirstExtra; slot <= kMaxOutfits; ++slot) {
      const std::wstring folder = Folder(o, slot);
      if (folder.empty()) continue;
      const bool body = Exists(folder + L"body.g1m"), texture = Exists(folder + L"texture.g1t");
      if (body != texture)
        LOG("extra_outfits: officer %d, outfit %d has no %s, left out", o, slot, body ? "texture.g1t" : "body.g1m");
      if (body && texture) there |= 1u << slot, ++(o < kStockOfficers ? outfits : guests);
    }
    g_there[o] = there;
    officers += there != 0 && o < kStockOfficers;
  }
  LOG("extra_outfits: %d extra outfits for %d officers in mods\\outfits", outfits, officers);
  if (guests) LOG("extra_outfits: %d extra outfits for the added officers", guests);
}

bool Unlocked(int slot, uint32_t level) {  // level from 0, as in the record
  static constexpr uint8_t kLevel[kMaxOutfits] = {1, 5, 10, 15, 20, 25, 30, 40, 50};
  if (slot == 1) return true;
  const uint32_t rule = Enabled() ? config::Get().outfit_unlock : 2;
  return rule == 1 || level + 1 >= (rule == 0 ? kLevel[slot - 1] : 25u);
}

// ---- the choice and its file ------------------------------------------------------------------------------------
#pragma pack(push, 1)
struct ChoiceFile {
  char magic[8];  // "DW6OUTFT"
  uint32_t version, size;
  // By officer; versions with 8 outfits wrote the same, up to 8. A version before the added officers' outfits reads the
  // first 41 and writes the others as 0.
  uint8_t choice[kChoices];
  uint32_t crc;        // of every byte before this field
};
#pragma pack(pop)

// Who had chosen the look of Dynasty Warriors 7 keeps it, where it is now outfit 1. A bit in the last byte of the file tells that
// an officer's choice is one of the present order. It is written with the next choice; until then this comes to the same again.
constexpr int kTurnedNoted = kChoices - 1;
void TurnChoices() {
  for (size_t i = 0; i < std::size(kTurned); ++i) {
    const int o = kTurned[i];
    const uint8_t bit = static_cast<uint8_t>(1 << i);
    if (g_choice[kTurnedNoted] & bit || !Exists(GuestFolder(o) + L"body.g1m") || Exists(GuestFolder(o) + L"outfits\\dw7\\body.g1m")) continue;
    g_choice[kTurnedNoted] |= bit;
    if (g_choice[o] == 6) {
      g_choice[o] = 0;
      LOG("extra_outfits: officer %d keeps his look, which was outfit 6 and is outfit 1 now", o);
    }
  }
}

void ReadChoices() {
  const std::wstring path = SaveFolderFile(L"save_outfits.dat");
  const HANDLE h = path.empty() ? INVALID_HANDLE_VALUE
                                : CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return;  // nobody has chosen one yet
  ChoiceFile f = {};
  LARGE_INTEGER size = {};
  DWORD got = 0;
  const bool ok = GetFileSizeEx(h, &size) && size.QuadPart == sizeof f && ReadFile(h, &f, sizeof f, &got, nullptr) &&
                  got == sizeof f && std::memcmp(f.magic, "DW6OUTFT", 8) == 0 && f.version == 1 && f.size == sizeof f &&
                  f.crc == SaveCrc32(&f, offsetof(ChoiceFile, crc));
  CloseHandle(h);
  if (!ok) {
    LOG("extra_outfits: save_outfits.dat is damaged, everyone wears a stock outfit");
    return;
  }
  for (int o = 0; o < kChoices; ++o) g_choice[o] = f.choice[o];
}

void WriteChoices() {
  ChoiceFile f = {};
  std::memcpy(f.magic, "DW6OUTFT", 8);
  f.version = 1;
  f.size = sizeof f;
  for (int o = 0; o < kChoices; ++o) f.choice[o] = g_choice[o];
  f.crc = SaveCrc32(&f, offsetof(ChoiceFile, crc));
  const std::wstring path = SaveFolderFile(L"save_outfits.dat"), tmp = path + L".tmp";
  bool ok = false;
  const HANDLE h = path.empty() ? INVALID_HANDLE_VALUE
                                : CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  if (h != INVALID_HANDLE_VALUE) {
    DWORD put = 0;
    ok = WriteFile(h, &f, sizeof f, &put, nullptr) && put == sizeof f;
    CloseHandle(h);
    ok = ok && MoveFileExW(tmp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING);
  }
  static bool s_failed = false;
  if (!ok && !s_failed) LOG("extra_outfits: save_outfits.dat cannot be written (%lu), the choice is lost at exit", GetLastError());
  s_failed = !ok;
}

// ---- records ----------------------------------------------------------------------------------------------------
// The officer of a live record: in the added officers' table, in the save, or a player's copy. -1: nobody.
int OfficerOfRecord(uintptr_t rec) {
  const auto in = [rec](uintptr_t base, int count) {
    const uintptr_t at = rec - base;
    return rec >= base && at % kOfficerRecord == 0 && at / kOfficerRecord < static_cast<uint32_t>(count)
               ? static_cast<int>(at / kOfficerRecord) : -1;
  };
  if (const uint8_t* own = Slot42Records())
    if (const int o = in(reinterpret_cast<uintptr_t>(own), kOfficers); o >= 0) return Known(o) ? o : -1;
  if (const int o = in(addr::OptionsSingleton + kSaveRecords, kStockOfficers); o >= 0) return o;
  for (int p = 0; p < 2; ++p)
    if (const uint32_t o = At<uint32_t>(kFlow + kFlowOfficer + 4 * p);
        rec == kFlow + p * kOfficerRecord && Known(static_cast<int>(o)))
      return static_cast<int>(o);
  return -1;
}

uintptr_t RecordOf(int officer) {
  const uint8_t* own = Slot42Records();
  return (own ? reinterpret_cast<uintptr_t>(own) : addr::OptionsSingleton + kSaveRecords) + officer * kOfficerRecord;
}

// The extra outfit the officer wears, or 0 for the stock outfit in the record.
int Worn(int officer, uintptr_t rec) {
  if (!Enabled() || !Known(officer)) return 0;
  const int slot = g_choice[officer];
  return slot >= kFirstExtra && slot <= kMaxOutfits && g_there[officer] >> slot & 1 && Unlocked(slot, At<uint32_t>(rec + kRecLevel)) ? slot : 0;
}

OutfitRow RowOf(int officer, uintptr_t rec) {
  OutfitRow row = {0, kMaxOutfits, {}};
  const uint32_t level = At<uint32_t>(rec + kRecLevel);
  const bool one = Enabled() && officer >= kStockOfficers && Known(officer) && g_one_colour[officer - kStockOfficers];
  const uint32_t there = (one ? 2 : 6) | (Enabled() && Known(officer) ? g_there[officer].load() : 0);
  const int worn = Worn(officer, rec);
  const uint32_t now = worn ? worn : one ? 1 : At<uint32_t>(rec + kRecOutfit) + 1;
  for (int slot = 1; slot <= kMaxOutfits; ++slot) {
    if (!(there >> slot & 1) || !Unlocked(slot, level)) continue;
    if (static_cast<uint32_t>(slot) == now) row.chosen = row.count;
    row.slot[row.count++] = static_cast<uint8_t>(slot);
  }
  return row;
}

// The outfit button: on to the next outfit there is. Returns what belongs into the record, 0 or 1.
uint32_t Step(uintptr_t rec) {
  const int officer = OfficerOfRecord(rec);
  const OutfitRow row = RowOf(officer, rec);
  const int next = row.slot[row.chosen == kMaxOutfits ? 0 : (row.chosen + 1) % row.count];
  const uint32_t stock = At<uint32_t>(rec + kRecOutfit);
  const uint8_t extra = next >= kFirstExtra ? static_cast<uint8_t>(next) : 0;
  if (officer >= 0 && Enabled() && g_choice[officer].exchange(extra) != extra) WriteChoices();
  return extra ? (stock < 2 ? stock : 0) : next - 1;
}

// ---- resource banks ---------------------------------------------------------------------------------------------
enum Part : uint32_t { kBody, kTexture };
// Stock keys are model and texture numbers below 0x100, and the banks compare all 32 bits.
constexpr uint32_t Key(uint32_t officer, uint32_t slot, uint32_t part) {
  return 0x44570000 + officer * 0x100 + slot * 0x10 + part;
}

struct Entry {
  void* resource;
  uint32_t key;   // ~0: free
  uint32_t size;  // bit 31: converted
};
struct Bank {
  void* const* vtable;  // [1]: file -> resource
  int32_t capacity, count;
  Entry* entries;
  uint32_t flags;
};
struct Banks {
  Bank body, texture;
};
static_assert(sizeof(Bank) == 0x14);

Entry* Find(const Bank& b, uint32_t key) {
  for (int i = 0; b.entries && i < b.capacity; ++i)
    if (b.entries[i].key == key) return &b.entries[i];
  return nullptr;
}

void* Resource(const Bank& b, uint32_t key) {
  const Entry* e = Find(b, key);
  return e && e->size >> 31 ? e->resource : nullptr;
}

// Has the bank turn a file into a resource and keeps it under `key`, as FUN_004F0A50 and FUN_004F0B10 do. They would
// keep a failed file as an entry without a resource, and the game falls over that when it empties the bank. The file
// stays ours; the resource holds no pointer into it (the game's own files are freed inside the same call).
void* Add(Bank& b, uint32_t key, OutfitFile& file) {
  Entry* e = Find(b, ~0u);
  if (!e) return nullptr;
  void* resource = reinterpret_cast<void*(__thiscall*)(Bank*, void*, uint32_t, uint32_t, uint32_t)>(b.vtable[1])(
      &b, file.data.get(), file.size, 0, key);
  if (!resource) return nullptr;
  *e = {resource, key, file.size | 0x80000000};
  ++b.count;
  return resource;
}

// Lets the main thread wait while the preview's loader thread makes resources, as the stock loader does at 0x4EEE17.
struct GameStopped {
  const bool on;
  explicit GameStopped(bool preview) : on(preview) {
    if (on) reinterpret_cast<void (*)()>(kStopGame)();
  }
  ~GameStopped() {
    if (on) reinterpret_cast<void (*)()>(kFreeGame)();
  }
};

// What the game does to the textures of a player's body: the flags of FUN_004EF8B0, the bias of FUN_004EEAB0.
void SetUpTexture(void* resource) {
  const auto r = reinterpret_cast<uintptr_t>(resource);
  for (int i = 0; i < At<int32_t>(r + 8); ++i) {
    const uintptr_t t = At<uintptr_t>(At<uintptr_t>(r + 0x10) + 4 * i);
    At<uint16_t>(t + 8) = (At<uint16_t>(t + 8) & 0xFF11) | 0x11;
    At<float>(t + 0x10) = At<float>(0x7266F0);
  }
}

// Puts files into the banks, under `key` and key + kTexture. Null if both are there, else what went wrong.
const char* AddBoth(Banks& banks, uint32_t key, OutfitFiles& files) {
  if (!Add(banks.body, key + kBody, files.body)) return "the game refused body.g1m";
  void* texture = Add(banks.texture, key + kTexture, files.texture);
  if (!texture) return "the game refused texture.g1t";
  SetUpTexture(texture);
  return nullptr;
}

const char* Load(Banks& banks, int officer, int slot, bool preview) {
  if (Resource(banks.body, Key(officer, slot, kBody)) && Resource(banks.texture, Key(officer, slot, kTexture)))
    return nullptr;
  OutfitFiles files;  // read here, on the loading thread, and only then is the game stopped for a moment
  if (const char* bad = ReadOutfit(Folder(officer, slot), files)) {
    g_there[officer] &= ~(1u << slot);  // until the next start
    return bad;
  }
  const GameStopped stopped(preview);
  return AddBoth(banks, Key(officer, slot, 0), files);
}

// ---- the Demonic Red Hare and Matsukaze ---------------------------------------------------------------------------
// An outfit for a horse: he keeps the number of the Red Hare King's model and is told by a colour (king_horses.h).
constexpr uint32_t HorseKey(const HorseLook& look) { return 0x44580000 | static_cast<uint32_t>(&look - kHorseLooks) << 4; }
constexpr uintptr_t kPlayerUnits = 0x76AC28 + 0x1D1 * 0x48;  // the players' rows of the unit table

const HorseLook* LookOf(uintptr_t row_or_unit, uint32_t model, uint32_t colour) {
  if (At<uint8_t>(row_or_unit + model) != kRedHareModel) return nullptr;
  for (const HorseLook& look : kHorseLooks)
    if (At<uint8_t>(row_or_unit + colour) == look.colour) return &look;
  return nullptr;
}

void LoadHorse(Banks& banks, int players, const HorseLook& look) {
  bool ridden = false;
  for (int i = 0; i < players; ++i)  // on foot the unit names no row, and the row is still that of the battle before
    ridden |= At<int>(kPlayerUnits + 0x48 * i + 0x40) == 11 + i && LookOf(kPlayerHorseRows + 14 * i, 0, 1) == &look;
  const uint32_t key = HorseKey(look);
  if (!ridden || (Resource(banks.body, key + kBody) && Resource(banks.texture, key + kTexture))) return;
  const std::wstring folder = config::GameDir() + L"mods\\horses\\" + look.folder + L"\\";
  if (!Exists(folder + L"body.g1m")) {
    LOG("king horses: no mods\\horses\\%ls, %s looks like the Red Hare King", look.folder, look.name);
    return;
  }
  OutfitFiles files;
  const char* bad = ReadOutfit(folder, files, kHorseJoints);
  if (!bad) bad = AddBoth(banks, key, files);
  LOG("king horses: %s, own look: %s (banks %d/%d, %d/%d)", look.name, bad ? bad : "loaded", banks.body.count,
      banks.body.capacity, banks.texture.count, banks.texture.capacity);
}

// ---- battle -----------------------------------------------------------------------------------------------------
int g_battle[2];  // what each player wears in this battle

// The transformation of a player in outfit 1 or 2. `on` is the only thing that says which body he has: the lookups below
// and the auras go by it, and OnDrawObject changes a draw object that does not have that body.
struct Transformation {
  bool ready;  // his evolved body and its texture lie in the banks beside the stock pair
  bool on;
  int left;  // ticks he stays evolved after the last tick of the attack
  MusouWatch musou;
  // transform = 3: called up with the Musou button, before the Musou attack itself
  enum Stage { kWaiting, kTurning, kChanged } stage;
  int ticks;      // since the button
  bool seen;      // kTurning: the animation has begun; kChanged: the Musou attack has
  bool released;  // the button has been up since: only then it starts the attack
};
Transformation g_transform[2];
bool g_transform_hook = false;

int WornNow(int player) { return g_transform[player].on ? kEvolvedSlot : g_battle[player]; }

uint32_t ArenaFree() {  // of the game's memory in battle (docs/engine_fixes.md 2.4)
  const uintptr_t arena = At<uintptr_t>(0x75C3F0);
  return arena ? At<uint32_t>(arena + 0x10) : ~0u;
}

// Never in place of anything: a battle's own bodies are all there before this runs, and it needs room to spare.
void LoadTransformation(Banks& banks, int player, int officer, uint32_t level) {
  constexpr uint32_t kNeeded = 16 << 20;  // about ten times what a pair takes
  const auto& s = config::Get();
  if (!s.transform || !g_transform_hook || !Known(officer)) return;
  const char* bad = nullptr;
  if (!(g_there[officer] >> kEvolvedSlot & 1)) bad = "no files of his evolved look (outfit 8)";
  else if (level + 1 < s.transform_level) bad = "below transform_level";
  else if (ArenaFree() < kNeeded) bad = "not enough free memory";
  else bad = Load(banks, officer, kEvolvedSlot, false);
  g_transform[player].ready = !bad;
  LOG("transform: player %d, officer %d: %s (banks %d/%d, %d/%d, %u KB free)", player + 1, officer,
      bad ? bad : "evolved look loaded", banks.body.count, banks.body.capacity, banks.texture.count, banks.texture.capacity,
      ArenaFree() >> 10);
}

// Runs when the preparation screen closes, so a choice made there counts (FUN_0040ACA0, 0x40ACBC).
void __stdcall LoadPlayers(Banks* banks, int players) {
  reinterpret_cast<void(__stdcall*)(Banks*, int)>(kLoadPlayers)(banks, players);
  for (int i = 0; i < 2; ++i) {
    g_battle[i] = 0;
    g_transform[i] = {};
    if (i >= players) continue;
    const uintptr_t player = At<uintptr_t>(0x75C434) + i * 0xF8;
    const uintptr_t rec = At<uintptr_t>(player + 0x88);
    const int officer = At<int>(player + 0x8C), slot = Worn(officer, rec);
    if (!slot) {
      if (Enabled()) LoadTransformation(*banks, i, officer, At<uint32_t>(rec + kRecLevel));
      continue;
    }
    const char* bad = Load(*banks, officer, slot, false);
    if (!bad) g_battle[i] = slot;
    LOG("extra_outfits: player %d, officer %d, outfit %d: %s (banks %d/%d, %d/%d)", i + 1, officer, slot,
        bad ? bad : "loaded", banks->body.count, banks->body.capacity, banks->texture.count, banks->texture.capacity);
  }
  for (const HorseLook& look : kHorseLooks) LoadHorse(*banks, players, look);
}

// ---- preview: select screen and officer viewer ------------------------------------------------------------------
std::atomic<int> g_preview = 0;  // the extra slot of the running or finished load; set on the main thread
uint32_t g_told[kOfficers];  // bit n: slot n has its line in the log, not one per visit

// On the game's loader thread. The game has emptied the banks before; if the player has moved on meanwhile, it throws
// all of this away and starts again.
void __cdecl LoadPreview(Banks* banks, int officer) {
  const auto aborted = [] { return reinterpret_cast<bool (*)()>(kAborted)(); };
  const int slot = g_preview;
  if (!slot || !Known(officer) || !(g_there[officer] >> slot & 1) || aborted()) return;
  const char* bad = Load(*banks, officer, slot, true);
  if (bad && aborted()) return;
  if (bad) g_there[officer] &= ~(1u << slot);  // the banks were empty, so it is the files
  if (g_told[officer] >> slot & 1) return;
  g_told[officer] |= 1u << slot;
  LOG("extra_outfits: preview, officer %d, outfit %d: %s (banks %d/%d, %d/%d)", officer, slot, bad ? bad : "loaded",
      banks->body.count, banks->body.capacity, banks->texture.count, banks->texture.capacity);
}

__declspec(naked) void Preview() {  // EAX = officer, [esp+4] = banks, ret 4
  __asm {
    push eax
    push [esp + 8]
    mov ecx, kLoadPreview
    call ecx
    push [esp + 8]  // the officer lies below it: LoadPreview(banks, officer)
    call LoadPreview
    add esp, 8
    ret 4
  }
}

// ---- lookups ----------------------------------------------------------------------------------------------------
// Phantom ("true speed") leaves mirages behind an officer: units of their own, copied from his (FUN_004D5DE0). The game
// knows whose they are. Any other unit stands for itself.
uintptr_t Wearer(uintptr_t battle, uintptr_t unit) {
  const uintptr_t mirages = At<uintptr_t>(battle + 0x34);
  const uintptr_t owner =
      mirages ? reinterpret_cast<uintptr_t(__stdcall*)(uintptr_t, uintptr_t)>(kMirageOwner)(mirages, unit) : 0;
  return owner ? owner : unit;
}

// Our resource for this unit's draw object, or null for the stock lookup. All lookups ask the same question, so a unit
// never gets a body without its texture. Only the two player slots and their mirages count in battle (FUN_004FDFF0,
// 0x4FE970), so a computer officer is never touched, and only the preview's own unit on the select screen
// (FUN_004FDCB0).
void* __cdecl Private(uintptr_t unit, const Banks* banks, uint32_t part) {
  const uintptr_t battle = At<uintptr_t>(0x75C4BC), manager = battle ? battle : At<uintptr_t>(0x75C4D0);
  if (!manager || At<const Banks*>(manager + 4) != banks) return nullptr;
  const uintptr_t units = At<uintptr_t>(manager + 8), first = units + 0xE30;
  const auto both = [&](uint32_t key) -> void* {
    void* body = Resource(banks->body, key + kBody);
    void* texture = Resource(banks->texture, key + kTexture);
    return !body || !texture ? nullptr : part == kBody ? body : texture;
  };
  if (battle)
    if (const HorseLook* look = LookOf(unit, 0xA, 0xD)) return both(HorseKey(*look));
  int slot;
  if (battle) {
    unit = Wearer(battle, unit);
    if ((unit != first && unit != first + 0x2F0) || !(At<uint32_t>(unit + 0xE8) & 3)) return nullptr;
    slot = WornNow(unit != first);
  } else {
    if (unit != units + 0x1410) return nullptr;
    slot = g_preview;
  }
  const int officer = OfficerOfModel(At<uint8_t>(unit + 0xA));
  if (!slot || officer < 0) return nullptr;
  return both(Key(officer, slot, 0));
}

// ECX = banks, EDI = stock key. The stock functions use EAX, ECX and EDX only.
#define LOOKUP(name, unit, part, stock) \
  __declspec(naked) void name() {       \
    __asm { push ecx                    \
    __asm push part                     \
    __asm push ecx                      \
    __asm push unit                     \
    __asm call Private                  \
    __asm add esp, 12                   \
    __asm pop ecx                       \
    __asm test eax, eax                 \
    __asm jnz done                      \
    __asm mov eax, stock                \
    __asm jmp eax                       \
    __asm done:                         \
    __asm ret }                         \
  }
LOOKUP(FindBody, ebp, 0, kFindBody)
LOOKUP(FindTexture, ebp, 1, kFindTexture)
LOOKUP(FindSwapTexture, esi, 1, kFindTexture)
#undef LOOKUP

// ---- the screens ------------------------------------------------------------------------------------------------
// A call from the middle of a stock function. The handler sees and may change every register and the flags; the SSE
// registers are kept as well, because the stock code around these places does not expect a call.
struct Regs {
  uint32_t edi, esi, ebp, esp, ebx, edx, ecx, eax, flags;
  void(__cdecl* handler)(Regs&);
  uint32_t back;  // the address after the call; the stock stack starts behind it
};
constexpr uint32_t kCarry = 1, kZero = 0x40;

__declspec(naked) void KeepAll() {
  __asm {
    pushfd
    pushad
    cld
    mov ebx, esp
    sub esp, 128
    and esp, -16
    movaps [esp], xmm0
    movaps [esp + 16], xmm1
    movaps [esp + 32], xmm2
    movaps [esp + 48], xmm3
    movaps [esp + 64], xmm4
    movaps [esp + 80], xmm5
    movaps [esp + 96], xmm6
    movaps [esp + 112], xmm7
    push ebx
    call [ebx + 36]
    add esp, 4
    movaps xmm0, [esp]
    movaps xmm1, [esp + 16]
    movaps xmm2, [esp + 32]
    movaps xmm3, [esp + 48]
    movaps xmm4, [esp + 64]
    movaps xmm5, [esp + 80]
    movaps xmm6, [esp + 96]
    movaps xmm7, [esp + 112]
    mov esp, ebx
    popad
    popfd
    lea esp, [esp + 4]
    ret
  }
}

void SetFlag(Regs& r, uint32_t flag, bool on) { r.flags = on ? r.flags | flag : r.flags & ~flag; }

// "More than one outfit?": cmp dword [record + 0x94], 0x18 at 14 places. The carry then says "below level 25".
struct LevelTest {
  uintptr_t at;
  uint8_t size;            // of the instruction
  uint8_t bytes[3];        // up to the displacement; [2] is only part of it in the 7-byte form
  uint8_t base, index;     // registers, as offsets in Regs
};
constexpr uint8_t kEax = offsetof(Regs, eax), kEcx = offsetof(Regs, ecx), kEsi = offsetof(Regs, esi), kNoReg = 0xFF;
constexpr uintptr_t kSummaryTest = 0x60626A;
constexpr LevelTest kLevelTests[] = {
    // officer select
    {0x5A7A34, 8, {0x83, 0xBC, 0x01}, kEcx, kEax}, {0x5A7A6E, 8, {0x83, 0xBC, 0x01}, kEcx, kEax},
    {0x5A7BB7, 8, {0x83, 0xBC, 0x01}, kEcx, kEax}, {0x5A8219, 8, {0x83, 0xBC, 0x01}, kEcx, kEax},
    {0x5A8474, 8, {0x83, 0xBC, 0x01}, kEcx, kEax}, {0x5A8EAA, 8, {0x83, 0xBC, 0x01}, kEcx, kEax},
    // officer viewer
    {0x5E24C2, 8, {0x83, 0xBC, 0x01}, kEcx, kEax}, {0x5E2E76, 8, {0x83, 0xBC, 0x01}, kEcx, kEax},
    {0x5E31D6, 8, {0x83, 0xBC, 0x01}, kEcx, kEax}, {0x5E4326, 7, {0x83, 0xBE, 0x94}, kEsi, kNoReg},
    // battle preparation
    {0x5EE27B, 7, {0x83, 0xBE, 0x94}, kEsi, kNoReg}, {0x5FA8AE, 8, {0x83, 0xBC, 0x06}, kEsi, kEax},
    {0x5FB3AA, 8, {0x83, 0xBC, 0x06}, kEsi, kEax},
    // summary after a battle
    {kSummaryTest, 7, {0x83, 0xBE, 0x94}, kEsi, kNoReg},
};
uint32_t g_displacement[std::size(kLevelTests)];

// The record of the last test. Each of the four screens draws its diamonds right after one.
uintptr_t g_record = 0;
int g_officer = -1;

// The summary (FUN_00605F20) has its own copies of the records, with the officers behind them. It reads the officer into
// a local variable, but puts a coordinate there before it gets to the diamonds. EBP = the screen + 0x2140.
int SummaryOfficer(uintptr_t ebp) {
  const uintptr_t party = At<uintptr_t>(ebp - 0x2140);
  return At<int>(party + 0x354 + 4 * At<uint32_t>(party + 0x36C));
}

void __cdecl OnLevelTest(Regs& r) {
  for (size_t i = 0; i < std::size(kLevelTests); ++i) {
    const LevelTest& t = kLevelTests[i];
    if (r.back != t.at + 5) continue;
    const auto reg = [&r](uint8_t offset) { return At<uint32_t>(reinterpret_cast<uintptr_t>(&r) + offset); };
    g_record = reg(t.base) + (t.index == kNoReg ? 0 : reg(t.index)) + g_displacement[i] - kRecLevel;
    g_officer = t.at == kSummaryTest ? SummaryOfficer(r.ebp) : OfficerOfRecord(g_record);
    SetFlag(r, kCarry, RowOf(g_officer, g_record).count < 2);
    return;
  }
}

// FUN_005A8490, FUN_005FA8D0: cmp edx, 2 / jge over the store. EDX = the outfit for the record.
void __cdecl OnSelectStep(Regs& r) { r.edx = Step(r.esi); }
void __cdecl OnCampStep(Regs& r) { r.edx = Step(r.ecx); }

// The viewer has the button inline (0x5E2BAB-0x5E2C1C): mov esi, edx / cmp esi, [edi+0x1302C] / je over the change.
void __cdecl OnViewerStep(Regs& r) {
  const int officer = OfficerOfRecord(r.ebp), before = Worn(officer, r.ebp);
  const uint32_t shown = At<uint32_t>(r.edi + 0x1302C);
  r.esi = Step(r.ebp);
  const int after = Worn(officer, r.ebp);
  if (before != after) At<uint32_t>(r.edi + 0x13028) = 0;  // "nothing loaded yet": the viewer starts its load again
  SetFlag(r, kZero, before == after && r.esi == shown);
}

// FUN_005A84E0: cmp [edi+0x8C38], esi / je: the officer whose model is shown is the wanted one.
void __cdecl OnSelectShown(Regs& r) {
  const int officer = static_cast<int>(r.esi);
  const bool same = At<uint32_t>(r.edi + 0x8C38) == r.esi &&
                    (!Known(officer) || Worn(officer, RecordOf(officer)) == g_preview);
  SetFlag(r, kZero, same);
}

void __cdecl OnStartPreview(Regs& r) {  // EAX = officer
  const int officer = static_cast<int>(r.eax);
  g_preview = Known(officer) ? Worn(officer, RecordOf(officer)) : 0;
}

// FUN_0056D7A0(sheet, count, chosen); EAX = where, ECX = the screen's two sprites
int __cdecl DrawRow(const float* where, uint8_t* sprites) {
  const OutfitRow row = RowOf(g_officer, g_record);
  if (row.slot[row.count - 1] >= kFirstExtra && SetOutfitDiamonds(sprites, where, row)) return 1;
  ResetOutfitDiamonds(sprites);
  return 0;
}

#define ENTER(name, handler)      \
  __declspec(naked) void name() { \
    __asm { push offset handler   \
    __asm jmp KeepAll }             \
  }
ENTER(LevelTestCall, OnLevelTest)
ENTER(SelectStepCall, OnSelectStep)
ENTER(CampStepCall, OnCampStep)
ENTER(ViewerStepCall, OnViewerStep)
ENTER(SelectShownCall, OnSelectShown)
ENTER(StartPreviewCall, OnStartPreview)
#undef ENTER

// ---- the transformation in battle -------------------------------------------------------------------------------
// The place: FUN_00506990 asks FUN_005078C0 for a unit's draw object once a tick, before weapons, horse and pose are set
// for it. The game makes new bodies right here, so nothing of the tick before is at work any more: its pose and cloth
// jobs were joined in FUN_004E9120, and the renderer's lists are made later in the tick. FUN_00501760 is the game's own
// exchange, used by it for a new body and for a living weapon. The bodies themselves stay in the banks all the time.
constexpr uintptr_t kDrawObject = 0x5078C0, kDrawObjectCall = 0x50699B, kExchange = 0x501760, kClothWind = 0x654870;
constexpr uintptr_t kBattleState = 0x75C4DC;  // FUN_00528700
// Stage cleared or lost (bit 3), an opening scene (21, 22), and the ways out of a battle. Not bit 20: that is the moment
// in which time stands still at the start of a Musou attack.
constexpr uint32_t kScenes = 0x00600E0E;
constexpr int kStay = 45;  // the parts of a Musou attack and the pose before it may have a few ticks between them

// ---- called up with the Musou button (transform = 3) ----
// The animation is an action of its own: number 0x125, free in every motion set (and in no range that the game treats
// in a special way), so none of the rules of the Musou attack apply and the gauge stays full. Its clip is made of the
// stance of the set when the set has been loaded, and lies in the set's own pool of clips: it goes when the set goes.
constexpr int kTurnAction = 0x125;
constexpr uint32_t kMusouButton = 8;         // actor+0x98
constexpr uint32_t kUnstoppable = 0x100000;  // a hit does nothing (FUN_0051D130), as in a Musou attack
constexpr uintptr_t kLinkClips = 0x50A960, kLinkClipsCall = 0x50B22A, kAddClip = 0x50B360;
constexpr uintptr_t kMusouCheck = 0x5124E0, kMusouCheckCall = 0x5120B8, kMusouDone = 0x51249B;
constexpr uintptr_t kFreeEffect = 0x574120, kBurst = 0x57ABD0;

struct Action {  // of the 512 of a motion set
  uint32_t flags, more;
  uintptr_t clip;
  uint32_t next, rest[12];
};
static_assert(sizeof(Action) == 0x40);
struct MotionSet {
  uint32_t pool[5];  // of clips
  Action* actions;
};

uintptr_t AddClip(MotionSet* set, uint32_t number, const void* data, uint32_t bytes) {
  uintptr_t made;
  __asm {
    push edi
    mov edi, set
    push bytes
    push data
    push number
    mov eax, kAddClip
    call eax
    mov made, eax
    pop edi
  }
  return made;
}

// The game has just given every action of this set its clip, from the set or from the shared ones.
void AddTransformation(MotionSet* set) {
  if (config::Get().transform != 3 || !set || !set->actions || ArenaFree() < 16u << 20) return;
  const Action& stance = set->actions[0];
  Action& turn = set->actions[kTurnAction];
  if (!stance.clip || turn.flags || turn.next) return;
  const auto* file = At<const uint8_t*>(stance.clip + 0xC);
  if (!file) return;
  const std::vector<uint8_t> clip = MakeTransformClip(file, At<uint32_t>(reinterpret_cast<uintptr_t>(file) + 8) * 16);
  if (clip.empty()) return;
  const uintptr_t made = AddClip(set, kTurnAction, clip.data(), static_cast<uint32_t>(clip.size()));
  if (!made) return;
  turn = stance;  // with what the parts of a weapon do meanwhile
  turn.flags = kUnstoppable;
  turn.more = turn.next = 0;
  turn.clip = made;
}

void __stdcall LinkClips(MotionSet* set, void* shared, int number, int kind) {
  reinterpret_cast<void(__stdcall*)(MotionSet*, void*, int, int)>(kLinkClips)(set, shared, number, kind);
  AddTransformation(set);
}

// The flash and the sound of a Musou attack, as 0x5122DB starts them.
void StartBurst(uintptr_t unit) {
  constexpr uint32_t kType = 0x1A, kSlots = 150, kFree = 0x38;
  const uintptr_t effects = At<uintptr_t>(0x75C594);
  if (!effects || !At<uintptr_t>(unit + 0x34)) return;
  const uintptr_t slots = effects + 0x2F84;
  uintptr_t free = 0;
  for (uint32_t i = kSlots; i-- > 0;) {
    const uintptr_t slot = slots + 4 + i * 0x30;
    if (At<uint32_t>(slot) >= kFree) free = slot;
    else if (At<uint32_t>(slot) == kType && At<uintptr_t>(slot + 4) == unit) return;
  }
  if (!free || !reinterpret_cast<bool(__thiscall*)(uintptr_t, uintptr_t, uintptr_t)>(kBurst)(slots, unit, free)) return;
  At<uint32_t>(free) = kType;
  At<uintptr_t>(free + 4) = unit;
  At<uint32_t>(free + 0x28) = 0;
}

// The stock check has just said yes: a full gauge, the button, and an action that lets go. True: the press is ours.
// `join`: the other player's Musou attack is running and he joins in.
bool __cdecl OnMusouButton(uintptr_t holder, bool join) {
  const uintptr_t battle = At<uintptr_t>(0x75C4BC), unit = At<uintptr_t>(holder + 4);
  if (!battle || join || !Enabled() || config::Get().transform != 3) return false;
  const uintptr_t first = At<uintptr_t>(battle + 8) + 0xE30;
  if ((unit != first && unit != first + 0x2F0) || !(At<uint32_t>(unit + 0xE8) & 3)) return false;
  Transformation& t = g_transform[unit != first];
  if (!t.ready) return false;
  if (t.stage != Transformation::kWaiting) return !t.released;  // still the first press
  if (At<uint32_t>(unit + 0x26C) || At<float>(unit + 0x104) < 1.0f) return false;
  t = {.ready = true, .musou = t.musou, .stage = Transformation::kTurning};

  const auto* set = At<const MotionSet*>(unit + 0x15C);
  if (!set || !set->actions || set->actions[kTurnAction].flags != kUnstoppable) {
    t.ticks = 10;  // no animation: he changes at once
    return true;
  }
  // As 0x5120C5 does before every start.
  const uint32_t normal = At<uint32_t>(0x7248C0);
  At<int16_t>(unit + 0x17C) = At<int16_t>(unit + 0x178) = -1;
  At<uint32_t>(unit + 0x164) = At<uint32_t>(unit + 0x16C) = At<uint32_t>(unit + 0x170) = normal;
  At<float>(unit + 0x160) = At<float>(unit + 0x168) = 0;
  const auto change = At<void(__thiscall*)(uintptr_t, int, float, float, float, int)>(At<uintptr_t>(unit) + 0xB0);
  change(unit, kTurnAction, At<float>(0x7248C0), At<float>(unit + 0x48), 0, 1);
  return true;
}

__declspec(naked) void MusouCheck() {  // EAX = the holder of the unit; [esp + 0x20] = the flag for joining in
  __asm {
    push eax
    mov ecx, kMusouCheck
    call ecx
    pop ecx
    test al, al
    jz refused
    movzx eax, byte ptr [esp + 0x20]
    push eax
    push ecx
    call OnMusouButton
    add esp, 8
    xorps xmm2, xmm2  // zero for the code behind both ways out
    test al, al
    jnz ours
    mov al, 1
  refused:
    ret
  ours:
    add esp, 4
    push kMusouDone
    ret
  }
}

// transform = 3. The button with a full gauge: the animation, and in it the change. Then he stays as he is until the
// next press has started a Musou attack and this is over.
void DecideCalled(Transformation& t, uintptr_t unit, bool musou) {
  if (t.stage == Transformation::kWaiting) {
    t.on = false;
    return;
  }
  if (!(At<uint32_t>(unit + 0x98) & kMusouButton)) t.released = true;
  if (t.stage == Transformation::kTurning) {
    const bool turning = At<int16_t>(unit + 0x58) == kTurnAction;
    t.seen |= turning;
    ++t.ticks;
    // Also if something has come between: the press is never lost.
    if (turning ? At<float>(unit + 0x48) * 60 < kTransformChangeFrame - 0.5f : !t.seen && t.ticks < 10) return;
    t.stage = Transformation::kChanged;
    t.seen = false;
    t.on = true;
    StartBurst(unit);
    return;
  }
  if (musou) t.seen = true, t.left = kStay;
  else if (t.left) --t.left;
  if (!t.seen || musou || t.left || At<uint32_t>(unit + 0x26C)) return;  // on a horse the body stays as it is
  t = {.ready = t.ready};
}

void Decide(Transformation& t, uintptr_t unit) {
  const uint32_t mode = Enabled() ? config::Get().transform : 0;
  const bool musou = t.musou.Step(At<int16_t>(unit + 0x58));
  const uintptr_t state = At<uintptr_t>(kBattleState);
  if (!mode || (state && At<uint32_t>(state) & kScenes)) {
    t.on = false, t.left = 0, t.stage = Transformation::kWaiting;
    return;
  }
  if (At<float>(unit + 0x104) < 1.0f) return;  // dead: he keeps what he has
  if (mode == 3) {
    DecideCalled(t, unit, musou);
    return;
  }
  t.stage = Transformation::kWaiting;
  const bool attack = musou || (mode == 2 && At<float>(unit + 0xE0) > 0.0f);
  if (At<uint32_t>(unit + 0x26C)) {  // on a horse nothing changes, neither way
    if (!attack && t.left) --t.left;
    return;
  }
  if (attack) t.left = kStay;
  else if (t.left) --t.left;
  t.on = attack || (t.on && t.left);
}

void Exchange(uintptr_t object, uintptr_t scene, void* body, void* texture) {
  __asm {
    push esi
    mov esi, object
    mov ecx, body
    push texture
    mov eax, kExchange
    call eax
    pop esi
  }
  if (const uintptr_t cloth = At<uintptr_t>(object + 0x64)) {  // as FUN_005076A0 does for a new body
    float wind[4];
    std::memcpy(wind, reinterpret_cast<const void*>(scene + 0xFA8AC), sizeof wind);
    reinterpret_cast<void(__thiscall*)(uintptr_t, const float*)>(kClothWind)(cloth, wind);
  }
}

// EAX = the draw object or 0, EDI = the unit, ESI = the scene. Every unit that is drawn comes by here once a tick.
void __cdecl OnDrawObject(Regs& r) {
  if (!r.eax || (!g_transform[0].ready && !g_transform[1].ready)) return;
  const uintptr_t battle = At<uintptr_t>(0x75C4BC), unit = r.edi;
  if (!battle) return;
  const uintptr_t first = At<uintptr_t>(battle + 8) + 0xE30;
  const bool mirage = At<uint32_t>(unit + 0x158) == 0x10;
  const uintptr_t owner = mirage ? Wearer(battle, unit) : unit;
  if ((owner != first && owner != first + 0x2F0) || !(At<uint32_t>(owner + 0xE8) & 3)) return;
  Transformation& t = g_transform[owner != first];
  if (!t.ready) return;
  if (!mirage) Decide(t, unit);
  if (At<uint32_t>(unit + 0x26C)) return;  // also a mirage on a mirage's horse
  const Banks& banks = *At<const Banks*>(battle + 4);
  const int officer = OfficerOfModel(At<uint8_t>(unit + 0xA));
  if (officer < 0) return;
  const uint32_t key = Key(officer, kEvolvedSlot, 0);
  void* body = Resource(banks.body, t.on ? key + kBody : At<uint8_t>(unit + 0xA));
  void* texture = Resource(banks.texture, t.on ? key + kTexture : At<uint8_t>(unit + 0xB));
  if (!body || !texture || At<void*>(r.eax + 0x3C) == body) return;
  Exchange(r.eax, r.esi, body, texture);
}

__declspec(naked) void DrawObjectCall() {
  __asm {
    push offset OnDrawObject
    jmp KeepAll
  }
}

__declspec(naked) void DrawObject() {  // EAX = the scene, [esp+4] = the unit, ret 4
  __asm {
    push [esp + 4]
    mov ecx, kDrawObject
    call ecx
    call DrawObjectCall
    ret 4
  }
}

__declspec(naked) void StartPreview() {
  __asm {
    call StartPreviewCall
    push kStartPreview
    ret
  }
}

__declspec(naked) void DrawDiamonds() {
  __asm {
    sub esp, 16
    movups [esp], xmm7  // the stock function leaves this one alone
    push eax
    push ecx
    push ecx
    push eax
    call DrawRow
    add esp, 8
    mov edx, eax
    pop ecx
    pop eax
    movups xmm7, [esp]
    add esp, 16
    test edx, edx
    jnz drawn
    push kDrawDiamonds
    ret
  drawn:
    ret 12
  }
}

// ---- installation -----------------------------------------------------------------------------------------------
struct Code {
  uintptr_t at;
  uint8_t size, bytes[14];
};
// The start of each function we call by address (not more of kLoadPlayers: slot42 patches it), and the instructions
// before a call or behind a test that give us the registers.
constexpr Code kCode[] = {
    {kLoadPlayers, 12, {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x14, 0x53, 0x33, 0xC9}},
    {kLoadPreview, 12, {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x14, 0x53, 0x56, 0x57}},
    {kAborted, 5, {0xA1, 0xE8, 0xC3, 0x75, 0x00}},
    {kStopGame, 7, {0x56, 0x8B, 0x35, 0xE8, 0xC3, 0x75, 0x00}},
    {kFreeGame, 6, {0x51, 0xA1, 0xE8, 0xC3, 0x75, 0x00}},
    {kStartPreview, 13, {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x53, 0x89, 0x86, 0xC4, 0x01, 0x00, 0x00}},
    {kDrawDiamonds, 14, {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x24, 0xF3, 0x0F, 0x2A, 0x4D, 0x0C}},
    {0x4FFCD6, 10, {0x8B, 0x48, 0x04, 0x8B, 0x80, 0xC4, 0x01, 0x00, 0x00, 0x51}},
    {0x50774B, 9, {0x0F, 0xB6, 0x5D, 0x0A, 0x8B, 0x48, 0x04, 0x8B, 0xFB}},
    {0x50776B, 7, {0x0F, 0xB6, 0x7D, 0x0B, 0x8B, 0x48, 0x04}},
    {0x500A92, 11, {0x88, 0x56, 0x0D, 0x88, 0x46, 0x0B, 0x8B, 0x4D, 0x04, 0x8B, 0xF8}},
    {kMirageOwner, 14, {0x53, 0x8B, 0x5C, 0x24, 0x0C, 0x55, 0x8B, 0x6C, 0x24, 0x0C, 0x56, 0x57, 0x33, 0xFF}},
    {0x4D6FEE, 13, {0x8D, 0xB5, 0xA8, 0xD2, 0x02, 0x00, 0x80, 0xBE, 0x00, 0x03, 0x00, 0x00, 0x00}},  // where it looks,
    {0x4D703E, 7, {0x8B, 0x84, 0x2F, 0xB4, 0xD5, 0x02, 0x00}},                                       // and the owner
    {0x4DD3FF, 4, {0x8B, 0x40, 0x34, 0x57}},                                                          // manager + 0x34
    {0x5A84CD, 6, {0x89, 0x96, 0x8C, 0x00, 0x00, 0x00}},  // the stores behind the two toggles
    {0x5FA902, 6, {0x89, 0x91, 0x8C, 0x00, 0x00, 0x00}},
    {0x605F3A, 14, {0x8B, 0x0A, 0x8B, 0x81, 0x6C, 0x03, 0x00, 0x00, 0x8B, 0xB4, 0x81, 0x54, 0x03, 0x00}},  // the summary's
    {0x605F5A, 14, {0x8D, 0x44, 0x08, 0x18, 0x8D, 0xAA, 0x40, 0x21, 0x00, 0x00, 0x89, 0x74, 0x24, 0x18}},  // officer, record
    {0x605F68, 4, {0x89, 0x44, 0x24, 0x14}},
    {0x606266, 4, {0x8B, 0x74, 0x24, 0x14}},
};
struct Call {
  uintptr_t at, stock;
  void (*ours)();
};
const Call kCalls[] = {
    {0x40A5AD, kLoadPlayers, reinterpret_cast<void (*)()>(LoadPlayers)},  // FUN_0040A570
    {0x4FFCE0, kLoadPreview, Preview},                                    // the preview's loader thread
    {0x507754, kFindBody, FindBody},                                      // FUN_005076A0 makes a draw object
    {0x507772, kFindTexture, FindTexture},
    {0x500A9D, kFindTexture, FindSwapTexture},  // FUN_00500A50, the preview's change between outfit 1 and 2
    {0x5A8515, kStartPreview, StartPreview},    // officer select
    {0x5E283B, kStartPreview, StartPreview},    // officer viewer
    {0x5A8ED1, kDrawDiamonds, DrawDiamonds},    // officer select
    {0x5E4345, kDrawDiamonds, DrawDiamonds},    // officer viewer
    {0x5EE2BC, kDrawDiamonds, DrawDiamonds},    // battle preparation
    {0x6062AB, kDrawDiamonds, DrawDiamonds},    // summary after a battle
};
struct Patch {  // stock instructions replaced by a call and NOPs
  Code stock;
  void (*ours)();
};
const Patch kPatches[] = {
    {{0x5A84C8, 5, {0x83, 0xFA, 0x02, 0x7D, 0x06}}, SelectStepCall},
    {{0x5FA8FD, 5, {0x83, 0xFA, 0x02, 0x7D, 0x06}}, CampStepCall},
    {{0x5E2BE4, 8, {0x8B, 0xF2, 0x3B, 0xB7, 0x2C, 0x30, 0x01, 0x00}}, ViewerStepCall},
    {{0x5A84F8, 6, {0x39, 0xB7, 0x38, 0x8C, 0x00, 0x00}}, SelectShownCall},
};

bool Matches(const Code& c) { return hooks::Matches(c.at, c.bytes, c.size); }

uint32_t Distance(uintptr_t at, uintptr_t to) { return static_cast<uint32_t>(to - (at + 5)); }

bool IsCall(uintptr_t at, uintptr_t target) {
  uint8_t want[5] = {0xE8};
  At<uint32_t>(reinterpret_cast<uintptr_t>(want + 1)) = Distance(at, target);
  return hooks::Matches(at, want, sizeof want);
}

bool IsLevelTest(size_t i) {
  const LevelTest& t = kLevelTests[i];
  const uint8_t level = 0x18;
  if (!hooks::Matches(t.at, t.bytes, t.size == 8 ? 3 : 2) || !hooks::Matches(t.at + t.size - 1, &level, 1)) return false;
  const uint32_t offset = At<uint32_t>(t.at + t.size - 5);
  g_displacement[i] = offset;
  if (offset == (t.bytes[2] == 0x01 ? kSaveRecords + kRecLevel : kRecLevel)) return true;
  const uint8_t* own = Slot42Records();  // slot42.cpp has moved the records
  return own && t.bytes[2] == 0x01 &&
         offset == reinterpret_cast<uintptr_t>(own) - addr::OptionsSingleton + kRecLevel;
}

bool PatchCall(uintptr_t at, void (*to)(), uint32_t size) {
  uint8_t code[8] = {0xE8, 0, 0, 0, 0, 0x90, 0x90, 0x90};
  At<uint32_t>(reinterpret_cast<uintptr_t>(code + 1)) = Distance(at, reinterpret_cast<uintptr_t>(to));
  return hooks::WriteMemory(reinterpret_cast<void*>(at), code, size);
}

// Only with the setting on at the start: without it not one more byte of the game is changed.
void InstallTransformation() {
  constexpr Code kNeeded[] = {
      {kExchange, 14, {0x51, 0xA1, 0x14, 0xC4, 0x75, 0x00, 0x53, 0x8B, 0x5C, 0x24, 0x0C, 0x55, 0x57, 0x8D}},
      {kDrawObject, 14, {0x83, 0x3D, 0xC8, 0xC4, 0x75, 0x00, 0x00, 0x53, 0x8B, 0x5C, 0x24, 0x08, 0x55, 0x56}},
      {kClothWind, 9, {0x51, 0x8B, 0x54, 0x24, 0x08, 0xD9, 0xEE, 0x56, 0x33}},
      {kDrawObjectCall - 2, 2, {0x8B, 0xC6}},  // mov eax, esi
      {0x507838, 8, {0xF3, 0x0F, 0x7E, 0x80, 0xAC, 0xA8, 0x0F, 0x00}},  // the wind, in FUN_005076A0
  };
  if (!config::Get().transform) return;
  bool ok = IsCall(kDrawObjectCall, kDrawObject);
  for (const Code& c : kNeeded) ok &= Matches(c);
  g_transform_hook = ok && PatchCall(kDrawObjectCall, DrawObject, 5);
  // Without these two the setting 3 has no button to wait for; then the look would never come.
  constexpr Code kCalled[] = {
      {kAddClip, 12, {0x33, 0xC0, 0x39, 0x47, 0x04, 0x56, 0x8B, 0x77, 0x0C, 0x7E, 0x15, 0x83}},
      {kMusouCheckCall - 2, 2, {0x8B, 0xC5}},  // mov eax, ebp
      {kMusouCheckCall + 5, 2, {0x84, 0xC0}},
      {kMusouDone, 3, {0x8B, 0x4D, 0x04}},
  };
  bool called = g_transform_hook && IsCall(kLinkClipsCall, kLinkClips) && IsCall(kMusouCheckCall, kMusouCheck);
  for (const Code& c : kCalled) called &= Matches(c);
  if (called) {
    called = PatchCall(kLinkClipsCall, reinterpret_cast<void (*)()>(LinkClips), 5) && PatchCall(kMusouCheckCall, MusouCheck, 5);
  }
  if (g_transform_hook && !called) LOG("transform: unexpected game code at the Musou button, setting 3 does nothing");
  LOG("transform: %s", g_transform_hook ? "ready" : "unexpected game code, not installed");
}

}  // namespace

int EvolvedOutfits() {
  return static_cast<int>(std::count_if(std::begin(g_there), std::end(g_there),
                                        [](const auto& there) { return (there >> kEvolvedSlot & 1) != 0; }));
}

// The two player slots of a battle and nobody else. Unlike in Private() a mirage is not its owner here: the auras of
// evolved_aura.cpp belong to the officer himself, as the game's own do.
int PlayerOutfit(const void* unit, int& officer, int& outfit) {
  const uintptr_t battle = At<uintptr_t>(0x75C4BC), at = reinterpret_cast<uintptr_t>(unit);
  const uintptr_t units = battle ? At<uintptr_t>(battle + 8) : 0, first = units + 0xE30;
  if (!units || (at != first && at != first + 0x2F0) || !(At<uint32_t>(at + 0xE8) & 3)) return -1;
  const int player = at != first;
  const int model = At<uint8_t>(at + 0xA), who = OfficerOfModel(model);
  officer = who < 0 ? model : who;
  outfit = who < 0 ? 0 : WornNow(player);
  return player;
}

bool CalledTransformation(const void* unit) {
  const uintptr_t battle = At<uintptr_t>(0x75C4BC), at = reinterpret_cast<uintptr_t>(unit);
  const uintptr_t first = battle ? At<uintptr_t>(battle + 8) + 0xE30 : 0;
  if (!first || (at != first && at != first + 0x2F0)) return false;
  const Transformation& t = g_transform[at != first];
  return t.on && t.stage == Transformation::kChanged;
}

void InstallExtraOutfits() {
  if (!Enabled()) return;
  bool ok = true;
  for (const Code& c : kCode) ok &= Matches(c);
  for (const Call& c : kCalls) ok &= IsCall(c.at, c.stock);
  for (const Patch& p : kPatches) ok &= Matches(p.stock);
  for (size_t i = 0; i < std::size(kLevelTests); ++i) ok &= IsLevelTest(i);
  if (!ok) {
    LOG("extra_outfits: unexpected game code, not installed");
    return;
  }
  FindFiles();
  ReadChoices();
  TurnChoices();
  for (const Call& c : kCalls) ok &= PatchCall(c.at, c.ours, 5);
  for (const Patch& p : kPatches) ok &= PatchCall(p.stock.at, p.ours, p.stock.size);
  for (const LevelTest& t : kLevelTests) ok &= PatchCall(t.at, LevelTestCall, t.size);
  LOG("extra_outfits: installed (%d places, outfit_unlock=%u)%s",
      static_cast<int>(std::size(kCalls) + std::size(kPatches) + std::size(kLevelTests)), config::Get().outfit_unlock,
      ok ? "" : " - a write FAILED, restart with extra_outfits=0");
  InstallTransformation();
}

}  // namespace dw6::game
