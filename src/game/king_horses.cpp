// The True king horses, the Demonic Red Hare and Matsukaze (docs/re/king_horses.md): 550 in every stat when won on Master,
// 600 when won on Chaos (the Demonic one always, with attack and destruction 650), six abilities, names of their own, and a wall of their own behind the horse on its card: golden, red or violet.
//
// Such a horse is a finished king horse of the stock game with a marker in ability bits 16-31, which the game never
// reads. Its record holds at most 500 in every stat, so a save without the mod has a normal king horse in it. What is
// above that exists only here:
//   FUN_00430ae0  fills the type table row of a player's horse at battle start and cuts every stat at 500.
//   0x4FF7EF      cuts the attack of a horse in battle at 500 once more. Every other row is cut before.
//   FUN_004f7f10  the horse's speed getter (vtable + 0x58): Red Hare King always 28, others speed x 0.05. The dash
//                 multiplies its result, so it follows.
//   FUN_0056f140  draws every horse card. It takes the record as an argument and gets a copy with the real numbers; the
//                 picture, the places of the abilities and the bars are corrected afterwards. The bars divide by 500
//                 without a limit, so 600 would leave the frame.
// The name is a pair of numbers for two lists of 32 words. All five readers print nothing for a higher number; they get
// a longer first list here, with the words of these horses behind the stock ones. The second word in the record is always
// King, so that the stock game has something to show. A horse whose name has no King in it (Kind::king) is told by its
// first word where the five put the two together: also a horse that has been in the save for long.
#include "game/king_horses.h"

#include <algorithm>
#include <cstdio>
#include <cstring>

#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uint32_t kStockLimit = 500, kDemonicStrength = 650;
constexpr uint32_t kMarker = 0x5A000000, kMarkerMask = 0xFF000000;
constexpr uint32_t kOfChaos = 0x00400000;        // beside the number in bits 16-21; without it the horse is that of Master

constexpr uintptr_t kFlow = 0x00775018;          // FUN_00404110; +0x6A4 + player * 4 = the chosen horse, 8 = none
constexpr uintptr_t kSave = 0x007B2A88;          // FUN_0060e550
constexpr uintptr_t kSaveReady = 0x0075C600;     // the same address once the save object exists
constexpr uint32_t kSaveHorses = 0x2A08, kOwned = 8;
constexpr uint32_t kDrops = 0x148, kMaxDrops = 4;
constexpr uintptr_t kTypeTable = 0x00774EF0;     // rows of 14 bytes; 11 + player = that player's horse, +4 speed
constexpr uint32_t kTypeRow = 14, kPlayerRow = 11;
constexpr uintptr_t kTitles = 0x007501E8;        // const char*[36], read only by the horse card
constexpr uintptr_t kFirstWords = 0x007500E8;    // const char*[32]; the second words are at 0x750168
constexpr uint32_t kWords = 32, kKing = 26;      // second word "King"
constexpr uintptr_t kPrint = 0x006AB50A;         // sprintf, called with "%s %s", first word, second word
constexpr uint32_t kReaderPrints = 0x1F;         // that call, from WordReader::compare

constexpr uintptr_t kBattleHorse = 0x00430AE0;   // stdcall(player's battle data); +0x90 = player
constexpr uintptr_t kSpeedGetter = 0x004F7F10;   // float thiscall(horse)
constexpr uintptr_t kCard = 0x0056F140;          // ecx = pictures; stdcall(quads, record, position, player mark)
constexpr uintptr_t kCardLabel = 0x0056DAF0;     // ecx = quad, eax = label, edi = position; stdcall(pictures)
constexpr uintptr_t kAttackLimit = 0x004FF7EF;   // cmp ax, 500; movzx eax, ax; jl +5; mov eax, 500
constexpr uintptr_t kHelpRows = 0x00572208;      // cmp eax, 4: abilities in the help window, which has five rows

constexpr uint8_t kSigBattle[] = {0x83, 0xEC, 0x0C, 0x55, 0x56, 0x57, 0xE8, 0x25, 0x36, 0xFD, 0xFF, 0x8B, 0x7C, 0x24, 0x1C,
                                  0x8B, 0x8F, 0x90, 0x00, 0x00, 0x00, 0x8B, 0xAC, 0x88, 0xA4, 0x06, 0x00, 0x00};
constexpr uint8_t kSigBattle2[] = {0x8B, 0x47, 0x28, 0x3D, 0xF4, 0x01, 0x00, 0x00, 0x72, 0x05,
                                   0xB8, 0xF4, 0x01, 0x00, 0x00, 0x66, 0x89, 0x42, 0x04};
constexpr uint8_t kSigGetter[] = {0x51, 0x56, 0x8B, 0xF1, 0x80, 0x7E, 0x0A, 0x40, 0x75, 0x0A, 0xF3, 0x0F, 0x10, 0x05,
                                  0x0C, 0x50, 0x72, 0x00, 0xEB, 0x08, 0xF3, 0x0F, 0x10, 0x86, 0x38, 0x01, 0x00, 0x00,
                                  0x8B, 0x8E, 0xF8, 0x02, 0x00, 0x00, 0x85, 0xC9, 0xF3, 0x0F, 0x11, 0x44, 0x24, 0x04};
constexpr uint8_t kSigSlowed[] = {0xF3, 0x0F, 0x10, 0x86, 0xF4, 0x00, 0x00, 0x00, 0x0F, 0x2F, 0x05, 0xD0, 0xEF, 0x6F, 0x00,
                                  0x76, 0x18, 0xF3, 0x0F, 0x5A, 0x44, 0x24, 0x04, 0xF2, 0x0F, 0x59, 0x05, 0x98, 0x4D, 0x72, 0x00};
constexpr uint8_t kSig28[] = {0x00, 0x00, 0xE0, 0x41};
constexpr uint8_t kSigCard[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x7C};
constexpr uint8_t kSigTitle[] = {0x8B, 0x42, 0x14, 0x83, 0xF8, 0x24, 0x7C, 0x07, 0xB8, 0xFB, 0xE1, 0x71, 0x00, 0xEB, 0x07,
                                 0x8B, 0x04, 0x85, 0xE8, 0x01, 0x75, 0x00};
constexpr uint8_t kSigSpeedBar[] = {0x8D, 0x8B, 0xD8, 0x15, 0x00, 0x00};   // 0x56FA61: lea ecx, [ebx + 0x15D8]
constexpr uint8_t kSigLabel[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x0C, 0x83, 0xF8, 0x5C};
constexpr uint8_t kSigLimit[] = {0x66, 0x3D, 0xF4, 0x01, 0x0F, 0xB7, 0xC0, 0x7C, 0x05, 0xB8, 0xF4, 0x01, 0x00, 0x00};
constexpr uint8_t kSigHelp[] = {0x83, 0xF8, 0x04, 0x7D, 0x08};

// Who reads the first word: cmp eax or ecx, 32 and, 12 bytes on, mov eax or ecx, [4 * eax or ecx + kFirstWords].
struct WordReader {
  uintptr_t compare;
  uint8_t reg;   // 0 eax, 1 ecx
};
constexpr WordReader kWordReaders[] = {{0x005684FA, 0}, {0x0056EB7D, 0}, {0x0056F24F, 1}, {0x005E9607, 0}, {0x005F038F, 0}};

struct Kind {
  uint32_t breed, model, king_title;
  const char* first_word;   // of the name
  bool king;                // King is the second word of the name; false: first_word is the whole name
  const char* title;        // up to 0x20 characters; null: the stock title
  uint32_t own_ability;     // always there
  int full_stat;            // the stat a king of this breed has at exactly 500: 0 attack, 1 jump, 2 destruction, -1 none
  uint32_t strength;        // attack and destruction, whatever the difficulty was; 0: as every other stat
  uint8_t colour;           // in the type table: his own look (kHorseLooks); 0: that of his model
};
constexpr Kind kKinds[kTrueHorses] = {
    {5, 0x40, 0x23, "True Red Hare", true, nullptr, 10, -1, 0, 0},
    {3, 0x3F, 0x1B, "True Hex Mark", true, "Hex Mark King", 8, -1, 0, 0},
    {4, 0x3E, 0x1F, "True Shadow Runner", true, nullptr, 9, -1, 0, 0},
    {1, 0x3D, 0x13, "True Ebon", true, nullptr, 6, 0, 0, 0},
    {0, 0x3D, 0x0F, "True Dapple", true, nullptr, 5, 1, 0, 0},
    {2, 0x3D, 0x17, "True Auburn", true, nullptr, 7, 2, 0, 0},
    {3, 0x3D, 0x1B, "True Frost", true, "Frost King", 0, -1, 0, 0},
    {5, 0x40, 0x23, "Demonic Red Hare", false, nullptr, 10, -1, kDemonicStrength, kDemonicColour},
    // Not Wind Spirit (10), which would make him faster than the others, but Steel Hoof: he charges into crowds.
    {5, 0x40, 0x23, "Matsukaze", false, "Pine Wind King", 7, -1, 0, kMatsukazeColour},
};
const char* g_first_words[kWords + kTrueHorses];

struct Random {
  uint32_t state;
  uint32_t Below(uint32_t n) {
    state = state * 0x41C64E6D + 0x3039;
    return (state >> 16) % n;
  }
};

HorseRecord* Owned() {
  if (!*reinterpret_cast<const uint32_t*>(kSaveReady)) return nullptr;
  return reinterpret_cast<HorseRecord*>(kSave + kSaveHorses);
}

// --- battle -----------------------------------------------------------------------------------------------------------
using BattleHorseFn = void(__stdcall*)(const uint8_t* player);
BattleHorseFn g_battle_horse = nullptr;

void __stdcall Hook_BattleHorse(const uint8_t* player) {
  g_battle_horse(player);
  const uint32_t index = *reinterpret_cast<const uint32_t*>(player + 0x90);
  const HorseRecord* owned = Owned();
  if (index > 1 || !owned) return;
  const uint32_t horse = reinterpret_cast<const uint32_t*>(kFlow + 0x6A4)[index];
  if (horse >= kOwned) return;
  const int number = TrueHorseNumber(owned[horse]);
  if (!number) return;
  const Kind& kind = kKinds[number - 1];
  const uint32_t stat = TrueHorseStat(owned[horse]), strength = kind.strength ? kind.strength : stat;
  auto* row = reinterpret_cast<uint16_t*>(kTypeTable + (kPlayerRow + index) * kTypeRow);   // 2 speed, 4 attack, 5 jump, 6 destruction
  row[2] = row[5] = static_cast<uint16_t>(stat);
  row[4] = row[6] = static_cast<uint16_t>(strength);
  if (kind.colour) reinterpret_cast<uint8_t*>(row)[1] = kind.colour;
  LOG("king horses: player %u rides the %s, speed %u, attack %u, jump %u, destruction %u", index + 1, TrueHorseName(number),
      row[2], row[4], row[5], row[6]);
}

using SpeedFn = float(__fastcall*)(const uint8_t* horse);
SpeedFn g_speed = nullptr;

// Wind Spirit of the True Red Hare and the Demonic one: 10 % on his own speed. Matsukaze has the same model but not this
// ability: his own speed as it is. 550 gives 27.5, and 30.25 with Wind Spirit; 600 gives 30 and 33. The stock game gives every Red Hare King 28 whatever its speed says. Only a True horse
// can be above 25 (500 x 0.05): all other rows of the type table are cut at 500.
float __fastcall Hook_Speed(const uint8_t* horse) {
  const float stock = g_speed(horse);
  const float own = *reinterpret_cast<const float*>(horse + 0x138);
  if (horse[0x0A] != 0x40 || own <= 26.0f) return stock;
  const auto* rider = *reinterpret_cast<const uint8_t* const*>(horse + 0x2F8);
  const double slowed = rider && *reinterpret_cast<const float*>(rider + 0xF4) > 0.0f ? 0.8 : 1.0;
  const double wind = horse[0x0D] == kMatsukazeColour ? 1.0 : 1.1;
  return static_cast<float>(stock + (own * wind - 28.0) * slowed);   // the skill's +3 stays inside `stock`
}

// --- card -------------------------------------------------------------------------------------------------------------
struct Quad {
  uint32_t link;
  uint8_t flags, mode, pad[2];   // flags bit 7 = hidden
  uint32_t texture;
  float u0, v0, u1, v1;
  uint8_t color[4];              // red, green, blue, alpha; multiplies the texture
  float x0, y0, x1, y1;
  uint32_t rest;
};
static_assert(sizeof(Quad) == 0x34);

constexpr uint32_t kPicture = 0xC80, kAbilities = 0x1B88, kAbilityRows = 4;
constexpr uint32_t kTitleText = 0xD1C, kSpare = 30;   // 32 letters; a title uses up to 20, the rest are empty
constexpr uint32_t kFirstLabel = 0x51;
constexpr float kColumn = 134, kRow = 32;
constexpr uint32_t kBars = 0x15D8, kBarStep = 0x16C, kBarCount = 4;   // each: frame, dark back, coloured part
constexpr uint8_t kGoldBar[3] = {255, 200, 48}, kSilverBar[3] = {214, 219, 226};   // above 500: of Chaos, of Master

// The sheet of tools/ui/horse_cards.py, behind all others of station_e: 5 x 3 cells of 400 x 336 in 2048 x 1024.
constexpr uint32_t kSheet = 45, kSheetColumns = 5;
constexpr float kCellU = 400.0f / 2048, kCellV = 336.0f / 1024;
struct Bank {
  uint32_t unknown[2], count, unknown2;
  const uint32_t* textures;
};

using CardFn = void(__fastcall*)(const Bank* const* pictures, void*, uint8_t* card, const HorseRecord* horse, const float* position, uint32_t mark);
CardFn g_card = nullptr;

__declspec(naked) void __stdcall DrawLabel(Quad* /*quad*/, uint32_t /*label*/, const float* /*position*/, const Bank* const* /*pictures*/) {
  __asm {
    push edi
    mov ecx, [esp + 8]
    mov eax, [esp + 12]
    mov edi, [esp + 16]
    push dword ptr [esp + 20]
    mov edx, kCardLabel
    call edx
    pop edi
    ret 16
  }
}

// Six abilities in two columns below the word Skills: the game has four places in one column, two more come from the
// empty end of the title.
void DrawAbilities(const Bank* const* pictures, uint8_t* card, uint32_t abilities) {
  auto* rows = reinterpret_cast<Quad*>(card + kAbilities);
  auto* spare = reinterpret_cast<Quad*>(card + kTitleText) + kSpare;
  const float x = rows[0].x0, y = rows[0].y0;
  uint32_t n = 0;
  for (uint32_t bit = 0; bit < 11 && n < 6; ++bit) {
    if (!(abilities >> bit & 1)) continue;
    Quad* quad = n < kAbilityRows ? rows + n : spare + (n - kAbilityRows);
    const float at[2] = {x - (n % 2 ? 0 : kColumn), y + (1 + n / 2) * kRow};
    DrawLabel(quad, kFirstLabel + bit, at, pictures);
    std::memcpy(quad->color, rows[0].color, sizeof quad->color);
    quad->rest = rows[0].rest;
    ++n;
  }
}

void __fastcall Hook_Card(const Bank* const* pictures, void* edx, uint8_t* card, const HorseRecord* horse, const float* position, uint32_t mark) {
  const int number = TrueHorseNumber(*horse);
  const auto bar = [card](uint32_t i) { return reinterpret_cast<Quad*>(card + kBars + i * kBarStep); };
  if (!number) {
    g_card(pictures, edx, card, horse, position, mark);
  } else {
    const Kind& kind = kKinds[number - 1];
    HorseRecord shown = *horse;
    const uint32_t stat = TrueHorseStat(*horse);
    shown.speed = shown.jump = stat;
    shown.attack = shown.destruction = kind.strength ? kind.strength : stat;
    auto*& title = reinterpret_cast<const char**>(kTitles)[kind.king_title];
    const char* stock = title;
    if (kind.title) title = kind.title;
    g_card(pictures, edx, card, &shown, position, mark);
    title = stock;
    if (const Bank* bank = *pictures; bank->count > kSheet) {
      auto* picture = reinterpret_cast<Quad*>(card + kPicture);
      const uint32_t cell = number - 1;
      picture->texture = bank->textures[kSheet];
      picture->u0 = cell % kSheetColumns * kCellU, picture->v0 = cell / kSheetColumns * kCellV;
      picture->u1 = picture->u0 + kCellU, picture->v1 = picture->v0 + kCellV;
    }
    DrawAbilities(pictures, card, horse->abilities);
    const uint32_t stats[kBarCount] = {shown.speed, shown.jump, shown.destruction, shown.attack};
    for (uint32_t i = 0; i < kBarCount; ++i)
      if (stats[i] > kStockLimit) std::memcpy(bar(i)[2].color, stat == kChaosHorse ? kGoldBar : kSilverBar, 3);
  }
  for (uint32_t i = 0; i < kBarCount; ++i) bar(i)[2].x1 = std::min(bar(i)[2].x1, bar(i)[1].x1);
}

// In place of sprintf in the five readers of the name.
int __cdecl PrintName(char* to, const char* format, const char* first, const char* second) {
  using PrintFn = int(__cdecl*)(char*, const char*, ...);
  const auto print = reinterpret_cast<PrintFn>(kPrint);
  for (const Kind& kind : kKinds)
    if (first == kind.first_word && !kind.king) return print(to, "%s", first);
  return print(to, format, first, second);
}

bool WordReadersMatch() {
  for (const WordReader& r : kWordReaders) {
    const uintptr_t call = r.compare + kReaderPrints;
    const uint32_t way = static_cast<uint32_t>(kPrint - (call + 5));
    uint8_t print[5] = {0xE8};
    std::memcpy(print + 1, &way, sizeof way);
    if (!hooks::Matches(call, print, sizeof print)) return false;
    const uint8_t compare[] = {0x83, static_cast<uint8_t>(0xF8 + r.reg), kWords, 0x72, 0x07};
    const uint8_t load[] = {0x8B, static_cast<uint8_t>(0x04 + 8 * r.reg), static_cast<uint8_t>(0x85 + 8 * r.reg), 0xE8, 0x00, 0x75, 0x00};
    if (!hooks::Matches(r.compare, compare, sizeof compare) || !hooks::Matches(r.compare + 12, load, sizeof load)) return false;
  }
  return true;
}

}  // namespace

int TrueHorseNumber(const HorseRecord& horse) {
  if ((horse.abilities & kMarkerMask) != kMarker) return 0;
  const uint32_t number = (horse.abilities & ~kOfChaos) >> 16 & 0xFF;
  if (number < 1 || number > kTrueHorses) return 0;
  const Kind& kind = kKinds[number - 1];
  return horse.breed == kind.breed && horse.model == kind.model ? static_cast<int>(number) : 0;
}

uint32_t TrueHorseStat(const HorseRecord& horse) {
  const int number = TrueHorseNumber(horse);
  return !number ? 0 : horse.abilities & kOfChaos || kKinds[number - 1].strength ? kChaosHorse : kMasterHorse;
}

const char* TrueHorseName(int number) {
  static char name[kTrueHorses][32];
  if (number < 1 || number > kTrueHorses) return "";
  char* to = name[number - 1];
  if (const Kind& kind = kKinds[number - 1]; !*to) std::snprintf(to, sizeof name[0], kind.king ? "%s King" : "%s", kind.first_word);
  return to;
}

HorseRecord MakeTrueHorse(int number, uint32_t seed, uint32_t stat) {
  const Kind& kind = kKinds[number - 1];
  Random random = {seed};
  HorseRecord h = {};
  h.breed = kind.breed;
  h.name1 = kWords + static_cast<uint32_t>(number) - 1;
  h.name2 = kKing;
  h.growth_kind = 3;
  h.growth_bits = 0xF;
  h.title = kind.king_title;
  h.experience = 5000;   // the game never changes a finished horse again
  h.model = kind.model;
  h.element = random.Below(3);
  // The horse's own ability and five others of 0-7. 8, 9 and 10 do nothing without their own model.
  h.abilities = 1u << kind.own_ability;
  for (int left = 5; left;) {
    const uint32_t bit = 1u << random.Below(8);
    if (h.abilities & bit) continue;
    h.abilities |= bit;
    --left;
  }
  h.abilities |= kMarker | static_cast<uint32_t>(number) << 16 | (stat >= kChaosHorse ? kOfChaos : 0);
  h.speed = kStockLimit;
  h.slow_gait = 160;
  uint32_t* const stats[] = {&h.attack, &h.jump, &h.destruction};
  for (int i = 0; i < 3; ++i) *stats[i] = i == kind.full_stat ? kStockLimit : 490 + random.Below(11);
  return h;
}

bool AddHorse(uint8_t* results, const HorseRecord& horse) {
  if (!Owned()) return false;
  // The list ends at its first empty place; with four horses in it the last one gives way.
  auto* drops = reinterpret_cast<HorseRecord*>(results + kDrops);
  std::copy_backward(drops, drops + kMaxDrops - 1, drops + kMaxDrops);
  drops[0] = horse;
  return true;
}

uint32_t OwnedTrueHorse(int number) {
  const HorseRecord* owned = Owned();
  uint32_t best = 0;
  for (uint32_t i = 0; owned && i < kOwned; ++i)
    if (TrueHorseNumber(owned[i]) == number) best = std::max(best, TrueHorseStat(owned[i]));
  return best;
}

void InstallKingHorses() {
  const auto is = [](uintptr_t a, const auto& sig) { return hooks::Matches(a, sig, sizeof sig); };
  if (!is(kBattleHorse, kSigBattle) || !is(0x00430B87, kSigBattle2) || !is(kSpeedGetter, kSigGetter) ||
      !is(kSpeedGetter + 0x5E, kSigSlowed) || !is(0x0072500C, kSig28) || !is(kCard, kSigCard) || !is(0x0056F6C7, kSigTitle) ||
      !is(0x0056FA61, kSigSpeedBar) || !is(kCardLabel, kSigLabel) || !is(kAttackLimit, kSigLimit) || !is(kHelpRows, kSigHelp) ||
      !WordReadersMatch()) {
    LOG("king horses: the horse code is not the expected one, not installed");
    return;
  }
  const auto detour = [](uintptr_t target, auto* hook, auto** original, const char* name) {
    return hooks::Detour(reinterpret_cast<void*>(target), reinterpret_cast<void*>(hook), reinterpret_cast<void**>(original), name);
  };
  if (!detour(kSpeedGetter, &Hook_Speed, &g_speed, "horse speed") || !detour(kCard, &Hook_Card, &g_card, "horse card") ||
      !detour(kBattleHorse, &Hook_BattleHorse, &g_battle_horse, "battle horse"))
    return;
  std::memcpy(g_first_words, reinterpret_cast<const void*>(kFirstWords), kWords * sizeof(char*));
  for (int i = 0; i < kTrueHorses; ++i) g_first_words[kWords + i] = kKinds[i].first_word;
  for (const WordReader& r : kWordReaders) {
    hooks::WriteValue<uint32_t>(r.compare + 15, reinterpret_cast<uint32_t>(g_first_words));
    hooks::WriteValue<uint8_t>(r.compare + 2, kWords + kTrueHorses);
    const uintptr_t call = r.compare + kReaderPrints;
    hooks::WriteValue<uint32_t>(call + 1, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(&PrintName) - (call + 5)));
  }
  hooks::WriteValue<uint16_t>(kAttackLimit + 2, kDemonicStrength);
  hooks::WriteValue<uint32_t>(kAttackLimit + 10, kDemonicStrength);
  hooks::WriteValue<uint8_t>(kHelpRows + 2, 5);
  LOG("king horses: installed");
}

}  // namespace dw6::game
