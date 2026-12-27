// SPDX-License-Identifier: GPL-2.0-or-later
// Everything of the launcher that draws nothing: text, JSON, the overhaul's ini, processes, folders, saves.
// Text, JSON reader and process helpers were adapted from the launcher of the author's Dynasty Warriors 8 port
// (dw8_launcher_core.cpp, GPL-2.0-or-later), which follows OCTR's launcher; the rest is new. See README.md.
#pragma once
#include <windows.h>

#include <ctime>
#include <filesystem>
#include <functional>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

namespace fs = std::filesystem;

// ---- text and files ------------------------------------------------------------------------------------------------------
std::wstring Widen(const std::string& s);
std::string Narrow(const std::wstring& w);
std::string PathText(const fs::path& p);
fs::path TextPath(const std::string& s);
std::string Trim(std::string s);
bool SameWord(const std::string& a, const std::string& b);  // capitals do not matter
bool ReadFile(const fs::path& p, std::string& out);
bool WriteFileAtomic(const fs::path& p, const std::string& text);
bool Exists(const fs::path& p);
std::string BytesText(uintmax_t bytes);
std::string TimeText(std::time_t t);
std::time_t FileTimeOf(const fs::path& p);
// The last `most` lines of a file, however long it is.
std::vector<std::string> Tail(const fs::path& p, size_t most);

// ---- JSON ------------------------------------------------------------------------------------------------------------------
struct Json {
  enum Type { Null, Bool, Number, String, Array, Object } type = Null;
  bool b = false;
  double n = 0;
  std::string s;
  std::vector<Json> a;
  std::vector<std::pair<std::string, Json>> o;
  const Json* Find(const std::string& key) const;
  std::string Str(const std::string& key, const std::string& fallback = "") const;
  bool Is(const std::string& key, bool fallback = false) const;
  double Num(const std::string& key, double fallback = 0) const;
  std::vector<std::string> List(const std::string& key) const;  // an array of strings
  Json& Set(const std::string& key, Json value);
  static Json Of(const std::string& s);
  static Json Of(bool b);
  static Json Of(double n);
  std::string Dump(int indent = 0) const;
};
bool ParseJson(const std::string& text, Json& out, std::string* error = nullptr);

// ---- dw6overhaul.ini -----------------------------------------------------------------------------------------------------
// Sections and keys as Windows reads them. Set() changes one value on disk and leaves every other byte as it is.
struct Ini {
  fs::path path;
  std::string text;
  std::time_t time = 0;
  void Load(const fs::path& p);
  void Refresh();  // when somebody else changed the file
  std::string Get(const std::string& section, const std::string& key, const std::string& fallback = "") const;
  bool Set(const std::string& section, const std::string& key, const std::string& value, std::string* error);
};

// ---- processes -----------------------------------------------------------------------------------------------------------
std::wstring CommandLine(const std::vector<std::wstring>& args);
using LineSink = std::function<void(const std::string&)>;
// Runs a console program without a window and at low priority; its output goes to `sink` line by line. -1: it did not start.
// `control`: while it runs, a pipe to its standard input; whoever holds the lock may write to it.
struct Control {
  std::mutex lock;
  HANDLE pipe = nullptr;
  bool Send(const std::string& line);  // false: nothing is running
};
int RunLines(const std::vector<std::wstring>& args, const fs::path& folder, const LineSink& sink, std::string* error, Control* control = nullptr);
bool ProcessRunning(const wchar_t* image);
// Starts the game: its folder as the working directory, normal priority whatever this program runs at. dry: only says so.
bool StartGame(const fs::path& game, bool dry, const LineSink& log, std::string* error);

// ---- folders -------------------------------------------------------------------------------------------------------------
struct Folders {
  fs::path exe, root, data, saves, backups;  // root: the folder with tools\manager; data: the launcher's own files
  fs::path Settings() const { return data / L"manager-settings.json"; }
  fs::path Log() const { return data / L"launcher.log"; }
  fs::path Manager() const { return root / L"tools" / L"manager"; }
};
Folders FindFolders();
std::vector<std::wstring> FindPython(const fs::path& root);  // the command, or empty
fs::path WindowsFonts();

// ---- saves ---------------------------------------------------------------------------------------------------------------
extern const char* const kSaveFiles[5];
struct SaveFile {
  std::string name;
  bool there = false;
  uintmax_t bytes = 0;
  std::time_t time = 0;
};
std::vector<SaveFile> SavesIn(const fs::path& folder);
struct Backup {
  fs::path folder;
  std::string made, note;
  bool automatic = false;
  std::vector<SaveFile> files;
};
std::vector<Backup> Backups(const fs::path& folder);  // newest first
// All save files together, compared after the copy. `kind`: "", "start" or "before-restore".
bool BackUpSaves(const Folders& f, const std::string& note, const std::string& kind, std::string* message, fs::path* made = nullptr);
// The saves as they were then: files the backup has are put back, files it did not have go. A backup of today's is made first.
bool RestoreSaves(const Folders& f, const Backup& b, std::string* message);
// Keeps the newest `most` copies that were made by themselves before a start. The others are never deleted.
int PruneBackups(const fs::path& folder, size_t most);
bool SavesChangedSince(const Folders& f, const std::vector<Backup>& list);
