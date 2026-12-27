#pragma once
// What the overhaul menu shows (docs/overhaul_menu.md): the pages, their sections and settings, with the words for the
// player. The values, their defaults and limits belong to core/config.cpp; how it looks belongs to menu_draw.cpp and
// overlay.cpp. Settings that only the ini has are listed in the document, with the reason.

#include <windows.h>

#include <span>
#include <string>
#include <vector>

#include "dw6ov_api.h"

namespace dw6::menu {

enum class Page { kDisplay, kGraphics, kGameplay, kControls, kChallenges, kCount };
constexpr int kPageCount = static_cast<int>(Page::kCount);
extern const char* const kPageNames[kPageCount];

enum class Applies {
  kNow,
  kBattle,  // from the next battle
  kStart,   // the next time the game starts
  kScreen,  // the same, or when the resolution is changed in the game's options
};

struct Choice {
  const char* name;
  float value;  // as stored; the order in the menu can be another one
};

// A line of text under a setting or a heading. Empty: none.
struct Note {
  std::string text;
  bool alert = false;
};

struct Item {
  Page page;
  const char* section;
  const char* key;    // in dw6overhaul.ini
  const char* label;  // drawn in capitals
  const char* help;   // plain words; what it applies to and the default are added to it
  std::span<const Choice> choices;    // empty: a number
  float min = 0, max = 0, step = 0;   // of a number
  const char* format = nullptr;       // of a number, or of a value of the player's that is not in the list
  Applies applies = Applies::kNow;
  bool advanced = false;                                   // in the folded part at the end of the page
  const char* (*blocked)(const DW6OV_Settings&) = nullptr;  // why it cannot be changed now, or null
  bool (*due)() = nullptr;                                 // kNow, but this change waits for the next start
  Note (*note)(const DW6OV_Settings&) = nullptr;
};

std::span<const Item> Items();

// The page Challenges has no settings. It shows the personal battles (game/challenges.cpp), to read only.
struct Challenge {
  const char* section;
  std::string officer, battle, state;     // the row
  std::string name, help, note, foot;     // the explanation
  bool won;                               // nothing more to win here
};
// Those of the officers and battles that are there. Read again twice a second, or now.
const std::vector<Challenge>& Challenges(bool now = false);

constexpr size_t kLongestHelp = 330;  // letters: the help has to fit under the page at 1280x720 too

extern HWND g_window;  // the game's, for the note about HDR in Windows

// Lines under the page's name / under a section's heading.
Note PageNote(Page page, const DW6OV_Settings& s);
Note SectionNote(Page page, const char* section, const DW6OV_Settings& s);

float Value(const Item& item);
float Default(const Item& item);
int Index(const Item& item, float value);  // of the choice, -1: not in the list
std::string Shown(const Item& item, float value);
// The next choice or step in this direction; the same value at the end. `by` steps at once for a number.
float Step(const Item& item, float value, int direction, int by = 1);
const char* When(Applies applies);  // "Applies at once."
const char* Tag(Applies applies);   // "next start", or null

}  // namespace dw6::menu
