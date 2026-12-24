#pragma once
// Meng Huo's own voice (docs/re/character_import.md section 11, stage D).

#include <cstdint>

namespace dw6::game {

constexpr int kGuestVoiceGroup = 53;

// Reads mods\guests\menghuo\voice.bin and patches the sound code. Without the file, or on any mismatch, nothing
// is changed.
bool InstallSlot42Voice();

// After unittype.bin was loaded: frees voice group 53 in the table. Returns the group for officer 41, `stand_in`
// if his voice is not available.
int32_t Slot42VoiceGroup(int32_t (*units)[18], int count, int32_t stand_in);

}  // namespace dw6::game
