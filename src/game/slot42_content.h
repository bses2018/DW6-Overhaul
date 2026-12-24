#pragma once
// The officer in slot 41: Meng Huo (docs/re/character_import.md section 11, stage B).

#include <cstdint>

namespace dw6::game {

// Called by InstallSlot42 once the engine counts 42 officers. True if his files are there and everything is
// in place; otherwise slot 41 stays locked and unlisted.
bool InstallSlot42Content();
bool Slot42ContentActive();
// The slot is switched off but his files are installed: the name picture of unit type 41 reads "Meng Huo" then, so
// Yi Ji (the stock type 41) takes the name number he has while the slot is on.
void InstallYiJiName();

// ps2content.cpp, after a scenario file was read: stock unit type 41 (Yi Ji) is row 331 now.
void Slot42FixScenario(uint8_t* file);

}  // namespace dw6::game
