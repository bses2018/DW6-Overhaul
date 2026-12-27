// SPDX-License-Identifier: GPL-2.0-or-later
// What the launcher knows (app.cpp) and how it shows it (pages.cpp). The catalogue and the checks of the games come from
// tools/manager: catalogue.json and dw6manager.py (JSON lines, docs/launcher.md).
#pragma once
#include <atomic>
#include <deque>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "core.h"
#include "imgui.h"


struct Game {
  std::string id, name, platform, tile, kind, exe, gives, ask, link, link_text;
  bool required = false, best = false;  // best: one of the few that add the most
  // found by the manager
  std::string path, title;
  std::vector<std::string> notes;
  bool ok = false, found = false;  // found: not pointed at by the player
};

struct Switch {
  std::string section, key, on = "1", off = "0", fallback = "0";
};
struct Option {
  Switch to;
  std::string name, about;
};
struct Extra {
  std::string game, with, without;
};
struct Entry {
  std::string id, tab, game, name, about, how, part, size, time, seal, officer, set, check, link, link_text;
  std::vector<std::string> needs, needs_any, needs_entries, files, files_game;
  std::vector<Option> options;
  std::vector<Extra> extras;
  Switch to;
  int outfit = 0, minutes = 0, mb = 0;  // the last two: roughly, for the sum
  bool required = false, switched = false, wanted = false;  // wanted: ticked when the launcher is new
  bool rough = false;  // experimental: never ticked by "Everything"
  // as it is now
  bool installed = false;
  int count = 0;    // outfits
  std::string why;  // what the installer said keeps it from being installed
  bool CanInstall() const { return how == "component" || how == "mod"; }  // the installer has a converter it runs
};
struct Tab {
  std::string id, name, about;
};
struct Setting {  // of the overhaul's menu in the game, with the value it comes with
  std::string section, key, fallback;
};
struct HdGroup {  // of the page HD pack: what it makes, and how long that took on the PC of the catalogue's "bench"
  std::string id, name, about;
  int mb = 0;
  double card = 0, processor = 0;  // seconds
};
struct MoveSet {
  std::string officer, key, name, game, about;
};

// The first ones are in the side menu, in this order.
enum Page { kPlay, kGames, kContent, kHd, kSaves, kHelp, kInstall, kPageCount };
enum SavesTab { kBackups, kEditor, kFromPs2 };
enum HelpTab { kProblems, kLogs, kUninstall };
extern const char* const kPageNames[kPageCount];

// What the installer has put into the game folder, by part.
struct Part {
  bool whole = true, old = false;  // old: this version of the overhaul makes it differently
  double bytes = 0;
};
// An install, an update or a removal, done by tools/manager in the background.
struct Job {
  enum State { kNone, kRunning, kDone } state = kNone;
  std::string kind;  // "install", "update", "remove", "putback", "drop", "hd" (HD textures), "bench" (how fast the card makes them)
  std::string text, wait, error;
  std::vector<std::string> notes;
  std::vector<std::pair<std::string, std::string>> left_out;  // part, why
  double done = 0, started = 0, ended = 0;
  int left = -1;  // seconds
  bool stopping = false, ok = false, cancelled = false;
  bool Running() const { return state == kRunning; }
};
constexpr size_t kKeepAutomatic = 20;  // copies of the saves made by themselves before a start

struct App {
  HWND window = nullptr;
  bool still = false;     // --screenshot: nothing is written, no thread is started
  bool game_closed = false; // --game-closed, for tests with folders of their own: as if the game did not run
  fs::path test_pick;     // --pick: what is chosen in such a run
  bool may_write = false; // --do in a run without a window: writes to the folders given on the command line
  Folders folders;
  Json settings;
  std::vector<std::wstring> python;
  std::string only_game;  // --game, for tests: this game folder and no other, also when it cannot be used
  bool only_pc = false;   // --only-pc, for tests: as if the player had no other game
  fs::path bin_dir;     // --bin-dir, for tests: where the built dinput8.dll is
  std::string problem;  // the launcher itself is incomplete

  std::vector<Game> games;
  std::vector<Tab> tabs;
  std::vector<Entry> entries;
  std::vector<Setting> table;
  std::map<std::string, std::string> officers;  // key -> name
  std::map<std::string, std::string> weapons;   // "lubu.halberd" -> what that choice on the page Movesets gives
  std::vector<MoveSet> sets;
  std::vector<HdGroup> hd;
  double hd_card = 0, hd_processor = 0;  // the seconds of the test textures there
  int hd_files = 0;        // pictures in mods/textures
  double hd_bytes = 0;
  std::string card;        // the name of the graphics card
  Ini ini;
  bool overhaul = false, reshade = false, memory = false, by_manager = false, game_there = false;
  std::string manager_version;

  std::set<std::string> wanted;  // entries ticked for the next install
  int page = kPlay, tab = 0, saves_tab = kBackups, help_tab = kProblems, log_page = 0;
  bool first_start = false;

  std::thread worker;
  std::mutex mutex;
  std::vector<std::string> arrived;  // lines of the manager not yet looked at
  std::atomic<bool> busy{false};
  bool looked = false;  // the games were checked at least once
  bool then_parts = false;  // the search is on its way; what is installed is asked next
  std::map<std::string, Part> parts;  // empty: nothing by the installer, or not known yet
  bool parts_known = false;
  bool own = false;     // it was taken over, but its officers were not made anew yet
  int copies = 0;       // files kept from an install that was taken over
  std::string copies_when;
  double copies_bytes = 0;
  double room = -1;     // free bytes on the drive of the game
  Job job;
  Control control;
  bool ask_close = false;
  std::string ask_remove;  // the entry, or "all"
  bool ask_reset = false, was_reset = false;  // Help: all settings of the menu
  std::deque<std::string> log;
  bool running = false;
  double running_checked = -100, scanned = -100;

  std::vector<SaveFile> saves;
  std::vector<Backup> backups;
  std::string save_message;
  bool save_good = true;
  int ask_restore = -1;
  char note[80] = "";
  std::string notice;  // the last thing that did not work

  std::map<std::string, ImVec4> places;  // where the buttons are on the screen, for --do
  std::string bring, clicked;          // for tests: the place to scroll to, and the last one that was clicked
};
extern App app;

void AddLog(const std::string& line);
void LoadAll();                 // settings, catalogue, state of the game folder
void Rescan();                  // what is installed and switched on
void LookForGames(bool wait);   // asks the manager: the games, what is installed, what can be
void LookAtParts(bool wait);    // the last two
void StartJob(const std::string& kind, const std::vector<std::string>& parts);
void StopJob();
bool PartOld();     // there is something newer for an installed part, or one was cut off
bool PartCutOff();  // the last job was cut off while it copied                 // something installed is of an older version
std::vector<std::string> Needing(const std::string& id);  // installed entries that need this one, directly or not
void TakeAnswers();             // what the manager said since the last frame
void SaveSettings();
fs::path GameFolder();
Game* FindGame(const std::string& id);
Entry* FindEntry(const std::string& id);
bool GameOk(const std::string& id);
bool Missing(const Entry& e, std::string* what);  // a game this entry cannot do without
std::string IniValue(const Switch& s);
bool SetIni(const std::string& section, const std::string& key, const std::string& value);
void SetGamePath(const std::string& id, const std::string& path);
void Play(bool dry);
bool PlayHeadless(bool dry);
void RefreshSaves();

// pages.cpp
void SetUpFonts();
void SetUpStyle();
void Frame();
extern RECT g_drag;  // the part of the title bar that moves the window
