// SPDX-License-Identifier: GPL-2.0-or-later
// Finds the saves of Dynasty Warriors 6 for the PlayStation 2 in a file the player has: the image of a memory card, or one
// save from it. Only read, and never trusted: everything in it can be wrong. What a save holds: docs/formats/save.md, 4.
#pragma once
#include <string>
#include <vector>

#include "core.h"

namespace ps2_card {

struct Found {
  bool japanese = false;  // Shin Sangoku Musou 5 Special
  std::string when;       // as the card says, empty: it does not
  std::string bytes;      // the save itself
};
struct Result {
  std::vector<Found> saves;
  std::string problem;  // in words for the player, if there is none
};
Result Open(const fs::path& path);
Result Search(const std::string& file);  // the same, for what was read already

// Is this whole save one this program knows? Its length and the number the game puts at its end say which one.
enum class Version { kNone, kOther, kEnglish, kJapanese };
Version VersionOf(const char* bytes, size_t size);

}  // namespace ps2_card
