// The seven True king horses, the Demonic Red Hare and Matsukaze: above the stock limit, won in a hard stage.
// docs/re/king_horses.md.
#pragma once
#include <cstdint>

namespace dw6::game {

// One horse of the save (8 at save + 0x2A08) and of the drop list of a won battle (4 at results + 0x148).
struct HorseRecord {
  uint32_t breed;        // 0-5; 6 or more = no horse
  uint32_t name2, name1;
  uint32_t growth_kind, growth_bits;
  uint32_t title, experience, model, element;
  uint32_t abilities;    // bits 0-10; a True horse also has its marker in bits 16-31
  uint32_t speed, slow_gait, attack, jump, destruction;
};
static_assert(sizeof(HorseRecord) == 0x3C);

// Numbers 1-9: Red Hare, Hex Mark, Shadow Runner, Ebon, Dapple, Auburn, Frost, Demonic Red Hare, Matsukaze. The number is
// in the saves of players: a new horse goes to the end.
constexpr int kTrueHorses = 9;

// The number of a True horse, 0 for any other horse.
int TrueHorseNumber(const HorseRecord& horse);
const char* TrueHorseName(int number);

// What a True horse has in every stat, by the difficulty it was won on. The Demonic Red Hare is always that of Chaos and has
// more attack and destruction. 0: any other horse.
constexpr uint32_t kMasterHorse = 550, kChaosHorse = 600;
uint32_t TrueHorseStat(const HorseRecord& horse);

// A finished True horse with six abilities and an element by chance. The stats in the record, by chance as well, are those of
// a stock king, for a game without the overhaul.
HorseRecord MakeTrueHorse(int number, uint32_t seed, uint32_t stat = kChaosHorse);

// Puts a horse at the front of the drop list. The game's results screen then shows its card, asks for a place when all 8
// are taken, and saves it.
bool AddHorse(uint8_t* results, const HorseRecord& horse);

// The stat of the best one the player has; 0: none.
uint32_t OwnedTrueHorse(int number);

// Horses with a look of their own (mods\horses\<folder>, tools/wo3u/demonic_horse.py) on the model number of the Red Hare
// King. Their row of the type table has this colour. The game takes a colour of that model along, up to the unit (+0x0D),
// but never uses it.
struct HorseLook {
  uint8_t colour;
  const wchar_t* folder;
  const char* name;
};
constexpr uint8_t kDemonicColour = 0x44, kMatsukazeColour = 0x45;
constexpr HorseLook kHorseLooks[] = {{kDemonicColour, L"demonic", "Demonic Red Hare"}, {kMatsukazeColour, L"matsukaze", "Matsukaze"}};
constexpr uint32_t kRedHareModel = 0x40;
constexpr uintptr_t kPlayerHorseRows = 0x00774EF0 + 11 * 14;   // two rows of 14 bytes: model, colour, ...

}  // namespace dw6::game
