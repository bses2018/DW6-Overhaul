// SPDX-License-Identifier: GPL-2.0-or-later
#include "app.h"

#include <algorithm>
#include <cstdio>
#include <fstream>

App app;
const char* const kPageNames[kPageCount] = {"Play", "Your games", "Content", "HD pack", "Saves", "Help", "Install"};

void AddLog(const std::string& line) {
  std::lock_guard lock(app.mutex);
  app.log.push_back(line);
  while (app.log.size() > 500) app.log.pop_front();
  if (app.still && !app.may_write) return;
  std::ofstream f(app.folders.Log(), std::ios::binary | std::ios::app);
  f << TimeText(std::time(nullptr)) << "  " << line << "\r\n";
}

void LogAssert(const char* what, const char* file, int line) {
  static int count = 0;
  if (++count <= 20) AddLog(std::string("assert: ") + what + " (" + file + ":" + std::to_string(line) + ")");
}

Game* FindGame(const std::string& id) {
  for (Game& g : app.games)
    if (g.id == id) return &g;
  return nullptr;
}
Entry* FindEntry(const std::string& id) {
  for (Entry& e : app.entries)
    if (e.id == id) return &e;
  return nullptr;
}
bool GameOk(const std::string& id) {
  const Game* g = FindGame(id);
  return g && g->ok;
}

fs::path GameFolder() {
  const Game* g = FindGame("pc");
  return g && !g->path.empty() ? TextPath(g->path).make_preferred() : fs::path();
}

bool Missing(const Entry& e, std::string* what) {
  std::string names;
  const auto add = [&](const std::string& id, const char* between) {
    if (const Game* g = FindGame(id)) names += (names.empty() ? "" : between) + g->name + " (" + g->platform + ")";
  };
  for (const std::string& id : e.needs)
    if (!GameOk(id)) add(id, " and ");
  if (!e.needs_any.empty() && std::none_of(e.needs_any.begin(), e.needs_any.end(), GameOk))
    for (const std::string& id : e.needs_any) add(id, " or ");
  if (what) *what = names;
  return !names.empty();
}

static std::string FieldOf(const std::string& game) { return game == "pc" ? "game" : game; }  // as mgr_json.py FIELD

void SaveSettings() {
  if (app.still && !app.may_write) return;
  Json want;
  want.type = Json::Array;
  for (const std::string& id : app.wanted) want.a.push_back(Json::Of(id));
  app.settings.Set("wanted", want);
  if (!WriteFileAtomic(app.folders.Settings(), app.settings.Dump() + "\n")) app.notice = "The launcher's settings could not be written.";
}

static Switch SwitchOf(const Json& j) {
  return {j.Str("section"), j.Str("key"), j.Str("on", "1"), j.Str("off", "0"), j.Str("default", "0")};
}

static bool ReadJson(const fs::path& p, Json& out) {
  std::string text, error;
  if (ReadFile(p, text) && ParseJson(text, out, &error)) return true;
  app.problem = PathText(p.filename()) + (text.empty() ? " is missing" : " is damaged: " + error) + ". Unzip the download again.";
  AddLog(app.problem);
  return false;
}

static void ReadCatalogue() {
  Json j;
  if (app.folders.root.empty()) {
    app.problem = "The folder \"tools\" of the download is missing next to the launcher. Unzip the whole download again.";
    return;
  }
  if (ReadJson(app.folders.Manager() / L"catalogue.json", j)) {
    for (const Json& g : j.Find("games")->a)
      app.games.push_back({g.Str("id"), g.Str("name"), g.Str("platform"), g.Str("tile"), g.Str("kind"), g.Str("exe"), g.Str("gives"), g.Str("ask"), g.Str("link"), g.Str("link_text"), g.Is("required"), g.Is("best")});
    for (const Json& t : j.Find("tabs")->a) app.tabs.push_back({t.Str("id"), t.Str("name"), t.Str("about")});
    for (const Json& x : j.Find("entries")->a) {
      Entry e;
      e.id = x.Str("id"), e.tab = x.Str("tab"), e.game = x.Str("game"), e.name = x.Str("name"), e.about = x.Str("about");
      e.how = x.Str("how"), e.part = x.Str("part"), e.size = x.Str("size"), e.time = x.Str("time"), e.seal = x.Str("seal");
      e.officer = x.Str("officer"), e.set = x.Str("set"), e.check = x.Str("check");
      e.needs = x.List("needs"), e.needs_any = x.List("needs_any"), e.needs_entries = x.List("needs_entries");
      e.files = x.List("files"), e.files_game = x.List("files_game");
      e.outfit = int(x.Num("outfit")), e.minutes = int(x.Num("minutes")), e.mb = int(x.Num("mb")), e.required = x.Is("required"), e.wanted = x.Is("wanted"), e.rough = x.Is("rough");
      e.link = x.Str("link"), e.link_text = x.Str("link_text");
      if (const Json* s = x.Find("switch")) e.to = SwitchOf(*s), e.switched = true;
      if (const Json* o = x.Find("options"))
        for (const Json& one : o->a) e.options.push_back({SwitchOf(one), one.Str("name"), one.Str("about")});
      if (const Json* o = x.Find("extras"))
        for (const Json& one : o->a) e.extras.push_back({one.Str("game"), one.Str("with"), one.Str("without")});
      app.entries.push_back(e);
    }
    const Json& hd = *j.Find("hd");
    app.hd_card = hd.Find("bench")->Num("card"), app.hd_processor = hd.Find("bench")->Num("processor");
    for (const Json& g : hd.Find("groups")->a) app.hd.push_back({g.Str("id"), g.Str("name"), g.Str("about"), int(g.Num("mb")), g.Num("card"), g.Num("processor")});
    for (const auto& [key, name] : j.Find("officers")->o) app.officers[key] = name.s;
    for (const auto& [officer, sets] : j.Find("weapons")->o)
      for (const auto& [key, text] : sets.o) app.weapons[officer + "." + key] = text.s;
  }
  fs::path table = app.folders.root / L"launcher" / L"data" / L"settings.json";
  if (ReadJson(table, j))
    for (const Json& x : j.Find("settings")->a) app.table.push_back({x.Str("section"), x.Str("key"), x.Find("default")->Dump()});
}

// The flag "Large Address Aware" in the program's header.
static bool LargeAddress(const fs::path& exe) {
  std::ifstream f(exe, std::ios::binary);
  char d[4096] = {};
  f.read(d, sizeof d);
  if (f.gcount() < 0x100 || d[0] != 'M' || d[1] != 'Z') return false;
  const uint32_t pe = *reinterpret_cast<const uint32_t*>(d + 0x3C);
  return pe + 24 < sizeof d && (*reinterpret_cast<const uint16_t*>(d + pe + 22) & 0x20);
}

// The size of the unpacked menu sheet tells whether the horse pictures are in it (src/game/ps2content.cpp).
static bool HorseCards(const fs::path& sheet) {
  std::ifstream f(sheet, std::ios::binary);
  uint32_t head[4] = {};
  f.read(reinterpret_cast<char*>(head), sizeof head);
  return f.gcount() == sizeof head && (head[2] == 43803740 || head[2] == 34890908 || head[2] == 41706572 || head[2] == 32793740 || head[2] == 31220764 || head[2] == 22307932);
}

// "<file under mods>=<size>": a file that is there with and without the part, and tells it by its size.
static bool OfSize(const fs::path& mods, const std::string& check) {
  const auto at = check.find('=');
  std::error_code ec;
  const auto size = fs::file_size(mods / TextPath(check.substr(0, at)), ec);
  return !ec && std::to_string(size) == check.substr(at + 1);
}

void Rescan() {
  app.scanned = ImGui::GetCurrentContext() ? ImGui::GetTime() : 0;
  const fs::path game = GameFolder(), mods = game / L"mods";
  app.game_there = !game.empty() && Exists(game / L"DW6_WIN.exe");
  app.overhaul = app.game_there && Exists(game / L"dinput8.dll");
  app.reshade = app.game_there && Exists(game / L"d3d9.dll");
  app.memory = app.game_there && LargeAddress(game / L"DW6_WIN.exe");
  app.by_manager = app.game_there && Exists(game / L"dw6overhaul_install" / L"install.json");
  app.ini.Load(game / L"dw6overhaul.ini");
  app.sets.clear();
  std::error_code ec;
  int looks[10] = {};
  app.hd_files = 0, app.hd_bytes = 0;
  if (app.game_there)
    for (fs::directory_iterator f(mods / L"textures", ec), end; !ec && f != end; f.increment(ec)) {
      std::error_code no;
      if (f->path().extension() == L".dds") ++app.hd_files, app.hd_bytes += double(f->file_size(no));
    }
  ec.clear();
  if (app.game_there) {
    for (fs::directory_iterator o(mods / L"outfits", ec), end; !ec && o != end; o.increment(ec))
      for (int n = 3; n < 10; ++n)
        if (Exists(o->path() / std::to_string(n) / L"body.g1m")) ++looks[n];
    for (fs::directory_iterator o(mods / L"movesets", ec), end; !ec && o != end; o.increment(ec)) {
      std::error_code inner;
      for (fs::directory_iterator s(o->path(), inner), stop; !inner && s != stop; s.increment(inner)) {
        if (!Exists(s->path() / L"set.ini")) continue;
        Ini one;
        one.Load(s->path() / L"set.ini");
        const std::string key = PathText(s->path().filename());
        app.sets.push_back({PathText(o->path().filename()), key, one.Get("Set", "name", key), one.Get("Set", "game"), one.Get("Set", "about")});
      }
    }
  }
  std::sort(app.sets.begin(), app.sets.end(), [](const MoveSet& a, const MoveSet& b) { return a.officer != b.officer ? a.officer < b.officer : a.key < b.key; });
  for (Entry& e : app.entries) {
    const auto all = [](const std::vector<std::string>& files, const fs::path& in) {
      return std::all_of(files.begin(), files.end(), [&](const std::string& f) { return Exists(in / TextPath(f)); });
    };
    e.count = e.outfit ? looks[e.outfit] : 0;
    e.installed = app.game_there && (e.outfit ? e.count > 0 : e.check == "laa" ? app.memory : !e.set.empty() ?
        std::any_of(app.sets.begin(), app.sets.end(), [&](const MoveSet& s) { return s.officer == e.officer && s.key == e.set; }) :
        e.check == "horse_cards" ? HorseCards(mods / L"ui" / L"station_e.lzp") :
        e.check.find('=') != std::string::npos ? OfSize(mods, e.check) :
        (!e.files.empty() || !e.files_game.empty()) && all(e.files, mods) && all(e.files_game, game));
    // The installer's record knows better than a look at one file: a part it did not finish, or shared files of another.
    if (app.by_manager && app.parts_known && !e.part.empty() && e.set.empty()) {
      const auto part = app.parts.find(e.part);
      if (part != app.parts.end()) e.installed = part->second.whole;
      else if (e.how == "mod") e.installed = false;
    }
  }
}

std::string IniValue(const Switch& s) { return app.ini.Get(s.section, s.key, s.fallback); }

bool SetIni(const std::string& section, const std::string& key, const std::string& value) {
  if (app.still && !app.may_write) return false;
  if (!app.game_there) return app.notice = "Choose the game folder first, under Your games.", false;
  if (app.job.Running()) return app.notice = "Wait until the launcher has finished its work in the game folder.", false;
  // The overhaul writes the whole file while the game runs, and would put the old value back.
  if (ProcessRunning(L"DW6_WIN.exe")) return app.notice = "The game is running. Close it first, or change this in the game's overhaul menu (F10).", false;
  std::string error;
  if (!app.ini.Set(section, key, value, &error)) return app.notice = error, AddLog(error), false;
  AddLog("[" + section + "] " + key + "=" + value);
  app.notice.clear();
  return true;
}

static void Take(const std::string& line) {
  Json j;
  if (line.empty()) return;
  if (line[0] != '{' || !ParseJson(line, j)) return AddLog("manager: " + line);
  const std::string event = j.Str("event");
  if (event == "hello") app.manager_version = j.Str("version");
  Job& job = app.job;
  if (event == "log") return AddLog(j.Str("text"));
  if (event == "error") {
    AddLog("manager: " + j.Str("text"));
    if (job.Running()) job.error = j.Str("text");
    else app.notice = "The check of your games stopped: " + j.Str("text");
  }
  if (event == "progress") {
    job.text = j.Str("text"), job.done = j.Num("done"), job.left = int(j.Num("left", -1)), job.wait.clear();
    if (const Json* left = j.Find("left"); !left || left->type != Json::Number) job.left = -1;
  }
  if (event == "bench") app.settings.Set("hd_card", Json::Of(j.Num("card"))), app.settings.Set("hd_processor", Json::Of(j.Num("processor")));
  if (event == "wait") job.wait = j.Str("text");
  if (event == "note" && std::find(job.notes.begin(), job.notes.end(), j.Str("text")) == job.notes.end()) job.notes.push_back(j.Str("text"));
  if (event == "left_out") job.left_out.emplace_back(j.Str("id"), j.Str("why"));
  if (event == "end" && job.Running()) job.ok = j.Is("ok"), job.cancelled = j.Is("cancelled"), job.done = job.ok ? 1 : job.done;
  if (event == "record") {
    app.own = j.Is("own");
    app.copies = int(j.Num("copies")), app.copies_when = j.Str("copies_when"), app.copies_bytes = j.Num("copies_bytes");
    app.parts.clear(), app.parts_known = true, Rescan();
  }
  if (event == "part") app.parts[j.Str("id")] = {j.Is("whole", true), j.Is("old"), j.Num("bytes")}, Rescan();
  if (event == "component")
    for (Entry& e : app.entries)
      if (e.part == j.Str("id")) e.why = j.Str("why");
  if (event == "room") app.room = j.Num("free", -1);
  if (event != "game") return;
  Game* g = FindGame(j.Str("id"));
  if (!g || (app.only_pc && !g->required)) return;
  if (g->required && !app.only_game.empty() && TextPath(j.Str("path")).lexically_normal() != TextPath(app.only_game).lexically_normal()) return;
  g->path = j.Str("path"), g->title = j.Str("title"), g->notes = j.List("notes"), g->ok = j.Is("ok");
  g->found = j.Str("source") == "found";
  if (g->id == "pc") Rescan();
}

void TakeAnswers() {
  std::vector<std::string> lines;
  {
    std::lock_guard lock(app.mutex);
    lines.swap(app.arrived);
  }
  for (const std::string& line : lines) Take(line);
  if (app.busy || !app.worker.joinable()) return;
  app.worker.join();
  if (app.then_parts) app.looked = true, app.then_parts = false, LookAtParts(false);
  if (!app.job.Running()) return;
  // The job is over, also when its process died without an "end".
  Job& job = app.job;
  job.state = Job::kDone, job.ended = ImGui::GetTime(), job.wait.clear();
  AddLog("job: " + job.kind + (job.ok ? " finished" : job.cancelled ? " stopped" : " not finished: " + job.error));
  Rescan();
  if (app.first_start && app.overhaul) app.settings.Set("set_up", Json::Of(true)), app.first_start = false;
  std::erase_if(app.wanted, [](const std::string& id) { const Entry* e = FindEntry(id); return !e || e->installed; });
  SaveSettings();
  if (job.kind == "bench") {  // no page of its own
    if (!job.ok && !job.cancelled) app.notice = "Your graphics card could not be measured: " + (job.error.empty() ? "Help > Log says why." : job.error + ".");
    job = {};
  }
  LookAtParts(false);
}

// Runs commands of the manager one after the other in the background; their lines come in through TakeAnswers.
static bool Ask(const std::vector<std::vector<std::wstring>>& commands, Control* control = nullptr) {
  if (app.busy || app.folders.root.empty()) return false;
  if (app.python.empty()) {
    app.notice = "Python is missing: the folder \"python\" of the download is not next to the launcher.";
    return false;
  }
  if (app.worker.joinable()) app.worker.join();
  std::vector<std::vector<std::wstring>> all;
  for (const auto& command : commands) {
    std::vector<std::wstring> args = app.python;
    for (const wchar_t* a : {L"-I", L"-B", L"-X", L"utf8"}) args.push_back(a);
    args.push_back((app.folders.Manager() / L"dw6manager.py").wstring());
    args.insert(args.end(), command.begin(), command.end());
    for (const std::wstring& a : {std::wstring(L"--json"), std::wstring(L"--settings"), app.folders.Settings().wstring()}) args.push_back(a);
    if (command[0] != L"games") {
      if (!app.bin_dir.empty()) args.push_back(L"--bin-dir"), args.push_back(app.bin_dir.wstring());
      for (const Game& g : app.games)  // those the search found are not in the settings file
        if (g.found && g.ok) args.push_back(L"--" + Widen(g.id == "jp_ps2" ? "jp-ps2" : FieldOf(g.id))), args.push_back(TextPath(g.path).wstring());
    }
    all.push_back(args);
  }
  app.busy = true;
  app.worker = std::thread([all, control] {
    for (const auto& args : all) {
      std::string error;
      const int code = RunLines(args, app.folders.data, [](const std::string& line) {
        std::lock_guard lock(app.mutex);
        app.arrived.push_back(line);
      }, &error, control);
      if (code < 0 || code > 3) AddLog("manager: ended with " + std::to_string(code) + " " + error);
    }
    app.busy = false;
    if (app.window) PostMessageW(app.window, WM_NULL, 0, 0);
  });
  return true;
}

static void Finish(bool wait) {
  while (wait && app.worker.joinable()) {
    if (app.busy) Sleep(20);
    TakeAnswers();
  }
}

void LookForGames(bool wait) {
  if (Ask({{L"games"}})) app.then_parts = true, Finish(wait);
}

void LookAtParts(bool wait) {
  if (app.game_there) Ask({{L"status"}, {L"check"}}), Finish(wait);
}

void StartJob(const std::string& kind, const std::vector<std::string>& parts) {
  if (app.job.Running() || (app.still && !app.may_write)) return;
  std::vector<std::wstring> args = {kind == "remove" ? L"remove" : kind == "putback" || kind == "drop" ? L"putback" : kind == "hd" || kind == "bench" ? L"hd" : L"install", L"--control"};
  std::wstring list;
  for (const std::string& p : parts) list += (list.empty() ? L"" : L",") + Widen(p);
  if (kind == "update") args.push_back(L"--update");
  else if (kind == "drop") args.push_back(L"--drop");
  else if (kind == "putback") {}
  else if (kind == "bench") args.push_back(L"--bench");
  else if (kind == "hd") args.push_back(L"--groups"), args.push_back(list);
  else if (kind == "remove" && parts.empty()) args.push_back(L"--all");
  else args.push_back(L"--parts"), args.push_back(list);
  SaveSettings();
  app.job = {};
  app.job.kind = kind, app.job.started = ImGui::GetTime();
  app.notice.clear();
  if (!Ask({args}, &app.control)) return;
  app.job.state = Job::kRunning;
  if (kind != "bench") app.page = kInstall;
  AddLog("job: " + kind + " " + Narrow(list));
}

void StopJob() {
  if (app.job.Running() && app.control.Send("cancel")) app.job.stopping = true, AddLog("job: asked to stop");
}

bool PartCutOff() {
  return std::any_of(app.parts.begin(), app.parts.end(), [](const auto& p) { return !p.second.whole; });
}

bool PartOld() {
  return std::any_of(app.parts.begin(), app.parts.end(), [](const auto& p) { return p.second.old; });
}

std::vector<std::string> Needing(const std::string& id) {
  std::vector<std::string> out = {id};
  for (size_t i = 0; i < out.size(); ++i)
    for (const Entry& e : app.entries)
      if (e.installed && std::find(e.needs_entries.begin(), e.needs_entries.end(), out[i]) != e.needs_entries.end() &&
          std::find(out.begin(), out.end(), e.id) == out.end()) out.push_back(e.id);
  out.erase(out.begin());
  return out;
}

void SetGamePath(const std::string& id, const std::string& path) {
  app.settings.Set(FieldOf(id), Json::Of(path));
  if (Game* g = FindGame(id)) g->path = path, g->ok = false, g->title = path.empty() ? "" : "being checked", g->notes.clear();
  SaveSettings();
  if (id == "pc") app.parts.clear(), app.parts_known = false, Rescan();
  LookForGames(false);
}

void LoadAll() {
  std::string text;
  if (ReadFile(app.folders.Settings(), text) && !ParseJson(text, app.settings)) app.settings = {};
  app.settings.type = Json::Object;
  for (const std::string& id : app.settings.List("wanted")) app.wanted.insert(id);
  app.python = FindPython(app.folders.root);
  ReadCatalogue();
  if (!app.settings.Find("wanted"))
    for (const Entry& e : app.entries)
      if (e.wanted) app.wanted.insert(e.id);
  for (Game& g : app.games) g.path = app.settings.Str(FieldOf(g.id));
  Rescan();
  RefreshSaves();
  app.first_start = !app.overhaul && !app.settings.Is("set_up");
}

void RefreshSaves() {
  app.saves = SavesIn(app.folders.saves);
  app.backups = Backups(app.folders.backups);
}

static bool Start(bool dry, std::string* error) {
  const fs::path game = GameFolder();
  if (game.empty()) return *error = "The game folder is not chosen yet.", false;
  if (!dry && ProcessRunning(L"DW6_WIN.exe")) return *error = "The game is already running.", false;
  if (app.job.Running()) return *error = "The launcher is still working in the game folder.", false;
  if (app.settings.Is("backup_at_start", true) && SavesChangedSince(app.folders, Backups(app.folders.backups))) {
    std::string message;
    if (dry) AddLog("saves: would be backed up first");
    else if (BackUpSaves(app.folders, "", "start", &message)) AddLog("saves: " + message), PruneBackups(app.folders.backups, kKeepAutomatic);
    else AddLog("saves: " + message);
  }
  return StartGame(game, dry, AddLog, error);
}

void Play(bool dry) {
  std::string error;
  if (!Start(dry, &error)) {
    app.notice = "The game did not start: " + error;
    AddLog(app.notice);
    return;
  }
  app.running_checked = -100;
  RefreshSaves();
  if (!dry && app.window && app.settings.Is("close_on_play")) PostMessageW(app.window, WM_CLOSE, 0, 0);
}

bool PlayHeadless(bool dry) {
  std::string error;
  if (Start(dry, &error)) return true;
  AddLog("not started: " + error);
  return false;
}
