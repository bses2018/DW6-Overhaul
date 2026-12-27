#pragma once
// Own voices of the added officers (docs/re/character_import.md section 11, stage D, and section 13).

#include <cstdint>
#include <string>

namespace dw6::game {

// His voice group. 54 is left out: its first sound would have the number that means "none".
constexpr int VoiceGroupOf(int guest) { return guest < 2 ? 53 - guest : 53 + guest; }

// Reads mods\guests\<name>\voice.bin (English) or voice_jp.bin (Japanese), by [Audio] voice_language and with the other
// as a fallback, of each officer in `guests` (a bit per row of slot42_guests.h), and patches the sound code. Without
// both an officer with kMovesOwnVoice is silent, and the others keep their stand-in's voice. On a mismatch nothing is
// changed.
bool InstallSlot42Voice(uint32_t guests);

// After unittype.bin was loaded: frees the voice groups in the table. Returns the group of this officer, `stand_in` if
// he has no voice of his own.
int32_t Slot42VoiceGroup(int guest, int32_t (*units)[18], int count, int32_t stand_in);

// The sounds of a moveset set, for its cues 0x102 to 0x104: its sounds.bin. One set at a time. Call after
// InstallSlot42Voice and before the archive is opened. Without it, or on a mismatch, those cues stay silent.
constexpr int kSetSoundBank = 13 + 51;
bool InstallSetSounds(const char* who, const std::wstring& path);

// The two files (0 header, 1 sounds) of an added officer's sound bank, or that of a set, within archive entry 0x46F.
// False: the bank is not theirs, or there is no file.
bool VoiceBankSource(int bank, int which, uint32_t* offset, uint32_t* size);

}  // namespace dw6::game
