#pragma once
// A 42nd officer slot (docs/re/character_import.md section 11). Stage A: the engine counts 42 officers and
// "none" is 42 instead of 41, but slot 41 is locked, so nothing changes for the player.

#include <cstdint>

namespace dw6::game {

constexpr int kStockOfficers = 41;
constexpr int kOfficerCount = 42;  // the engine's "none" value too
constexpr uint32_t kOfficerRecord = 0xA8;

// Setting `menghuo`. Needs the PS2 content and roster.cpp's save hooks: they own the save copies this
// module follows. Verifies every site first and patches nothing on a mismatch.
void InstallSlot42();

// The live officer records (kOfficerCount or more, kOfficerRecord bytes each), or null while the slot is off.
const uint8_t* Slot42Records();

// Save hooks, called by roster.cpp and ps2content.cpp; no-ops while the slot is off.
void Slot42OnNewSave(uint8_t* save);      // the save object at `save` was built with the new-save values
void Slot42OnSaveLoaded(uint8_t* live);   // staging was copied into the live save (after the PS2 half)
void Slot42BeforeStore(uint8_t* live);    // the live save is about to be copied to staging
void Slot42AfterStore(uint8_t* staging);  // ... and has been
void Slot42OnSaveRead(uint8_t* staging);  // save.dat was read into staging
void Slot42OnSaveWritten(const uint8_t* staging);  // staging was written to save.dat

}  // namespace dw6::game
