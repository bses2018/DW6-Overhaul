#pragma once
// More than two outfits per officer ([Content] extra_outfits; docs/re/more_outfits.md).

#include <cstdint>

namespace dw6::game {

constexpr int kMaxOutfits = 9;  // 1 and 2 are the game's own, 3-9 come from mods\outfits\<officer>\<slot>
constexpr int kEvolvedSlot = 8;  // the outfit evolved_aura.cpp draws around

// The outfits an officer can wear now, by slot number, and which of them is chosen (kMaxOutfits: none of them).
struct OutfitRow {
  int count, chosen;
  uint8_t slot[kMaxOutfits];
};

// What a human player wears in this battle: the player (0 or 1), or -1 if `unit` is not a player's unit of the running
// battle. `outfit` is 3-9, or 0 for the game's own two.
int PlayerOutfit(const void* unit, int& officer, int& outfit);

// True while the transformation of this player's officer lasts that he has called up himself ([Content] transform = 3).
bool CalledTransformation(const void* unit);

// Officers whose evolved outfit is installed (looked up at the start, with extra_outfits on).
int EvolvedOutfits();

// outfit_diamonds.cpp: draws the row in the first of the two sprites the game keeps for its diamonds. `right_top` is
// where the game's own diamonds end on the right. False if it cannot; the sprites are untouched then.
bool SetOutfitDiamonds(uint8_t* sprites, const float* right_top, const OutfitRow& row);
// Gives the two sprites back to the game's own code.
void ResetOutfitDiamonds(uint8_t* sprites);

}  // namespace dw6::game
