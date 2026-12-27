#pragma once
// The added officers themselves: files, tables and the places that ask "is this an officer?"
// (docs/re/character_import.md, sections 11 and 12).

#include <cstdint>

#include "game/slot42_guests.h"

namespace dw6::game {

// `guests`: a bit per row of kGuestTable. Those of them whose files are there and whole.
uint32_t Slot42GuestsInstalled(uint32_t guests);
// Called by InstallSlot42 once the engine counts them. True if at least one of them is in place; the slot of
// one without his files stays locked and unlisted.
bool InstallSlot42Content(uint32_t guests = 1);
bool Slot42ContentActive();  // any of them
bool Slot42GuestActive(int officer);
const char* Slot42WeaponName(int guest, int rank);  // rank 0-3; null: none. For movesets.h
int Slot42LastOfficer();     // 40 while none is there
// Meng Huo is switched off but his files are installed: the name picture of unit type 41 reads "Meng Huo" then, so
// Yi Ji (the stock type 41) takes the name number he has while a slot is on.
void InstallYiJiName();

// ps2content.cpp, after a scenario file was read: stock unit types 41 and up move out of the added officers' way.
void Slot42FixScenario(uint8_t* file);

}  // namespace dw6::game
