#pragma once
// The reward for an officer's personal stage on Master: life, Musou, attack and defence of 1,000 (docs/re/mythic_weapons.md 7).
namespace dw6::game {

void InstallFullStats();
// Which officers have it: internal number, 0-40 stock, then the added ones. Kept here only while the game runs; the
// challenges, which know who has won what, say it at the start and after a win. Counts from the next battle or level-up on.
void SetFullStats(int officer, bool has);

}  // namespace dw6::game
