#pragma once
// Officer slots after the game's 41 (docs/re/character_import.md, sections 11 and 12): the engine counts more
// officers, and "nobody" moves from 41 to the first number behind them. Who they are: slot42_guests.h.

#include <cstdint>

#include "game/slot42_guests.h"

namespace dw6::game {

constexpr uint32_t kOfficerRecord = 0xA8;

// The settings of slot42_guests.h. Needs roster.cpp's save hooks and InstallOfficerSites of ps2content.cpp (with or without
// the PS2 content): they own the save copies this module follows. Verifies every site first and patches nothing on a mismatch.
void InstallSlot42();

// The live officer records (kOfficerRecord bytes each, up to the last added officer), or null while no slot is on.
const uint8_t* Slot42Records();

// Save hooks, called by roster.cpp and ps2content.cpp; no-ops while the slots are off.
void Slot42OnNewSave(uint8_t* save);      // the save object at `save` was built with the new-save values
void Slot42OnSaveLoaded(uint8_t* live);   // staging was copied into the live save (after the PS2 half)
void Slot42BeforeStore(uint8_t* live);    // the live save is about to be copied to staging
void Slot42AfterStore(uint8_t* staging);  // ... and has been
void Slot42OnSaveRead(uint8_t* staging);  // save.dat was read into staging
void Slot42OnSaveWritten(const uint8_t* staging);  // staging was written to save.dat

}  // namespace dw6::game
