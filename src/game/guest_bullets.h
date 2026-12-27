#pragma once
// Own rows of the bullet table for the added officers (docs/re/guest_bullets.md).
//
// The game's table has 256 rows and an attack names one with a byte.  The rows of mods\guests\<name>\bullets.bin go
// behind the game's; when an attack of that officer's motion set names one of his numbers, his own row is used.
// Everybody else keeps the game's rows.  Nothing is patched before the first AddGuestBullets with a file.

#include <string>

namespace dw6::game {

// Null when the file can be used, else what is wrong with it.  A missing file counts as wrong only if `needed`.
// Changes nothing, may be called again.
const char* CheckGuestBullets(const std::wstring& file, bool needed);

// The attacks of `motion_set` use the rows of the file from the next battle on.  Before the first battle is loaded.
// True also without a file.
bool AddGuestBullets(int motion_set, const std::wstring& file);

}  // namespace dw6::game
