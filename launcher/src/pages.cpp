// SPDX-License-Identifier: GPL-2.0-or-later
// The pages. Side menu, hero, cards and rows follow the layout of the author's Dynasty Warriors 8 launcher (after OCTR's);
// the widgets are drawn with look.cpp, in the manner of Dynasty Warriors 6.
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shobjidl.h>

#include <algorithm>
#include <array>
#include <cfloat>
#include <cmath>
#include <cstdio>

#include "app.h"
#include "look.h"
#include "ps2_card.h"
#include "save_edit.h"

using namespace look;

RECT g_drag{};

ImTextureID IconOf(const fs::path& exe);  // main.cpp: the icon in a program of the player's, 0 when there is none

namespace {

// ---- widgets ---------------------------------------------------------------------------------------------------------------
struct Pen {
  float x, y, w;
  float Right() const { return x + w; }
};

bool Hit(const std::string& id, float x0, float y0, float x1, float y1, bool enabled = true, bool* hot = nullptr) {
  ImGui::SetCursorScreenPos(ImVec2(x0, y0));
  ImGui::BeginDisabled(!enabled);
  const bool clicked = ImGui::InvisibleButton(id.c_str(), ImVec2(std::max(1.f, x1 - x0), std::max(1.f, y1 - y0)), ImGuiButtonFlags_EnableNav);
  if (hot) *hot = enabled && (ImGui::IsItemHovered() || (ImGui::IsItemFocused() && ImGui::GetIO().NavVisible));
  ImGui::EndDisabled();
  app.places[id] = ImVec4(x0, y0, x1, y1);
  if (app.bring == id) ImGui::SetScrollHereY(0.5f);
  if (clicked && enabled) app.clicked = id;
  return clicked && enabled;
}

const Ink kRowInk = {kWhite, 0xDDE9E9, 1, 0, 0, 1, 0.9f};
Ink Fire() { return {kGold, kFire, 1, kWhite, std::max(1.f, std::round(Px(1.3f))), 0.95f}; }

float Words(Pen& p, const std::string& text, uint32_t rgb = kSoft, float size = 15) {
  const float h = Paragraph(Body(size), p.x, p.y, p.w, text, Plain(rgb));
  p.y += h;
  return h;
}

void Heading(Pen& p, const std::string& text, const std::string& right = "", int tick = -1) {
  p.y += Px(8);
  const float y = p.y + Px(12);
  const float w = Text(Title(21), p.x, y, text, {kWhite, kWhite, 1, 0, 0, 1, 0.7f}, 0, p.w * 0.6f);
  float end = p.Right();
  if (!right.empty()) {
    const float rw = Text(Body(14.5f), end, y, right, Plain(tick == 0 ? kGood : tick == 1 ? kAlert : kGrey), 1, p.w * 0.45f);
    end -= rw + Px(26);
    if (tick >= 0) DrawTick(ImVec2(end + Px(13), y), Px(7), tick, false);
  }
  Fade(p.x + w + Px(14), y, end - Px(6), y + std::max(1.f, Px(1)), Rgb(kSilver, 0.6f), Rgb(kSilver, 0.15f));
  p.y += Px(32);
}

bool Button(const std::string& id, float x, float y, float w, const std::string& text, bool enabled = true, bool strong = false) {
  const float h = Px(30);
  bool hot;
  const bool clicked = Hit(id, x, y, x + w, y + h, enabled, &hot);
  const float hair = std::max(1.f, std::round(Px(1)));
  ImDrawList* dl = canvas.dl;
  const float a = enabled ? 1.f : 0.45f;
  strong &= enabled;
  if (hot || strong) dl->AddRectFilledMultiColor(ImVec2(x, y), ImVec2(x + w, y + h), Rgb(kCream, hot ? 1 : 0.92f * a), Rgb(kCream, hot ? 0.9f : 0.75f * a), Rgb(kCream, hot ? 0.9f : 0.75f * a), Rgb(kCream, hot ? 1 : 0.92f * a));
  else dl->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + h), Rgb(kTeal, 0.50f * a));
  dl->AddRectFilled(ImVec2(x, y), ImVec2(x + w, y + hair), Rgb(kWhite, 0.75f * a));
  dl->AddRectFilled(ImVec2(x, y + h - hair), ImVec2(x + w, y + h), Rgb(0xBFD6D6, 0.5f * a));
  Text(Label(14), x + w * 0.5f, y + h * 0.5f, Capitals(text), hot || strong ? Fire() : Plain(kWhite, a), 0.5f, w - Px(12));
  return clicked;
}
float ButtonWidth(const std::string& text) { return Width(Label(14), Capitals(text)) + Px(30); }

// The choices side by side, the one that is set in orange; with too little room one between two arrows. Returns the new one or -1.
int Choices(const std::string& id, float x0, float x1, float y, const std::vector<std::string>& names, int now, bool enabled) {
  const Face f = Label(14.5f);
  const float gap = Px(22), h = Px(28);
  float total = -gap;
  for (const std::string& n : names) total += Width(f, Capitals(n)) + gap;
  const auto ink = [&](bool set, bool hot) -> Ink {
    if (!enabled) return Plain(set ? kSoft : kGrey, set ? 0.9f : 0.55f);
    return {set ? 0xFFD37A : hot ? kCream : kWhite, set ? 0xFF9A1E : hot ? kCream : 0xE3EDED, 1, 0, 0, 1, 0.9f};
  };
  int picked = -1;
  if (names.size() <= 5 && total <= x1 - x0) {
    float x = x1 - total;
    for (int i = 0; i < int(names.size()); ++i) {
      const std::string text = Capitals(names[size_t(i)]);
      const float w = Width(f, text);
      bool hot;
      if (Hit(id + "=" + names[size_t(i)], x - gap * 0.4f, y - h * 0.5f, x + w + gap * 0.4f, y + h * 0.5f, enabled, &hot)) picked = i;
      if (i == now && enabled) Glow(ImVec2(x + w * 0.5f, y), w * 0.75f + Px(12), Px(19), Rgb(kChosenGlow, 0.75f));
      Text(f, x, y, text, ink(i == now, hot));
      x += w + gap;
    }
    return picked == now ? -1 : picked;
  }
  const int n = int(names.size());
  bool left, right;
  const float a = Px(24);
  if (Hit(id + "<", x0, y - h * 0.5f, x0 + a, y + h * 0.5f, enabled && now > 0, &left)) picked = now - 1;
  if (Hit(id + ">", x1 - a, y - h * 0.5f, x1, y + h * 0.5f, enabled && now < n - 1, &right)) picked = now + 1;
  DrawArrow(ImVec2(x0 + a * 0.5f, y), Px(12), false, Rgb(left ? kChosen : kWhite, enabled && now > 0 ? 1 : 0.25f));
  DrawArrow(ImVec2(x1 - a * 0.5f, y), Px(12), true, Rgb(right ? kChosen : kWhite, enabled && now < n - 1 ? 1 : 0.25f));
  const std::string text = now >= 0 && now < n ? Capitals(names[size_t(now)]) : "?";
  const float w = std::min(Width(f, text), x1 - x0 - a * 2);
  if (enabled) Glow(ImVec2((x0 + x1) * 0.5f, y), w * 0.7f + Px(12), Px(19), Rgb(kChosenGlow, 0.75f));
  Text(f, (x0 + x1) * 0.5f, y, text, ink(true, false), 0.5f, x1 - x0 - a * 2);
  return picked;
}

// On stands on the left, as in the game. Returns true when it was changed.
bool OnOff(const std::string& id, float x1, float y, bool* on, bool enabled = true) {
  const int now = *on ? 0 : 1, picked = Choices(id, x1 - Px(130), x1, y, {"On", "Off"}, now, enabled);
  if (picked < 0) return false;
  *on = picked == 0;
  return true;
}

// A row of the settings: the name on a teal band, what it does below. Returns the middle of the band. The band itself is no switch,
// so it does not light up under the mouse: only what can be clicked does. `plain`: nothing in the row can be changed.
float Row(Pen& p, const std::string& name, const std::string& about, const std::string& tag = "", bool enabled = true, bool plain = false) {
  const float h = Px(34), y0 = p.y, y1 = y0 + h, mid = (y0 + y1) * 0.5f;
  if (!plain) DrawRow(p.x, y0, p.Right() + Px(10), y1, enabled ? 0.95f : 0.5f);
  const float w = plain ? Text(Body(17), p.x + Px(14), mid, name, Plain(enabled ? kWhite : kGrey), 0, p.w * 0.5f)
                        : Text(Label(15.5f), p.x + Px(14), mid, Capitals(name), enabled ? kRowInk : Plain(kGrey), 0, p.w * 0.5f);
  if (!tag.empty()) Text(Body(12.5f), p.x + Px(14) + w + Px(16), mid, tag, Plain(kAlert));
  p.y = y1 + Px(4);
  if (!about.empty()) p.y += Paragraph(Body(14), p.x + Px(14), p.y, p.w * 0.80f, about, Plain(enabled ? kSoft : kGrey));
  p.y += Px(10);
  return mid;
}

// A card: dark glass with the double line of the game's panels on top.
void Card(float x0, float y0, float x1, float y1, bool lit = false) {
  ImDrawList* dl = canvas.dl;
  const float hair = std::max(1.f, std::round(Px(1)));
  dl->AddRectFilledMultiColor(ImVec2(x0, y0), ImVec2(x1, y1), Rgb(lit ? 0x2C6466 : 0x1D454A, 0.92f), Rgb(lit ? 0x24565A : 0x183C42, 0.80f), Rgb(0x10292F, 0.85f), Rgb(0x133036, 0.92f));
  Fade(x0, y0, x1, y0 + hair, Rgb(kWhite, 0.75f), Rgb(kWhite, 0.15f));
  Fade(x0, y0 + 3 * hair, x1, y0 + 4 * hair, Rgb(kSilver, 0.28f), Rgb(kSilver, 0.03f));
  Fade(x0, y1 - hair, x1, y1, Rgb(0xBFD6D6, 0.35f), Rgb(0xBFD6D6, 0.05f));
}

void Notice(Pen& p, const std::string& text, bool good = false) {
  if (text.empty()) return;
  const float h = Paragraph(Body(15), 0, 0, p.w - Px(80), text, Plain(0), false);
  DrawPaper(p.x - Px(10), p.y, p.Right(), p.y + h + Px(20));
  DrawTick(ImVec2(p.x + Px(28), p.y + Px(10) + h * 0.5f), Px(8), good ? 0 : 1, true);
  Paragraph(Body(15), p.x + Px(48), p.y + Px(10), p.w - Px(80), text, Plain(good ? kPaperText : kPaperAlert));
  p.y += h + Px(32);
}

int TabBar(Pen& p, const std::string& id, const std::vector<std::string>& names, int now) {
  float x = p.x;
  const float y = p.y + Px(14);
  int picked = now;
  for (int i = 0; i < int(names.size()); ++i) {
    const std::string text = Capitals(names[size_t(i)]);
    const float w = Width(Label(15), text);
    bool hot;
    if (Hit(id + "=" + names[size_t(i)], x - Px(8), p.y, x + w + Px(8), p.y + Px(30), true, &hot)) picked = i;
    if (i == now) {
      Glow(ImVec2(x + w * 0.5f, y), w * 0.75f + Px(10), Px(18), Rgb(kChosenGlow, 0.7f));
      Fade(x, p.y + Px(27), x + w, p.y + Px(29), Rgb(kChosen), Rgb(kChosen, 0.4f));
    }
    Text(Label(15), x, y, text, i == now ? Ink{0xFFD37A, 0xFF9A1E} : Plain(hot ? kCream : kSoft));
    x += w + Px(26);
  }
  p.y += Px(42);
  return picked;
}

// ---- choosing files ------------------------------------------------------------------------------------------------------
std::string Pick(const std::string& title, bool folder, const wchar_t* pattern) {
  std::string out;
  if (app.still) return AddLog("test: would ask for " + title), PathText(app.test_pick);
  IFileOpenDialog* d = nullptr;
  if (FAILED(CoCreateInstance(CLSID_FileOpenDialog, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&d)))) return out;
  DWORD o = 0;
  d->GetOptions(&o);
  d->SetOptions(o | FOS_FORCEFILESYSTEM | (folder ? FOS_PICKFOLDERS : FOS_FILEMUSTEXIST));
  d->SetTitle(Widen(title).c_str());
  const COMDLG_FILTERSPEC filter[] = {{L"Files of the game", pattern}, {L"All files", L"*.*"}};
  if (!folder) d->SetFileTypes(2, filter);
  IShellItem* item = nullptr;
  if (SUCCEEDED(d->Show(app.window)) && SUCCEEDED(d->GetResult(&item))) {
    wchar_t* p = nullptr;
    if (SUCCEEDED(item->GetDisplayName(SIGDN_FILESYSPATH, &p))) out = Narrow(p);
    CoTaskMemFree(p);
    item->Release();
  }
  d->Release();
  return out;
}

void Open(const fs::path& p) {
  if (!app.still) ShellExecuteW(app.window, L"open", p.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
}

// A page on the web: where something comes from that the player gets there.
void Link(const std::string& id, float x, float y, const std::string& text, const std::string& address) {
  if (Button("link." + id, x, y, ButtonWidth(text), text)) Open(fs::path(Widen(address)));
}

const Entry* EntryOfPart(const std::string& part) {
  for (const Entry& e : app.entries)
    if (e.part == part) return &e;
  return nullptr;
}

// ---- shared pieces -------------------------------------------------------------------------------------------------------
uint32_t TileColour(const Game& g) {
  if (g.id == "pack") return 0x8A6A1E;
  if (g.platform.find("PlayStation 2") == 0) return 0x2F4C8E;
  if (g.platform.find("PlayStation 3") == 0) return 0x3A3F52;
  if (g.platform.find("Xbox") == 0) return 0x3B7A2A;
  return g.id == "wo3u" || g.id == "woz" ? 0x6A2C7A : g.id == "dw8" ? 0x9A3020 : 0x2B7074;
}

// A cover of our own: the brush stroke and the number of the game; the game's icon from the player's own files if there is one.
void Cover(const Game& g, float x0, float y0, float x1, float y1) {
  ImDrawList* dl = canvas.dl;
  const uint32_t colour = TileColour(g);
  const float a = g.ok ? 1.f : 0.55f, h = y1 - y0, hair = std::max(1.f, std::round(Px(1)));
  dl->PushClipRect(ImVec2(x0, y0), ImVec2(x1, y1), true);
  dl->AddRectFilledMultiColor(ImVec2(x0, y0), ImVec2(x1, y1), Rgb(0xDDE8E6, a), Rgb(0xF6F4EA, a), Rgb(colour, a), Rgb(colour, a));
  const ImTextureID icon = !g.exe.empty() && !g.path.empty() ? IconOf(TextPath(g.path) / TextPath(g.exe)) : ImTextureID(0);
  if (icon) {
    const float s = (x1 - x0) * 0.72f, cx = (x0 + x1) * 0.5f, cy = y0 + h * 0.44f;
    dl->AddImage(icon, ImVec2(cx - s * 0.5f, cy - s * 0.5f), ImVec2(cx + s * 0.5f, cy + s * 0.5f), ImVec2(0, 0), ImVec2(1, 1), Rgb(kWhite, a));
  } else {
    const float keep = canvas.alpha;
    canvas.alpha = a;
    DrawBrush(ImVec2((x0 + x1) * 0.5f, y0 + h * 0.42f), h * 0.17f);
    Text({canvas.title, std::round(h * 0.40f), 1, 0.05f}, (x0 + x1) * 0.5f, y0 + h * 0.44f, g.tile, {0x2B2326, 0x4E5296, 1, kWhite, std::max(1.f, std::round(h * 0.022f)), 0.95f}, 0.5f, (x1 - x0) * 0.86f);
    canvas.alpha = keep;
  }
  dl->AddRectFilled(ImVec2(x0, y1 - h * 0.17f), ImVec2(x1, y1), Rgb(0x0C1B20, 0.55f * a));
  const std::string kind = g.id == "pack" ? "DOWNLOAD" : g.platform.find("PlayStation 2") == 0 ? "PS2" : g.platform.find("PlayStation 3") == 0 ? "PS3" : g.platform.find("Xbox") == 0 ? "XBOX 360" : "PC";
  Text(Label(9.5f), (x0 + x1) * 0.5f, y1 - h * 0.085f, kind, Plain(kWhite, a), 0.5f, (x1 - x0) * 0.9f);
  dl->PopClipRect();
  dl->AddRect(ImVec2(x0, y0), ImVec2(x1, y1), Rgb(kSilver, 0.7f * a), 0, hair);
}

struct Mark {
  int tick;
  std::string text;
};
Mark GameMark(const Game& g) {
  if (g.ok) return {0, g.found ? "found by itself" : "found"};
  if (!g.path.empty()) return {1, app.busy ? "being checked" : "cannot be used"};
  return {2, app.busy && !app.looked ? "looking" : g.required ? "needed" : "optional"};
}

// What the added officers get from the games that only improve them.
std::string ExtrasText(const Entry& e) {
  std::string out;
  for (const Extra& x : e.extras) {
    const Game* g = FindGame(x.game);
    out += (out.empty() ? "" : "\n") + (GameOk(x.game) ? "With " + g->name + " (" + g->platform + "): " + x.with + "." : "Without " + (g ? g->name + " (" + g->platform + ")" : x.game) + ": " + x.without + ".");
  }
  return out;
}

// ---- Play ------------------------------------------------------------------------------------------------------------------
void PlayPage(Pen p) {
  const bool can = app.game_there && !app.running && !app.job.Running();
  const float gap = Px(28), left = std::min(p.w * 0.46f, Px(620)), top = p.y;
  // The big button: the focused row of the game's menu, made large.
  const float h = Px(96);
  bool hot;
  const bool clicked = Hit("play", p.x, p.y, p.x + left, p.y + h, can, &hot);
  DrawRow(p.x, p.y, p.x + left, p.y + h, 1);
  if (can) DrawFocus(p.x, p.y, p.x + left, p.y + h, hot ? 1.f : 0.86f);
  if (left > Px(480)) DrawBrush(ImVec2(p.x + Px(86), p.y + h * 0.48f), h * 0.30f);
  Face big = {canvas.label, std::round(Px(52)), 1.12f, canvas.label == canvas.text ? 0.2f : 0};
  Text(big, p.x + left * 0.5f, p.y + h * 0.5f, app.running ? "RUNNING" : app.job.Running() ? "PLEASE WAIT" : "PLAY", can ? Ink{kGold, kFire, 1, kWhite, std::max(1.f, std::round(Px(2.6f))), 1, 0.35f} : Plain(kGrey), 0.5f);
  if (clicked) Play(app.still);  // a test never starts the game
  Pen l{p.x, p.y + h + Px(18), left};
  bool close = app.settings.Is("close_on_play"), keep = app.settings.Is("backup_at_start", true);
  float y = Row(l, "Close the launcher", "The launcher closes by itself when the game starts.");
  if (OnOff("close_on_play", l.Right() - Px(10), y, &close)) app.settings.Set("close_on_play", Json::Of(close)), SaveSettings();
  y = Row(l, "Back up the saves", "Copies all your save files before the game starts, when they have changed since the last copy.");
  if (OnOff("backup_at_start", l.Right() - Px(10), y, &keep)) app.settings.Set("backup_at_start", Json::Of(keep)), SaveSettings();
  if (PartOld() && !app.job.Running()) {
    const bool cut = PartCutOff();
    const std::string name = cut ? "Finish now" : "Update now";
    y = Row(l, cut ? "Install" : "Update", cut ? "The last install was cut off while it copied files into the game. Finish it before you play." :
                                         app.own ? "Makes the added officers and the menu pictures they share anew, so that the launcher can renew, add and remove each of them." :
                                                   "This version of the overhaul has something new for what you have installed. Only that is made again.");
    const float w = ButtonWidth(name);
    if (Button("update", l.Right() - Px(10) - w, y - Px(15), w, name, !app.busy && !app.running, true)) StartJob("update", {});
  }

  // The paper panel: what is there.
  struct Line {
    int tick;
    std::string name, text;
  };
  std::vector<Line> lines;
  const Game* pc = FindGame("pc");
  if (!app.game_there) lines.push_back({1, "Game", pc && !pc->path.empty() ? "DW6_WIN.exe is not in the chosen folder" : "choose the game folder under Your games"});
  else if (pc && app.looked && !pc->ok) lines.push_back({1, "Game", "another version than the tested one: " + pc->title});
  else lines.push_back({0, "Game", app.running ? "running now" : "the English PC version"});
  lines.push_back({app.overhaul ? 0 : 1, "DW6 Overhaul", !app.overhaul ? "not installed" : !app.by_manager ? "installed by hand" : PartCutOff() ? "the last install was cut off" : PartOld() ? "installed, an update is ready" : "installed"});
  int officers = 0, looks = 0, active = 0;
  std::vector<const Entry*> on;
  for (const Entry& e : app.entries) {
    if (e.tab == "officers" && e.installed) {
      ++officers;
      if (IniValue(e.to) == e.to.on) on.push_back(&e);
    }
    looks += e.count;
  }
  for (const MoveSet& s : app.sets) active += app.ini.Get("Movesets", s.officer) == s.key;
  const auto part = [&](const char* id, const char* name, const char* yes, const char* no) {
    const Entry* e = FindEntry(id);
    const bool there = e && e->installed, off = there && e->switched && IniValue(e->to) != e->to.on;
    lines.push_back({there && !off ? 0 : 2, name, off ? "switched off" : there ? yes : no});
  };
  part("ps2_content", "PS2 stories and maps", "installed", "not installed");
  const bool sharp = app.hd_files > 0, shown = app.ini.Get("Quality", "texture_replace", "1") == "1";
  lines.push_back({sharp && shown ? 0 : 2, "HD textures", !sharp ? "none yet, see HD pack" : shown ? "on" : "switched off"});
  lines.push_back({app.ini.Get("HDR", "hdr_enabled", "0") == "1" && app.reshade ? 0 : 2, "HDR", !app.reshade ? "needs ReShade" : app.ini.Get("HDR", "hdr_enabled", "0") == "1" ? "on" : "off"});
  lines.push_back({on.empty() ? 2 : 0, "Added officers", officers ? std::to_string(on.size()) + " of " + std::to_string(officers) + " on" : "none installed"});
  const bool outfits = app.ini.Get("Content", "extra_outfits", "0") == "1";
  lines.push_back({looks && outfits ? 0 : 2, "Extra outfits", !looks ? "none installed" : outfits ? "on, " + std::to_string(looks) + " in all" : "switched off"});
  lines.push_back({active ? 0 : 2, "Movesets", active ? std::to_string(active) + " changed" : "all original"});

  Pen r{p.x + left + gap, top, p.w - left - gap};
  const float step = Px(29), ph = Px(58) + step * float(lines.size()) + Px(14);
  DrawPaper(r.x, r.y, r.Right(), r.y + ph);
  bool good = true;
  for (const Line& x : lines) good &= x.tick != 1;
  Text(Title(24), r.x + Px(30), r.y + Px(30), good ? "Ready to play" : "Not ready yet", {0x2B2326, 0x4E5296});
  float at = r.y + Px(66);
  const float column = std::min(Px(190), r.w * 0.42f);
  for (const Line& x : lines) {
    DrawTick(ImVec2(r.x + Px(40), at), Px(8), x.tick, true);
    Text(Body(16), r.x + Px(60), at, x.name, Plain(kPaperText));
    Text(Body(15), r.x + Px(60) + column, at, x.text, Plain(x.tick == 1 ? kPaperAlert : 0x4A4E58), 0, r.w - Px(80) - column);
    at += step;
  }
  // The added officers that are on, as seals.
  Pen b{p.x, std::max(l.y, r.y + ph + Px(14)), p.w};
  if (!on.empty()) {
    Heading(b, "On in your game");
    float x = b.x + Px(42);
    const float apart = std::clamp((b.w - Px(84)) / std::max(1.f, float(on.size() - 1)), Px(104), Px(120));  // all in one row when they fit
    for (const Entry* e : on) {
      if (x > b.Right() - Px(41)) x = b.x + Px(42), b.y += Px(100);
      const Game* g = FindGame(e->game);
      DrawSeal(ImVec2(x, b.y + Px(34)), Px(30), g ? TileColour(*g) : kTeal, e->seal, false, 1);
      Text(Body(14.5f), x, b.y + Px(80), e->name, Plain(kWhite), 0.5f);
      x += apart;
    }
    b.y += Px(100);
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, b.y));
  ImGui::Dummy(ImVec2(1, 1));
}

// ---- Your games ------------------------------------------------------------------------------------------------------------
void GameCard(Game& g, float x, float y, float cw, float ch) {
  Card(x, y, x + cw, y + ch, g.ok);
  Cover(g, x + Px(12), y + Px(13), x + Px(12) + Px(74), y + Px(112));
  const float tx = x + Px(102), room = cw - Px(114);
  const Mark m = GameMark(g);
  // At the bottom, beside the buttons: the first line belongs to the name, and the Steam editions have long ones.
  const float my = y + ch - Px(21), mw = Text(Body(14), x + cw - Px(14), my, m.text, Plain(m.tick == 0 ? kGood : m.tick == 1 ? kAlert : g.required ? kAlert : kGrey), 1);
  DrawTick(ImVec2(x + cw - Px(26) - mw, my), Px(7), m.tick, false);
  const float pw = Width(Body(13), g.platform);
  const float nw = Text(Label(15.5f), tx, y + Px(23), g.name, kRowInk, 0, room - pw - Px(12));
  Text(Body(13), tx + nw + Px(12), y + Px(24), g.platform, Plain(kChosen), 0, room - nw - Px(12));
  Paragraph(Body(14), tx, y + Px(38), room, g.gives, Plain(kSoft));
  std::string line = g.path.empty() ? g.ask : g.ok || g.required || g.title.empty() ? PathText(TextPath(g.path).make_preferred()) : g.title;
  if (!g.path.empty() && g.ok && !g.notes.empty() && g.id != "pc") line = g.notes[0];
  Text(Body(12.5f), tx, y + Px(83), line, Plain(!g.path.empty() && !g.ok ? kAlert : kGrey), 0, room);
  float bx = tx;
  const auto choose = [&](const char* text, bool folder) {
    const float bw = ButtonWidth(text);
    if (Button(std::string("choose.") + g.id + (folder ? ".folder" : ".file"), bx, y + ch - Px(36), bw, text, !app.busy)) {
      const std::string path = Pick(g.name + " (" + g.platform + ")", folder, g.id == "pack" ? L"*.zip;*.7z" : L"*.iso");
      if (!path.empty()) SetGamePath(g.id, path);
    }
    bx += bw + Px(8);
  };
  if (g.kind != "folder") choose(g.id == "pack" ? "File" : "Disc image", false);
  choose("Folder", true);
  if (!g.link.empty() && !g.ok) Link(g.id, bx, y + ch - Px(36), g.link_text, g.link);
  else if (!g.path.empty() && !g.required && !g.found) {
    const float bw = ButtonWidth("Forget");
    if (Button("forget." + g.id, bx, y + ch - Px(36), bw, "Forget", !app.busy)) SetGamePath(g.id, "");
  }
}

void GamesPage(Pen p) {
  const int cols = p.w > Px(980) ? 2 : 1;
  const float gap = Px(14), cw = (p.w - gap * float(cols - 1)) / float(cols), ch = Px(134);
  // The one game that is needed, and what that means in two sentences.
  Heading(p, "Needed");
  if (Game* pc = FindGame("pc")) {
    GameCard(*pc, p.x, p.y, cw, ch);
    Pen side = cols == 2 ? Pen{p.x + cw + gap + Px(6), p.y + Px(8), cw - Px(12)} : Pen{p.x, p.y + ch + Px(10), p.w};
    const bool wrong = !pc->ok && !pc->path.empty() && !app.busy;
    Words(side, pc->ok ? (app.first_start ? "Found. This is all you need: press Next." : "Found. This is all you need.") :
          wrong ? "This is not the English PC release of Dynasty Warriors 6 as it was sold. A release in another language, or a changed DW6_WIN.exe, does not work. Choose another folder." :
          "The only game you need. If it is not found, press Folder and choose the folder with the file DW6_WIN.exe in it.", pc->ok ? kGood : wrong ? kAlert : kSoft);
    side.y += Px(8);
    if (!wrong) Words(side, "All other games are optional. Each one you own adds what its card says. They are only read, never changed. After the install you can delete them: you need them again only to add or renew parts.");
    side.y += Px(12);
    const float w = Width(Label(14), "LOOK AGAIN") + Px(30);
    if (Button("look_again", side.x, side.y, w, "Look again", !app.busy)) LookForGames(false);
    Text(Body(13), side.x + w + Px(14), side.y + Px(15), app.busy ? "Looking for your games ..." : "Steam and installed games are found by themselves.", Plain(kGrey), 0, side.w - w - Px(14));
    p.y = cols == 2 ? p.y + ch + gap : side.y + Px(44);
  }
  for (const bool best : {true, false}) {
    Heading(p, best ? "Optional: adds the most" : "Optional: more, if you own it");
    int i = 0;
    for (Game& g : app.games) {
      if (g.required || g.best != best || g.id == "pack") continue;  // the pack is no game: page HD pack
      GameCard(g, p.x + (cw + gap) * float(i % cols), p.y + (ch + gap) * float(i / cols), cw, ch);
      ++i;
    }
    p.y += (ch + gap) * float((i + cols - 1) / cols);
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y));
  ImGui::Dummy(ImVec2(1, 1));
}

// ---- Content ---------------------------------------------------------------------------------------------------------------
Mark EntryMark(const Entry& e) {
  std::string what;
  if (e.installed) return {0, e.count ? "installed for " + std::to_string(e.count) + " officers" : "installed"};
  if (!e.CanInstall()) return {2, "not ready yet"};
  if (Missing(e, &what)) return {1, "needs " + what};
  if (!e.why.empty()) return {1, e.why};
  for (const std::string& id : e.needs_entries)
    if (const Entry* n = FindEntry(id); n && !n->installed && EntryMark(*n).tick == 1) return {1, "needs \"" + n->name + "\", which " + EntryMark(*n).text};
  return {2, "not installed"};
}

// Ticking an entry ticks what it needs; leaving it out leaves out what needs it.
void Want(const Entry& e, bool want) {
  if (want == (app.wanted.count(e.id) != 0)) return;
  if (want) {
    app.wanted.insert(e.id);
    for (const std::string& id : e.needs_entries)
      if (const Entry* n = FindEntry(id); n && !n->installed) Want(*n, true);
    return;
  }
  app.wanted.erase(e.id);
  for (const Entry& other : app.entries)
    if (std::find(other.needs_entries.begin(), other.needs_entries.end(), e.id) != other.needs_entries.end()) Want(other, false);
}

// What the next install will do, in the order of the catalogue.
std::vector<const Entry*> ToInstall() {
  std::vector<const Entry*> list;
  for (const Entry& e : app.entries)
    if (!e.installed && e.CanInstall() && (app.wanted.count(e.id) || e.required) && EntryMark(e).tick != 1) list.push_back(&e);
  return list;
}

// How long and how large, together. Rough: a slow PC takes longer.
std::string SumText(const std::vector<const Entry*>& list) {
  int minutes = 0, mb = 0;
  for (const Entry* e : list) minutes += e->minutes, mb += e->mb;
  const std::string parts = list.size() == 1 ? "1 part" : std::to_string(list.size()) + " parts";
  const std::string time = minutes < 2 ? "a minute" : minutes < 75 ? "roughly " + std::to_string((minutes + 4) / 5 * 5) + " minutes" : "roughly " + std::to_string((minutes + 15) / 30 / 2) + ((minutes + 15) / 30 % 2 ? " and a half" : "") + " hours";
  return parts + ", " + time + ", " + BytesText(uintmax_t(std::max(mb, 1)) * 1000000);
}

// Everything, Recommended or Nothing for the whole list, for those who do not want to look at each part.
void QuickChoice(Pen& p) {
  const auto wants = [](int choice) {
    std::set<std::string> set;
    for (const Entry& e : app.entries)
      if (!e.installed && !e.required && e.CanInstall() && e.tab != "hd" && ((choice == 0 && !e.rough) || (choice == 1 && e.wanted))) set.insert(e.id);
    return set;
  };
  int now = -1;
  for (int i = 2; i >= 0; --i)
    if (app.wanted == wants(i)) now = i;
  const float y = Row(p, "Quick choice", "Everything: all that your games allow, without what is still experimental. Recommended: the PS2 content, voices, music and movies, without added officers, outfits and movesets. "
      "Nothing: only the overhaul itself. You can change single parts below, and add or take out parts at any time later.");
  const int picked = Choices("quick", p.Right() - Px(430), p.Right() - Px(10), y, {"Everything", "Recommended", "Nothing"}, now, !app.job.Running());
  if (picked >= 0) app.wanted = wants(picked), SaveSettings();
}

// The control of an entry at the right end of its row or card.
void EntryControl(Entry& e, float x1, float y) {
  if (e.installed && e.switched) {
    bool on = IniValue(e.to) == e.to.on;
    if (OnOff("on." + e.id, x1, y, &on, app.game_there && !app.job.Running())) SetIni(e.to.section, e.to.key, on ? e.to.on : e.to.off);
    return;
  }
  const Mark m = EntryMark(e);
  if (!e.installed && e.required) {
    Text(Body(14), x1 - Px(2), y, "always installed", Plain(kSoft), 1);
    return;
  }
  if (!e.installed && e.CanInstall() && m.tick != 1) {
    const bool want = app.wanted.count(e.id) != 0;
    const int picked = Choices("want." + e.id, x1 - Px(190), x1, y, {"Install", "Leave out"}, want ? 0 : 1, !app.job.Running());
    if (picked >= 0) Want(e, picked == 0), SaveSettings();
  }
}

void OptionRow(Pen& p, const Option& o, bool enabled, const std::string& tag = "") {
  bool on = IniValue(o.to) == o.to.on;
  const float y = Row(p, o.name, o.about, tag, enabled);
  if (OnOff("option." + o.to.key, p.Right() - Px(10), y, &on, enabled)) SetIni(o.to.section, o.to.key, on ? o.to.on : o.to.off);
}

// The same with a choice of its own. The names, and what is written for them.
void ChoiceRow(Pen& p, const Switch& to, const std::string& name, const std::string& about, const std::vector<std::pair<std::string, std::string>>& choices,
               bool enabled, const std::string& tag = "") {
  const std::string now = IniValue(to);
  std::vector<std::string> names;
  int at = -1;
  for (size_t i = 0; i < choices.size(); ++i) {
    names.push_back(choices[i].first);
    if (std::atoi(now.c_str()) == std::atoi(choices[i].second.c_str())) at = int(i);
  }
  const float y = Row(p, name, about, tag, enabled), x1 = p.Right() - Px(10);
  const int picked = Choices("set." + to.key, x1 - std::min(p.w * 0.55f, Px(500)), x1, y, names, at, enabled);
  if (picked >= 0) SetIni(to.section, to.key, choices[size_t(picked)].second);
}

// The last lines of an officer's card: what is missing for him, or what other games add.
std::string CardNote(const Entry& e) {
  const Mark m = EntryMark(e);
  if (m.tick != 1) return ExtrasText(e);
  std::string text = m.text, own, other;
  if (Missing(e, &own))  // and what the parts he builds on are missing
    for (const std::string& id : e.needs_entries)
      if (const Entry* n = FindEntry(id); n && !n->installed && Missing(*n, &other) && own.find(other) == std::string::npos) text += " and " + other;
  text[0] = char(std::toupper(static_cast<unsigned char>(text[0])));
  return text + ".";
}

void OfficerCards(Pen& p, const std::vector<Entry*>& list) {
  const int cols = std::max(1, int(p.w / Px(400)));
  const float gap = Px(12), cw = (p.w - gap * float(cols - 1)) / float(cols);
  for (size_t i = 0; i < list.size();) {
    // All cards of a line are as high as the one with the most text.
    float ch = 0;
    const size_t to = std::min(list.size(), i + size_t(cols));
    const float tw = cw - Px(108);
    for (size_t k = i; k < to; ++k) {
      const std::string extra = CardNote(*list[k]);
      ch = std::max(ch, Px(48) + Paragraph(Body(14), 0, 0, tw, list[k]->about, Plain(0), false) + (extra.empty() ? 0 : Px(4) + Paragraph(Body(12.5f), 0, 0, tw, extra, Plain(0), false)) + Px(12));
    }
    ch = std::max(ch, Px(104));
    for (size_t k = i; k < to; ++k) {
      Entry& e = *list[k];
      const float x = p.x + (cw + gap) * float(k - i), y = p.y;
      const Game* g = FindGame(e.game);
      const bool on = e.installed && e.switched && IniValue(e.to) == e.to.on;
      const float strength = on ? 1.f : e.installed || e.CanInstall() ? 0.75f : 0.38f;
      Card(x, y, x + cw, y + ch, on);
      DrawSeal(ImVec2(x + Px(50), y + ch * 0.5f), Px(38), g ? TileColour(*g) : kTeal, e.seal, false, strength);
      const float tx = x + Px(98);
      const bool control = e.installed || (e.CanInstall() && EntryMark(e).tick != 1);
      Text(Label(17), tx, y + Px(24), e.name, on ? kRowInk : Plain(e.installed ? kWhite : kSoft, 0.4f + strength * 0.6f), 0, cw - Px(control ? 230.f : 210.f));
      if (control) EntryControl(e, x + cw - Px(16), y + Px(24));
      else {
        const Mark m = EntryMark(e);
        Text(Body(13.5f), x + cw - Px(14), y + Px(24), m.tick == 1 ? "not possible yet" : m.text, Plain(kGrey), 1, Px(190));
      }
      float ty = y + Px(42);
      ty += Paragraph(Body(14), tx, ty, tw, e.about, Plain(kSoft, 0.4f + strength * 0.6f));
      if (const std::string extra = CardNote(e); !extra.empty()) Paragraph(Body(12.5f), tx, ty + Px(4), tw, extra, Plain(EntryMark(e).tick == 1 ? kAlert : 0xC9A85A));
    }
    p.y += ch + gap;
    i = to;
  }
}

void ContentPage(Pen p) {
  std::vector<std::string> names;
  for (const Tab& t : app.tabs)
    if (t.id != "hd") names.push_back(t.name);  // the last one, a page of its own
  if (names.empty()) return;
  if (app.first_start) QuickChoice(p), p.y += Px(6);
  const int picked = TabBar(p, "tab", names, app.tab);
  if (picked != app.tab) app.tab = picked, ImGui::SetScrollY(0);
  const Tab& tab = app.tabs[size_t(app.tab)];
  Words(p, tab.about);
  p.y += Px(6);
  const bool can = app.game_there && app.overhaul;
  if (!app.game_there) Notice(p, "Choose the game folder first, under Your games.");

  // The switches of what is not installed yet would only be in the way at the first start.
  if (tab.id == "officers" && !(app.first_start && !can)) {
    p.y += Px(4);
    OptionRow(p, {{"Content", "challenges"}, "Challenges", "Every officer has a personal battle. Win it on Master or Chaos under its conditions for the officer's mythic weapon: attack 120 and seven attributes on Master, attack 150 and eight attributes on Chaos. Some officers can also win a True king horse: 550 in every stat on Master, 600 on Chaos. The conditions are shown when the battle starts, and the reward is saved like any other. Works in Musou Mode and Free Mode."}, can);
  }
  if (tab.id == "sound" && !(app.first_start && !can)) {
    p.y += Px(4);
    OptionRow(p, {{"Content", "music_menu", "1", "0", "1"}, "Choose the battle music", "On the loading screen before a battle, Tab or the north button of the pad (Y, Triangle) opens a list of the game's music, and of the music of Warriors Orochi 3 if you have added it below. Your choice is for that one battle: the next one begins with its own music again. The themes of Lu Bu, a rival or a commander still play when they show up. The stage's own music is the first entry."}, can, "next start");
  }
  if (tab.id == "outfits" && !(app.first_start && !can)) {
    const auto any = std::any_of(app.entries.begin(), app.entries.end(), [](const Entry& e) { return e.count > 0; });
    p.y += Px(4);
    OptionRow(p, {{"Content", "extra_outfits"}, "Extra outfits", "Puts the installed outfits on the outfit button. Off: only the two of the original game."}, can && any, "next start");
    const bool on = app.ini.Get("Content", "extra_outfits", "0") == "1";
    ChoiceRow(p, {"Content", "outfit_unlock", "", "", "1"}, "Unlock outfits", "When an officer gets the further outfits. Level by level: number 2 at level 5, then 10, 15, 20, 25, 30, 40, and number 9 at level 50. From the start: all at once. Original: all at level 25, as the second outfit in the original game.",
              {{"From the start", "1"}, {"Level by level", "0"}, {"Original (level 25)", "2"}}, can && any && on);
  }
  if (tab.id == "movesets") {
    for (size_t i = 0; i < app.sets.size();) {
      const std::string officer = app.sets[i].officer;
      // Ling Tong and Taishi Ci have weapons and moves of their own with the PS2 content.
      const bool ps2 = app.weapons.count(officer + ".ps2") && app.ini.Get("Content", "ps2_content", "0") == "3";
      std::vector<std::string> shown = {ps2 ? "PlayStation 2" : "Original"}, keys = {"stock"}, text = {app.weapons[officer + (ps2 ? ".ps2" : ".stock")]};
      const std::string now = app.ini.Get("Movesets", officer, "stock");
      int at = now == "stock" ? 0 : -1;
      const size_t first = i;
      while (i < app.sets.size() && app.sets[i].officer == officer) ++i;
      for (size_t k = first; k < i; ++k) {
        const MoveSet& s = app.sets[k];
        const Game* g = FindGame(s.game);
        shown.push_back(i - first == 1 && s.game == "dw8" ? "Dynasty Warriors 8" : i - first == 1 && g ? g->name : s.name), keys.push_back(s.key);
        const auto known = app.weapons.find(officer + "." + s.key);
        text.push_back(known != app.weapons.end() ? known->second : s.about);
        if (now == s.key) at = int(keys.size()) - 1;
      }
      // Da Qiao without Musou Orochi Z has the staff anyway, so there is nothing to choose.
      std::error_code ec, no;
      const fs::path mods = GameFolder() / L"mods", own = mods / L"guests" / TextPath(officer) / L"weapon.g1m";
      if (officer == "daqiao" && keys.size() == 2 && fs::file_size(own, ec) == fs::file_size(mods / L"movesets" / TextPath(officer) / TextPath(keys[1]) / L"weapon.g1m", no) && !ec && !no) {
        Row(p, "Da Qiao", "The staff of Dynasty Warriors 8. Her fans need Musou Orochi Z.", "", can);
        continue;
      }
      const auto name = app.officers.find(officer);
      const float y = Row(p, name == app.officers.end() ? officer : name->second, at < 0 ? "" : text[size_t(at)], "", can);
      const int choice = Choices("moveset." + officer, p.Right() - std::min(p.w * 0.5f, Px(460)), p.Right() - Px(10), y, shown, at, can);
      if (choice >= 0) SetIni("Movesets", officer, keys[size_t(choice)]);
    }
    if (app.sets.empty() && !app.first_start) Words(p, "Everybody fights as in the original game. Install a moveset below, then choose it here."), p.y += Px(10);
  }

  // Grouped by the game it comes from, those that are there first. What one of several games can give stands under the one that is there.
  const auto home = [](const Entry& e) {
    const Game* own = FindGame(e.game);
    if (!own || !own->ok)
      for (const std::string& id : e.needs_any)
        if (const Game* g = FindGame(id); g && g->ok) return id;
    return e.game;
  };
  std::vector<const Game*> order;
  for (const Game& g : app.games) order.push_back(&g);
  std::stable_partition(order.begin(), order.end(), [](const Game* g) { return g->ok; });
  for (const Game* one : order) {
    const Game& g = *one;
    std::vector<Entry*> list;
    for (Entry& e : app.entries)
      if (e.tab == tab.id && home(e) == g.id && !(tab.id == "movesets" && e.installed) && (e.how != "none" || e.installed)) list.push_back(&e);
    if (list.empty()) continue;
    // Whether the game is there only matters for what can still be made from it.
    const Mark m = GameMark(g);
    if (std::all_of(list.begin(), list.end(), [](const Entry* e) { return e->installed; })) Heading(p, g.name + "  (" + g.platform + ")");
    else Heading(p, g.name + "  (" + g.platform + ")", m.tick == 2 && !app.busy ? "not on this PC" : m.text, m.tick);
    if (tab.id == "officers") {
      OfficerCards(p, list);
      for (Entry* e : list)
        for (const Option& o : e->installed || !app.first_start ? e->options : std::vector<Option>())
          OptionRow(p, {o.to, e->name + ": " + o.name, o.about}, can && e->installed && IniValue(e->to) == e->to.on);
      continue;
    }
    for (Entry* e : list) {
      const Mark em = EntryMark(*e);
      const bool alive = e->installed || (e->CanInstall() && em.tick != 1);
      std::string about = e->about, tag;
      if (!e->installed && e->CanInstall() && !e->size.empty()) tag = e->size + (e->time.empty() ? "" : ", " + e->time);
      if (const std::string extra = ExtrasText(*e); !extra.empty() && !e->installed && e->CanInstall()) about += "\n" + extra;
      const bool link = !e->link.empty() && !(e->id == "hdr" && app.reshade);
      const bool fixed = (e->installed && !e->switched) || !alive;
      const float y = Row(p, e->name, about, tag, alive, fixed);
      if (fixed) {
        const float w = Text(Body(14), p.Right() - Px(12), y, em.text, Plain(em.tick == 0 ? kGood : em.tick == 1 ? kAlert : kGrey), 1, p.w * 0.40f);
        DrawTick(ImVec2(p.Right() - Px(24) - w, y), Px(7), em.tick, false);
      } else {
        EntryControl(*e, p.Right() - Px(10), y);
      }
      if (link) Link(e->id, p.x + Px(14), p.y - Px(4), e->link_text, e->link), p.y += Px(36);
      if (e->id == "voice_jp" && !(app.first_start && !can))
        ChoiceRow(p, {"Audio", "voice_language", "", "", "0"}, "Voice language", "Japanese: the original cast, in dialogue and in battle. English is used where a Japanese voice is not installed. Subtitles stay English. You can also change this in the game: overhaul menu, Gameplay.",
                  {{"English", "0"}, {"Japanese", "1"}}, can, "next start");
    }
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + Px(10)));
  ImGui::Dummy(ImVec2(1, 1));
}

// ---- Saves -----------------------------------------------------------------------------------------------------------------
void BackupsPage(Pen p) {
  Words(p, "The overhaul keeps its own things next to the game's save: the PS2 progress, the added officers and the outfits. They belong together, so they are always copied and put back together.");
  p.y += Px(10);
  Notice(p, app.save_message, app.save_good);
  static const char* const kWhat[5] = {"The game's own save", "Progress of the PS2 officers and stories", "The added officers", "More added officers", "Which outfit everybody wears"};
  Heading(p, "Your saves now");
  int there = 0;
  for (size_t i = 0; i < app.saves.size(); ++i) {
    const SaveFile& s = app.saves[i];
    there += s.there;
    DrawTick(ImVec2(p.x + Px(14), p.y + Px(10)), Px(7), s.there ? 0 : 2, false);
    Text(Body(15), p.x + Px(32), p.y + Px(10), s.name, Plain(s.there ? kWhite : kGrey));
    Text(Body(14), p.x + Px(190), p.y + Px(10), kWhat[i], Plain(kSoft), 0, p.w * 0.45f);
    Text(Body(14), p.Right() - Px(10), p.y + Px(10), s.there ? BytesText(s.bytes) + ",  " + TimeText(s.time) : "not there yet", Plain(kGrey), 1);
    p.y += Px(26);
  }
  p.y += Px(12);
  float w = ButtonWidth("Back up now");
  const bool may = !app.still || app.may_write;
  if (Button("backup", p.x, p.y, w, "Back up now", there > 0 && !app.running, true) && may) {
    app.save_good = BackUpSaves(app.folders, app.note, "", &app.save_message);
    app.note[0] = 0;
    RefreshSaves();
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x + w + Px(14), p.y));
  ImGui::SetNextItemWidth(Px(320));
  ImGui::InputTextWithHint("##note", "a note for this backup, if you like", app.note, sizeof app.note);
  const float ow = ButtonWidth("Open the folder");
  if (Button("open_saves", p.Right() - ow, p.y, ow, "Open the folder", Exists(app.folders.saves))) Open(app.folders.saves);
  p.y += Px(44);
  Heading(p, "Backups", app.backups.empty() ? "" : std::to_string(app.backups.size()));
  if (app.backups.empty()) Words(p, "None yet.");
  for (size_t i = 0; i < app.backups.size(); ++i) {
    const Backup& b = app.backups[i];
    const bool ask = app.ask_restore == int(i);
    const float h = Px(56);
    Card(p.x, p.y, p.Right(), p.y + h, ask);
    Text(Label(15), p.x + Px(16), p.y + Px(19), b.made, kRowInk);
    std::string files;
    for (const SaveFile& s : b.files)
      if (s.there) files += (files.empty() ? "" : ", ") + s.name;
    Text(Body(14), p.x + Px(190), p.y + Px(19), !b.note.empty() ? b.note : b.automatic ? "made by itself before a start" : "", Plain(kSoft), 0, p.w - Px(420));
    Text(Body(13), p.x + Px(16), p.y + Px(40), ask ? "Go back to these saves? What you have now goes into a new backup first." : files, Plain(ask ? kAlert : kGrey), 0, p.w - Px(ask ? 380.f : 260.f));
    const std::string id = PathText(b.folder.filename());
    float x = p.Right() - Px(14);
    if (ask) {
      w = ButtonWidth("Cancel");
      if (Button("cancel." + id, x -= w, p.y + Px(13), w, "Cancel")) app.ask_restore = -1;
      w = ButtonWidth("Yes, go back to this");
      if (Button("yes." + id, x -= w + Px(8), p.y + Px(13), w, "Yes, go back to this", !app.running, true) && may) {
        const Backup copy = b;
        app.save_good = RestoreSaves(app.folders, copy, &app.save_message);
        app.ask_restore = -1;
        AddLog("saves: " + app.save_message);
        RefreshSaves();
        ImGui::SetScrollY(0);
        break;
      }
    } else {
      w = ButtonWidth("Restore");
      if (Button("restore." + id, x -= w, p.y + Px(13), w, "Restore", !app.running)) app.ask_restore = int(i);
    }
    p.y += h + Px(8);
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + Px(8)));
  ImGui::Dummy(ImVec2(1, 1));
}

#include "save_page.inc"  // the save editor
#include "ps2_page.inc"   // progress from the PlayStation 2

void SavesPage(Pen p, float bottom) {
  const int picked = TabBar(p, "saves", {"Backups", "Save editor", "From the PS2"}, app.saves_tab);
  if (picked != app.saves_tab) app.saves_tab = picked, ImGui::SetScrollY(0);
  app.saves_tab == kEditor ? EditPage(p, bottom) : app.saves_tab == kFromPs2 ? Ps2Page(p) : BackupsPage(p);
}

// ---- Help ------------------------------------------------------------------------------------------------------------------
void ResetSettings() {
  app.ask_reset = false;
  for (const Setting& s : app.table)
    if (app.ini.Get(s.section, s.key, s.fallback) != s.fallback && !SetIni(s.section, s.key, s.fallback)) return;
  app.was_reset = true;
}

void ProblemsPage(Pen p) {
  Notice(p, app.was_reset ? "All settings are back to how the overhaul comes. Start the game to see it." : "", true);
  if (app.running) Notice(p, "The game is running. Close it before you reset its settings here.");
  Heading(p, "If something is wrong");
  const bool can = app.game_there && app.overhaul && !app.running && !app.job.Running();
  float y = Row(p, "Reset all settings", app.ask_reset ? "Put every setting of the overhaul's menu back? What is installed, your movesets and your saves stay as they are." :
                "For when the game does not start, or looks wrong, after you changed something in its overhaul menu. Every setting of that menu goes back to how the overhaul comes.");
  float x = p.Right() - Px(10), w;
  if (app.ask_reset) {
    w = ButtonWidth("Cancel");
    if (Button("reset.no", x -= w, y - Px(15), w, "Cancel")) app.ask_reset = false;
    w = ButtonWidth("Yes, reset them");
    if (Button("reset.yes", x -= w + Px(8), y - Px(15), w, "Yes, reset them", can, true)) ResetSettings();
  } else {
    w = ButtonWidth("Reset ...");
    if (Button("reset", x - w, y - Px(15), w, "Reset ...", can)) app.ask_reset = true, app.was_reset = false;
  }
  y = Row(p, "Report a problem", "Say what you did and what happened, and add the two files shown under Log.");
  x = p.Right() - Px(10), w = ButtonWidth("Report it");
  Link("report", x -= w, y - Px(15), "Report it", "https://github.com/bses2018/DW6-Overhaul/issues");
  w = ButtonWidth("Show the log");
  if (Button("show_log", x -= w + Px(8), y - Px(15), w, "Show the log")) app.help_tab = kLogs;
  Heading(p, "Good to know");
  Words(p, "Picture, HDR, gameplay and controls are set in the game: click both sticks (L3 + R3) or press F10.");
  p.y += Px(8);
  Words(p, "The launcher is free software: GNU General Public License, version 2 or later, without any warranty (folder \"licenses\").");
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + Px(8)));
  ImGui::Dummy(ImVec2(1, 1));
}

// ---- Log -------------------------------------------------------------------------------------------------------------------
void LogPage(Pen p, float bottom) {
  Words(p, "If something does not work, send these two files with your report.");
  p.y += Px(4);
  const Pen bar = p;
  app.log_page = TabBar(p, "log", {"The game", "The launcher"}, app.log_page);
  const fs::path file = app.log_page ? app.folders.Log() : GameFolder() / L"dw6overhaul.log";
  const float w = ButtonWidth("Open the file");
  if (Button("open_log", bar.Right() - w, bar.y, w, "Open the file", Exists(file))) Open(file);
  static std::vector<std::string> lines;
  static double read = -100;
  static int which = -1;
  if (which != app.log_page || ImGui::GetTime() - read > 2) {
    lines = Tail(file, 400), read = ImGui::GetTime(), which = app.log_page;
    if (lines.empty()) lines.push_back(app.log_page ? "Nothing yet." : "No log yet: it is written when the game runs with the overhaul.");
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y));
  ImGui::PushStyleColor(ImGuiCol_ChildBg, IM_COL32(6, 16, 20, 190));
  ImGui::BeginChild("lines", ImVec2(p.w, std::max(Px(120), bottom - p.y - Px(34))), ImGuiChildFlags_AlwaysUseWindowPadding | ImGuiChildFlags_Borders, ImGuiWindowFlags_HorizontalScrollbar);
  ImGui::PushFont(canvas.text, 13.5f);
  for (const std::string& l : lines) ImGui::TextUnformatted(l.c_str());
  ImGui::PopFont();
  static int last = 0;
  if (last != which * 100000 + int(lines.size())) ImGui::SetScrollHereY(1), last = which * 100000 + int(lines.size());
  ImGui::EndChild();
  ImGui::PopStyleColor();
}

// ---- Uninstall -------------------------------------------------------------------------------------------------------------
void UninstallPage(Pen p) {
  Words(p, "Takes the overhaul out of your game folder and puts the original files back. Your saves stay.");
  p.y += Px(12);
  if (app.job.Running()) {
    Notice(p, "The launcher is working in the game folder: wait until it has finished.");
  } else if (!app.overhaul) {
    Notice(p, "The overhaul is not installed in this game folder, so there is nothing to take out.", true);
  } else if (!app.by_manager) {
    Notice(p, "The overhaul was copied into this game folder by hand, so the launcher cannot take it out. Delete dinput8.dll there and the game runs as the original again.");
  } else if (app.running) {
    Notice(p, "The game is running. Close it first.");
  }
  const bool can = app.by_manager && app.parts_known && !app.busy && !app.running && !app.job.Running();
  const auto names = [](const std::vector<std::string>& ids) {
    std::string out;
    for (const std::string& id : ids)
      if (const Entry* e = FindEntry(id)) out += (out.empty() ? "" : ", ") + e->name;
    return out;
  };
  for (const Tab& t : app.tabs) {
    std::vector<const Entry*> list;
    for (const Entry& e : app.entries)
      if (e.tab == t.id && e.installed) list.push_back(&e);
    if (list.empty()) continue;
    Heading(p, t.name);
    if (t.id == "movesets") {
      std::string line;
      for (const MoveSet& s : app.sets) {
        if (std::any_of(list.begin(), list.end(), [&](const Entry* e) { return e->officer == s.officer && e->set == s.key; })) continue;
        const auto name = app.officers.find(s.officer);
        line += (line.empty() ? "" : ",  ") + (name == app.officers.end() ? s.officer : name->second) + ": " + s.name;
      }
      if (!line.empty()) Words(p, "Not put there by the launcher: " + line), p.y += Px(8);
    }
    for (const Entry* e : list) {
      const auto part = app.parts.find(e->part);
      const bool ours = app.by_manager && part != app.parts.end();
      const std::vector<std::string> also = Needing(e->id);
      const bool ask = app.ask_remove == e->id;
      std::string about = ask ? "Take this out of the game folder?" + (also.empty() ? "" : " Also taken out, because they need it: " + names(also) + ".") : "";
      if (!ask && !ours && app.by_manager && app.parts_known) about = "Not put there by the launcher, so it leaves it alone.";
      const float y = Row(p, e->name + (e->count ? "  (" + std::to_string(e->count) + ")" : ""), about, ours && part->second.old ? "update ready" : "", ours, !ours || e->required);
      if (!ours || e->required) continue;
      float x = p.Right() - Px(10);
      if (!ask) {
        const float w = ButtonWidth("Remove");
        if (Button("remove." + e->id, x - w, y - Px(15), w, "Remove", can)) app.ask_remove = e->id;
        continue;
      }
      float w = ButtonWidth("Cancel");
      if (Button("keep." + e->id, x -= w, y - Px(15), w, "Cancel")) app.ask_remove.clear();
      w = ButtonWidth("Yes, remove");
      if (Button("yes_remove." + e->id, x -= w + Px(8), y - Px(15), w, "Yes, remove", can, true)) {
        std::vector<std::string> parts = {e->part};
        for (const std::string& id : also)
          if (const Entry* o = FindEntry(id); o && !o->part.empty()) parts.push_back(o->part);
        app.ask_remove.clear();
        StartJob("remove", parts);
      }
    }
    p.y += Px(8);
  }
  p.y += Px(8);
  if (app.by_manager && app.ask_remove == "all") {
    Notice(p, "Take everything out? The game is then as it was before the overhaul. Your saves stay, and so do the backups of them.");
    float x = p.x;
    float w = ButtonWidth("Yes, take everything out");
    if (Button("yes_remove.all", x, p.y, w, "Yes, take everything out", can, true)) app.ask_remove.clear(), StartJob("remove", {});
    x += w + Px(8);
    w = ButtonWidth("Cancel");
    if (Button("keep.all", x, p.y, w, "Cancel")) app.ask_remove.clear();
  } else if (app.by_manager) {
    if (Button("uninstall", p.x, p.y, ButtonWidth("Take everything out"), "Take everything out", can)) app.ask_remove = "all";
  }
  if (app.copies > 0 && !app.job.Running()) {
    p.y += Px(52);
    Heading(p, "Your install from before", BytesText(uintmax_t(app.copies_bytes)));
    const bool may = !app.busy && !app.running, back = app.ask_remove == "putback", drop = app.ask_remove == "drop";
    const float y = Row(p, "Copies of " + app.copies_when, back ? "Take out what is there now and put these files back? The settings go back to that day, too. Your saves stay." :
                        drop ? "Delete the copies? The install that you put in by hand can then not be brought back." :
                        "The launcher kept a copy of everything when it took the install over: " + std::to_string(app.copies) + " files.");
    float x = p.Right() - Px(10);
    const auto button = [&](const char* id, const char* name, bool main) {
      const float w = ButtonWidth(name);
      return Button(id, x -= w + Px(8), y - Px(15), w, name, may, main);
    };
    if (back || drop) {
      if (button("keep.copies", "Cancel", false)) app.ask_remove.clear();
      if (button("yes.copies", back ? "Yes, put them back" : "Yes, delete them", true)) app.ask_remove.clear(), StartJob(back ? "putback" : "drop", {});
    } else {
      if (button("drop", "Delete", false)) app.ask_remove = "drop";
      if (button("putback", "Put back", false)) app.ask_remove = "putback";
    }
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + Px(44)));
  ImGui::Dummy(ImVec2(1, 1));
}

void HelpPage(Pen p, float bottom) {
  const int picked = TabBar(p, "help", {"Problems", "Log", "Uninstall"}, app.help_tab);
  if (picked != app.help_tab) app.help_tab = picked, app.ask_reset = app.was_reset = false, ImGui::SetScrollY(0);
  if (app.help_tab == kLogs) LogPage(p, bottom);
  else app.help_tab == kUninstall ? UninstallPage(p) : ProblemsPage(p);
}

// ---- HD pack ---------------------------------------------------------------------------------------------------------------
std::string Minutes(double seconds);

bool HdWanted(const std::string& group) {
  const std::vector<std::string> out = app.settings.List("hd_leave_out");
  return std::find(out.begin(), out.end(), group) == out.end();
}

void HdPage(Pen p) {
  const bool idle = !app.job.Running() && !app.busy, can = app.game_there && app.overhaul && idle;
  const double card = app.settings.Num("hd_card"), processor = app.settings.Num("hd_processor");
  const bool measured = card > 0 && processor > 0 && app.hd_card > 0;
  const auto seconds = [&](const HdGroup& g) { return measured ? g.card * card / app.hd_card + g.processor * processor / app.hd_processor : g.card + g.processor; };
  const auto size = [](double mb) { return BytesText(uintmax_t(mb * 1e6)); };
  if (!app.game_there) Notice(p, "Choose the game folder first, under Your games.");
  else if (!app.overhaul) Notice(p, "Install the overhaul first: it is what shows the HD textures in the game.");

  Words(p, "The pictures of the game are small for the screens of today. HD textures are the same pictures with four to sixteen times as many pixels: ground, buildings, officers, weapons, menus and effects look sharper. Nothing is redesigned.");
  p.y += Px(10);
  const Switch show = {"Quality", "texture_replace", "1", "0", "1"};
  bool on = IniValue(show) == "1";
  const float y = Row(p, "HD textures", app.hd_files ? std::to_string(app.hd_files) + " pictures, " + BytesText(uintmax_t(app.hd_bytes)) + ", are in your game." + (app.by_manager ? " To take them out: Help > Uninstall." : "") : "None are in your game yet. There are two ways to get them.", "", app.hd_files > 0, !app.hd_files);
  if (app.hd_files && OnOff("on.hd", p.Right() - Px(10), y, &on, app.game_there && idle)) SetIni(show.section, show.key, on ? "1" : "0");

  Heading(p, "Make them on this PC", app.card);
  Words(p, "Your graphics card makes them from your own game, with the free program Real-ESRGAN (45 MB, downloaded from its makers the first time). Only what has no HD version yet is made. So this also completes the ready-made pack, and after adding officers or outfits you can simply run it again.");
  p.y += Px(10);
  double time = 0, mb = 0;
  std::vector<std::string> groups;
  for (const HdGroup& g : app.hd) {
    const bool want = HdWanted(g.id);
    if (want) groups.push_back(g.id), time += seconds(g), mb += g.mb;
    const float line = Row(p, g.name, g.about, "up to " + size(g.mb) + (measured ? ", " + Minutes(seconds(g)) : ""), app.game_there);
    const int picked = Choices("hd." + g.id, p.Right() - Px(200), p.Right() - Px(10), line, {"Make", "Leave out"}, want ? 0 : 1, idle);
    if (picked >= 0) {
      Json out;
      out.type = Json::Array;
      for (const HdGroup& o : app.hd)
        if (o.id == g.id ? picked == 1 : !HdWanted(o.id)) out.a.push_back(Json::Of(o.id));
      app.settings.Set("hd_leave_out", out), SaveSettings();
    }
  }
  const bool measuring = app.job.Running() && app.job.kind == "bench";
  const std::string make = app.hd_files ? "Make what is missing" : "Make HD textures", measure = measuring ? "Measuring ..." : measured ? "Measure again" : "Measure my card";
  const float w = ButtonWidth(make), mw = ButtonWidth(measure);
  if (Button("hd.make", p.x, p.y, w, make, can && !groups.empty() && !app.running, true)) StartJob("hd", groups);
  if (Button("hd.measure", p.x + w + Px(8), p.y, mw, measure, can)) StartJob("bench", {});
  const std::string all = groups.empty() ? "Nothing is chosen." : measuring ? app.job.text + " ..." : measured ? "All that is chosen, from nothing: " + Minutes(time) + ", " + size(mb) + "." : "How long does it take here? Measuring says so, in under a minute.";
  Text(Body(14.5f), p.x + w + mw + Px(24), p.y + Px(15), all, Plain(kSoft), 0, p.w - w - mw - Px(28));
  p.y += Px(38);
  Words(p, std::string("You can stop at any time: what is finished stays, and the next run goes on from there.") + (app.room >= 0 ? " Free on this drive: " + BytesText(uintmax_t(app.room)) + "; it needs 6 GB more than the finished textures while it works." : ""), kGrey, 13.5f);
  p.y += Px(8);

  Game* pack = FindGame("pack");
  const Entry* entry = FindEntry("textures");
  if (pack && entry) {
    Heading(p, "Or download them ready-made", entry->installed ? "installed" : "", entry->installed ? 0 : -1);
    Words(p, "The same pictures, made on the author's PC: the better way with a weak graphics card. It has those of the original game and of the PS2 version, not those of the added officers and outfits. If there is more than one download, install them one after the other, or put them in one folder and choose that.");
    p.y += Px(8);
    const float cw = std::min(p.w, Px(640)), ch = Px(134);
    GameCard(*pack, p.x, p.y, cw, ch);
    if (pack->ok && (!entry->installed || app.by_manager)) {  // also a second one: an add-on
      const std::string put = entry->installed ? "Add this one" : "Install";
      const float bw = std::max(Px(120), ButtonWidth(put));
      const bool below = p.w - cw < bw + Px(20);
      if (Button("hd.pack", below ? p.x : p.x + cw + Px(16), below ? p.y + ch + Px(10) : p.y + ch * 0.5f - Px(15), bw, put, can && !app.running, true)) StartJob("install", {entry->part});
      if (below) p.y += Px(40);
    }
    p.y += ch + Px(12);
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y));
  ImGui::Dummy(ImVec2(1, 1));
}

// ---- Install: the third step, and "Install" at the end of Content; also where a job shows how far it is --------------------
std::string Minutes(double seconds) {
  const int m = int(std::ceil(seconds / 60));
  return seconds < 55 ? "less than a minute" : m == 1 ? "about a minute" : "about " + std::to_string(m) + " minutes";
}

const char* JobTitle() {
  const std::string& kind = app.job.kind;
  return kind == "remove" ? "Taking out" : kind == "update" ? "Updating" : kind == "putback" ? "Putting back" : kind == "drop" ? "Deleting the copies" : kind == "hd" ? "Making HD textures" : kind == "bench" ? "Measuring your graphics card" : "Installing";
}

void JobRunning(Pen& p) {
  Job& job = app.job;
  const char* title = JobTitle();
  if (app.ask_close) {
    Notice(p, "The launcher is still working in your game folder. Closing it stops the work; what is finished by then stays.");
    float w = ButtonWidth("Stop and close");
    if (Button("stop_close", p.x, p.y, w, "Stop and close", !job.stopping, true)) StopJob();
    if (Button("go_on", p.x + w + Px(8), p.y, ButtonWidth("Keep going"), "Keep going", !job.stopping)) app.ask_close = false;
    p.y += Px(44);
  }
  char percent[16];
  std::snprintf(percent, sizeof percent, "%d%%", int(job.done * 100));
  Heading(p, title, percent);
  DrawBlocks(p.x, p.y, p.Right(), p.y + Px(26), float(job.done), false);
  p.y += Px(38);
  Text(Label(16), p.x, p.y + Px(10), job.stopping ? "STOPPING ..." : Capitals(job.text.empty() ? "Starting" : job.text), kRowInk, 0, p.w * 0.72f);
  const double spent = ImGui::GetTime() - job.started;
  Text(Body(14.5f), p.Right(), p.y + Px(10), (job.left >= 0 ? Minutes(job.left) + " left" : spent > 60 ? "since " + Minutes(spent) : ""), Plain(kSoft), 1, p.w * 0.26f);
  p.y += Px(34);
  Notice(p, job.wait);
  const bool converts = job.kind == "install" || job.kind == "update";
  const bool hd = job.kind == "hd";
  Words(p, hd ? "Your graphics card is busy with this, so other games and videos may stutter meanwhile. Do not start the game until it is finished." :
        job.kind == "remove" ? "The original files go back to their places. Your saves are not touched." :
        !converts ? "Your saves are not touched." :
        "Your games are only read. You can use the PC for other things meanwhile: this work steps back when something else needs the processor. Do not start the game until it is finished.");
  p.y += Px(12);
  const float w = ButtonWidth("Stop");
  if (Button("stop", p.x, p.y, w, "Stop", !job.stopping)) StopJob();
  Text(Body(14), p.x + w + Px(16), p.y + Px(15), hd ? "What is finished stays, and the next run goes on from there." : converts ? "What was converted is kept, so the next try goes on from there." : "", Plain(kGrey), 0, p.w - w - Px(20));
  p.y += Px(50);
  if (!job.notes.empty()) Heading(p, "Good to know");
  for (const std::string& n : job.notes) Words(p, n), p.y += Px(6);
}

void JobDone(Pen& p) {
  const Job& job = app.job;
  const bool some = !job.left_out.empty() && !job.cancelled && job.error.empty();
  Notice(p, !job.error.empty() ? "It did not work: " + job.error : job.cancelled ? "Stopped. Your game works as before; what was finished stays." :
         job.kind == "remove" ? (job.ok ? "Taken out. The original files are back in their places." : "Not everything could be taken out. Help > Log says why.") :
         job.kind == "putback" && job.ok ? "Your install from before is back, as it was." :
         job.kind == "drop" && job.ok ? "The copies are deleted." :
         some ? "Finished, but not everything could be done:" : job.ok ? (job.kind == "update" ? "Finished." : job.kind == "hd" ? "Finished. The HD textures are in your game." : "Finished. Everything is in your game now.") :
         "It did not work. Nothing half-done is in your game. Help > Log says why.", job.ok);
  for (const auto& [part, why] : job.left_out) {
    const Entry* e = EntryOfPart(part);
    Row(p, e ? e->name : part, why, "left out", true, true);
  }
  if (!job.notes.empty()) {
    Heading(p, "Good to know");
    for (const std::string& n : job.notes) Words(p, n), p.y += Px(6);
    p.y += Px(8);
  }
  if (job.kind == "install" && job.ok && !app.hd_files) Words(p, "For a sharper picture, look at the page HD pack next."), p.y += Px(12);
  const float w = Px(220);
  if (Button("job_done", p.x, p.y, w, "OK", true, true)) {
    const int page = job.kind == "hd" ? kHd : job.ok ? kPlay : kContent;
    app.job = {};
    app.page = page;
  }
  p.y += Px(50);
}

void InstallPage(Pen p) {
  if (app.job.state != Job::kNone) {
    app.job.Running() ? JobRunning(p) : JobDone(p);
    ImGui::SetCursorScreenPos(ImVec2(p.x, p.y));
    ImGui::Dummy(ImVec2(1, 1));
    return;
  }
  if (app.own) Notice(p, "The officers that you put in by hand are made anew in the same run, because they share menu pictures with all the others.");
  if (app.running) Notice(p, "The game is running. Close it before you install.");
  const std::vector<const Entry*> list = ToInstall();
  std::vector<std::string> parts;
  for (const Entry* e : list) parts.push_back(e->part);
  Heading(p, list.empty() ? "Nothing to install" : SumText(list), GameFolder().empty() ? "" : PathText(GameFolder()));
  Words(p, list.empty() ? "Nothing is ticked. Tick what you want under Content." :
        "Press Install and wait. You can use the PC meanwhile, but do not start the game. Stop works at any time. The original files are kept, so everything can be taken out again, and your saves are not touched.");
  p.y += Px(12);
  const float w = Px(220);
  const bool can = app.game_there && GameOk("pc") && !list.empty() && !app.running && !app.busy;
  if (Button("install", p.x, p.y, w, "Install", can, true)) StartJob("install", parts);
  const std::string text = app.busy ? "Looking at your games ..." : !app.game_there ? "Choose the folder of the PC game first." : !GameOk("pc") ? "This PC game cannot be used. The page Your games says why." :
      app.room >= 0 ? BytesText(uintmax_t(app.room)) + " free on this drive" + (app.room < 25e9 && FindEntry("ps2_content") && app.wanted.count("ps2_content") ? "; converting the PS2 parts takes up to 15 GB for a while" : "") : "";
  Text(Body(14), p.x + w + Px(16), p.y + Px(15), text, Plain(kSoft), 0, p.w - w - Px(20));
  p.y += Px(50);
  if (!list.empty()) Heading(p, "What goes in");
  for (const Entry* e : list) {
    const float y = Row(p, e->name, e->about, e->required ? "always" : "", true, true);
    Text(Body(14), p.Right() - Px(12), y, e->size + (e->time.empty() ? "" : (e->size.empty() ? "" : ", ") + e->time), Plain(kSoft), 1, p.w * 0.4f);
  }
  ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + Px(10)));
  ImGui::Dummy(ImVec2(1, 1));
}

// ---- the window ------------------------------------------------------------------------------------------------------------
void TitleBar(float w) {
  const float h = Px(34);
  canvas.dl->AddRectFilled(ImVec2(0, 0), ImVec2(w, h), Rgb(0x081519));
  Fade(0, h - 1, w, h, Rgb(kSilver, 0.5f), Rgb(kSilver, 0.1f));
  Text(Label(13), Px(16), h * 0.5f, "DW6 OVERHAUL", Plain(kSoft));
  const float bw = Px(46);
  const auto button = [&](int kind) {
    const float x = w - bw * float(3 - kind);
    bool hot;
    const bool clicked = Hit("window." + std::to_string(kind), x, 0, x + bw, h - 1, true, &hot);
    if (hot) canvas.dl->AddRectFilled(ImVec2(x, 0), ImVec2(x + bw, h - 1), kind == 2 ? Rgb(0xB0301C) : Rgb(kWhite, 0.12f));
    const ImVec2 c(x + bw * 0.5f, h * 0.5f);
    const float r = Px(5), line = std::max(1.f, Px(1.2f));
    const ImU32 ink = Rgb(kSoft);
    if (kind == 0) canvas.dl->AddLine(ImVec2(c.x - r, c.y), ImVec2(c.x + r, c.y), ink, line);
    if (kind == 1) canvas.dl->AddRect(ImVec2(c.x - r, c.y - r), ImVec2(c.x + r, c.y + r), ink, 0, line);
    if (kind == 2) {
      canvas.dl->AddLine(ImVec2(c.x - r, c.y - r), ImVec2(c.x + r, c.y + r), ink, line);
      canvas.dl->AddLine(ImVec2(c.x + r, c.y - r), ImVec2(c.x - r, c.y + r), ink, line);
    }
    return clicked;
  };
  if (button(0)) ShowWindow(app.window, SW_MINIMIZE);
  if (button(1)) ShowWindow(app.window, IsZoomed(app.window) ? SW_RESTORE : SW_MAXIMIZE);
  if (button(2)) PostMessageW(app.window, WM_CLOSE, 0, 0);
  g_drag = RECT{0, 0, LONG(w - bw * 3), LONG(h)};
}

void Footer(float x0, float y0, float x1, float y1) {
  DrawRow(x0, y0, x1, y1, 0.8f);
  const float y = (y0 + y1) * 0.5f;
  char work[64];
  std::snprintf(work, sizeof work, "%s, %d%%", JobTitle(), int(app.job.done * 100));
  const ImU32 dot = app.running ? Rgb(kGood) : app.busy ? Rgb(kAlert) : Rgb(kGrey);
  canvas.dl->AddCircleFilled(ImVec2(x0 + Px(20), y), Px(4.5f), dot);
  Text(Body(13.5f), x0 + Px(34), y, app.job.Running() ? work : app.running ? "The game is running" : app.busy ? "Looking at your games ..." : "The game is not running", Plain(kSoft));
  Text(Body(13), x1 - Px(16), y, app.manager_version.empty() ? std::string() : "Overhaul " + app.manager_version, Plain(kGrey), 1);
}

void SideMenu(float x0, float y0, float x1, float y1) {
  static const Page kSteps[] = {kGames, kContent, kInstall};
  static const char* const kStepNames[] = {"1  Your games", "2  What you want", "3  Install"};
  const Bow bow = {x0 + Px(26), y0 - Px(20), y1 - Px(4), Px(34)};
  const float h = Px(38), step = Px(47);
  float y = y0 + Px(22);
  const int count = app.first_start ? 3 : kInstall;
  float bead = -1;
  for (int i = 0; i < count; ++i) {
    const int page = app.first_start ? kSteps[i] : i;
    const std::string name = app.first_start ? kStepNames[i] : kPageNames[i];
    bool hot;
    if (Hit("page." + std::string(kPageNames[page]), bow.At(y + h * 0.5f), y, x1 - Px(6), y + h, true, &hot) && app.page != page) {
      app.page = page, app.notice.clear();
      if (page == kSaves) RefreshSaves();
      if (page == kPlay || page == kContent || page == kHd) Rescan();
    }
    const float left = bow.At(y + h * 0.5f);
    const bool now = app.page == page || (page == (app.job.kind == "hd" ? kHd : kContent) && app.page == kInstall && !app.first_start);
    DrawRow(left, y, x1 + Px(16), y + h, 0.95f);
    if (now || hot) DrawFocus(left, y, x1 + Px(10), y + h, now ? 1.f : 0.45f);
    if (now) bead = y + h * 0.5f;
    Text(Label(16.5f), left + Px(26), y + h * 0.5f, Capitals(name), now ? Fire() : kRowInk, 0, x1 - left - Px(36));
    y += step;
  }
  DrawBow(bow);
  if (bead > 0) DrawBead(bow, bead);
  if (app.first_start) {
    const float w = ButtonWidth("Skip");
    if (Button("skip", bow.At(y + Px(20)) + Px(26), y + Px(14), w, "Skip")) app.first_start = false, app.settings.Set("set_up", Json::Of(true)), SaveSettings(), app.page = kPlay;
  }
}

}  // namespace

void Frame() {
  const double now = ImGui::GetTime();
  TakeAnswers();
  if (now - app.running_checked > 1) app.running_checked = now, app.running = !app.game_closed && ProcessRunning(L"DW6_WIN.exe"), app.ini.Refresh();
  ImGuiIO& io = ImGui::GetIO();
  ImGui::SetNextWindowPos(ImVec2(0, 0));
  ImGui::SetNextWindowSize(io.DisplaySize);
  ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0, 0));
  ImGui::Begin("launcher", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings |
               ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoScrollWithMouse);
  ImGui::PopStyleVar();
  canvas.dl = ImGui::GetWindowDrawList();
  const float w = io.DisplaySize.x, h = io.DisplaySize.y, bar = Px(34), banner = Px(150), foot = Px(34), side = Px(250);
  DrawBackground(0, bar, w, h);
  DrawBanner(0, bar, w, bar + banner, "Dynasty Warriors 6", "Overhaul", "In the game, click both sticks (L3 + R3) or press F10 to open the overhaul's menu");
  TitleBar(w);
  const float top = bar + banner;
  SideMenu(0, top, side, h - foot);
  Footer(0, h - foot, w, h);
  // A controller's shoulder buttons go through the pages.
  if (!app.first_start && (ImGui::IsKeyPressed(ImGuiKey_GamepadR1, false) || ImGui::IsKeyPressed(ImGuiKey_GamepadL1, false)))
    app.page = (std::min(app.page, int(kHelp)) + (ImGui::IsKeyPressed(ImGuiKey_GamepadR1, false) ? 1 : kInstall - 1)) % kInstall;

  ImGui::SetCursorScreenPos(ImVec2(side + Px(20), top));
  ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(Px(12), Px(16)));
  if (app.ask_close && app.job.state == Job::kDone) app.ask_close = false, PostMessageW(app.window, WM_CLOSE, 0, 0);
  const bool bottom_bar = app.first_start ? app.page != kInstall : app.page == kContent && !app.job.Running() && !ToInstall().empty();
  const float content_h = h - foot - top - (bottom_bar ? Px(50) : 0);
  ImGui::PushID(app.page * 10 + (app.page == kContent ? app.tab : app.page == kSaves ? app.saves_tab : app.page == kHelp ? app.help_tab : 0));
  ImGui::BeginChild("page", ImVec2(w - side - Px(28), content_h), ImGuiChildFlags_AlwaysUseWindowPadding | ImGuiChildFlags_NavFlattened);
  canvas.dl = ImGui::GetWindowDrawList();
  const ImVec2 at = ImGui::GetCursorScreenPos();
  Pen p{at.x, at.y, ImGui::GetContentRegionAvail().x - Px(8)};
  Notice(p, app.problem);
  Notice(p, app.notice);
  switch (app.page) {
    case kPlay: PlayPage(p); break;
    case kGames: GamesPage(p); break;
    case kContent: ContentPage(p); break;
    case kHd: HdPage(p); break;
    case kSaves: SavesPage(p, top + content_h); break;
    case kHelp: HelpPage(p, top + content_h); break;
    default: InstallPage(p); break;
  }
  ImGui::EndChild();
  ImGui::PopID();
  ImGui::PopStyleVar();
  canvas.dl = ImGui::GetWindowDrawList();
  // Once it is installed, the bar is only there when something new is ticked: switches count without it.
  if (bottom_bar) {
    const float y = h - foot - Px(41);
    Fade(side + Px(30), y - Px(8), w, y - Px(7), Rgb(kSilver, 0.5f), Rgb(kSilver, 0.05f));
    const int count = app.job.Running() ? 0 : int(ToInstall().size());
    const std::string next = app.first_start ? "Next" : "Install";
    const float bw = std::max(Px(140), ButtonWidth(next));
    const bool can = app.first_start ? app.page != kGames || (app.game_there && GameOk("pc")) : count > 0;
    if (Button("next", w - Px(24) - bw, y, bw, next, can, can)) app.page = app.page == kGames ? kContent : kInstall;
    const std::string text = app.page == kGames ? (app.game_there && GameOk("pc") ? "" : app.busy ? "Looking for your games ..." : app.game_there ? "This PC game cannot be used." : "Choose the folder of the PC game to go on.") :
        app.job.Running() ? "" : count == 0 ? "Nothing new is ticked." : (app.first_start ? "" : "To be added to your game: ") + SumText(ToInstall());
    Text(Body(14.5f), w - Px(24) - bw - Px(18), y + Px(15), text, Plain(kSoft), 1);
  }
  ImGui::End();
}

// ---- fonts and colours ---------------------------------------------------------------------------------------------------
void SetUpFonts() {
  ImGuiIO& io = ImGui::GetIO();
  io.IniFilename = nullptr;
  static std::vector<std::string> kept;  // the font files stay in memory while they are used
  kept.reserve(8);
  const fs::path folder = WindowsFonts();
  const auto load = [&](std::initializer_list<const wchar_t*> names) -> ImFont* {
    for (const wchar_t* name : names) {
      std::string data;
      if (!ReadFile(folder / name, data) || data.empty()) continue;
      kept.push_back(std::move(data));
      ImFontConfig c;
      c.FontDataOwnedByAtlas = false;
      if (ImFont* f = io.Fonts->AddFontFromMemoryTTF(kept.back().data(), int(kept.back().size()), 20, &c)) return f;
    }
    return nullptr;
  };
  // The fonts of the overhaul's menu in the game; they come with Windows. Without them: Varela Round, in this program.
  canvas.text = load({L"segoeui.ttf", L"tahoma.ttf", L"arial.ttf"});
  if (!canvas.text) {
    if (HRSRC r = FindResourceW(nullptr, MAKEINTRESOURCEW(101), MAKEINTRESOURCEW(10))) {
      ImFontConfig c;
      c.FontDataOwnedByAtlas = false;
      canvas.text = io.Fonts->AddFontFromMemoryTTF(LockResource(LoadResource(nullptr, r)), int(SizeofResource(nullptr, r)), 20, &c);
    }
  }
  if (!canvas.text) canvas.text = io.Fonts->AddFontDefault();
  canvas.label = load({L"trebucbi.ttf", L"verdanaz.ttf", L"arialbi.ttf"});
  if (!canvas.label) canvas.label = canvas.text;
  canvas.title = load({L"palabi.ttf", L"georgiaz.ttf", L"timesbi.ttf"});
  if (!canvas.title) canvas.title = canvas.label;
  canvas.seal = load({L"msyhbd.ttc", L"msjhbd.ttc", L"YuGothB.ttc", L"msyh.ttc"});  // the kingdoms' characters; without it none
  io.FontDefault = canvas.text;
}

void SetUpStyle() {
  ImGuiStyle& s = ImGui::GetStyle();
  s = ImGuiStyle();
  ImGui::StyleColorsDark(&s);
  s.FontSizeBase = 15;
  s.WindowBorderSize = 0, s.ChildBorderSize = 1, s.FrameRounding = 0, s.ScrollbarSize = 11, s.ScrollbarRounding = 0;
  s.FramePadding = ImVec2(10, 6);
  const auto set = [&](ImGuiCol c, uint32_t rgb, float a) { s.Colors[c] = ImGui::ColorConvertU32ToFloat4(Rgb(rgb, a)); };
  set(ImGuiCol_WindowBg, kInk, 1), set(ImGuiCol_ChildBg, 0, 0), set(ImGuiCol_Text, 0xDCE7E7, 1), set(ImGuiCol_TextDisabled, kGrey, 0.9f);
  set(ImGuiCol_Border, kSilver, 0.35f), set(ImGuiCol_FrameBg, 0x0A1C21, 0.8f), set(ImGuiCol_FrameBgHovered, 0x16383E, 0.9f), set(ImGuiCol_FrameBgActive, 0x16383E, 1);
  set(ImGuiCol_ScrollbarBg, 0, 0.15f), set(ImGuiCol_ScrollbarGrab, kTeal, 0.9f), set(ImGuiCol_ScrollbarGrabHovered, 0x6FA5A4, 1), set(ImGuiCol_ScrollbarGrabActive, kChosen, 1);
  set(ImGuiCol_TextSelectedBg, kChosenGlow, 0.6f), set(ImGuiCol_NavCursor, kChosen, 0);
  s.ScaleAllSizes(canvas.scale);
  s.FontScaleDpi = canvas.scale;
}
