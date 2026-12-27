#include "gfx/overlay.h"

#include <windows.h>

#include <imgui.h>
#include <imgui_impl_dx9.h>
#include <imgui_impl_win32.h>
#include <imgui_internal.h>  // GetKeyData

#include <algorithm>
#include <atomic>
#include <cfloat>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <iterator>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

#include "core/config.h"
#include "core/log.h"
#include "core/pacing.h"
#include "core/restart.h"
#include "game/game.h"
#include "gfx/d3d9_hooks.h"
#include "gfx/menu_draw.h"
#include "gfx/menu_items.h"
#include "gfx/windows_hdr.h"
#include "input/gamepad.h"

extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler(HWND, UINT, WPARAM, LPARAM);

namespace dw6::overlay {

// ReShade's own overlay (Home) is open: the add-on reports it through
// DW6OV_SetMenuOpen() and the game's pads read neutral meanwhile.
std::atomic<bool> g_external_open{false};
// After a menu closes, the buttons that closed it are still held: keep the
// game's pads and keyboard neutral until they are released, so B, Start, Esc
// or the L3+R3 chord do not also reach the game.
std::atomic<bool> g_block_until_release{false};

namespace {

using menu::Item;
using namespace menu::draw;

std::atomic<bool> g_open{false};
bool g_init = false;
HWND g_hwnd = nullptr;
WNDPROC g_orig_wndproc = nullptr;
float g_scale = 1.0f;
// Back buffer size / client size: mouse messages arrive in client pixels, the
// menu is laid out in back-buffer pixels (they differ when supersampling).
std::atomic<float> g_mouse_sx{1.0f}, g_mouse_sy{1.0f};

std::mutex g_toast_mutex;
std::string g_toast;
double g_toast_until = 0;

// The banner at the start of the game: when it came, or one of these.
constexpr double kNoBanner = -1, kBannerNext = -2;
double g_banner_from = kNoBanner;

uint32_t g_prev_buttons = 0;
bool g_prev_f10 = false, g_prev_esc = false;

// ---- the menu's state (game thread only) ------------------------------------------------------------------------------
// ImGui supplies the letters, the draw lists and the state of keys and mouse. The rows, the focus and their looks are this
// file's own: there is no ImGui window.
constexpr double kSlideTime = 0.15;

int g_page = 0;
int g_page_turn = 0;            // LB/RB: pages to go this frame
bool g_unfolded = false;        // the "Advanced" part
bool g_ask = false;             // "Default" or "Restart the game" was pressed once
bool g_mouse_used = false;      // since opening: shows the pointer
POINT g_open_cursor = {};
bool g_just_opened = false;
double g_open_time = 0, g_change_time = -1;  // a change that is not in the ini yet, or -1
std::vector<float> g_at_start;  // what every setting was when the game started

// Where the focus is: a setting, one of the rows that are not settings, or a challenge.
enum class RowKind { kLine, kHeading, kItem, kFold, kDefault, kRestart, kInfo };
struct Focus {
  RowKind kind = RowKind::kItem;
  const Item* item = nullptr;
  int info = -1;  // of menu::Challenges
  bool operator==(const Focus&) const = default;
};
Focus g_focus;
bool g_follow = true;  // scroll to the focus
size_t g_top = 0;      // the first row shown
const Item* g_drag = nullptr;  // the number the mouse is pulling

struct Row {
  RowKind kind;
  const Item* item = nullptr;
  std::string text;
  bool alert = false;
  float height = 0, y = 0;  // y: when it is shown
  bool shown = false;
  int info = -1;
  bool CanFocus() const { return kind != RowKind::kLine && kind != RowKind::kHeading; }
  Focus AsFocus() const { return {kind, item, info}; }
};

constexpr UINT kQuitNow = WM_APP + 0x6D6;  // to the window, from the menu
bool g_restarting = false;                // another copy of the game waits for the end of this one

LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
  if (msg == kQuitNow && g_restarting) return restart::Quit(hwnd), 0;
  // F10 arrives as WM_SYSKEYDOWN (it is the menu-bar key) and, if passed on,
  // puts the window into modal menu mode. Swallow it here; the toggle itself is
  // polled in PollPads so it works however the game reads its keyboard.
  if ((msg == WM_KEYDOWN || msg == WM_SYSKEYDOWN || msg == WM_KEYUP || msg == WM_SYSKEYUP) && wp == VK_F10)
    return 0;
  if (msg == WM_SYSCOMMAND && (wp & 0xFFF0) == SC_KEYMENU && lp == 0) return 0;
  if (g_open) {
    // Client pixels -> back-buffer pixels (WM_MOUSEWHEEL carries screen coordinates the backend ignores).
    if (msg >= WM_MOUSEFIRST && msg <= WM_MOUSELAST && msg != WM_MOUSEWHEEL && msg != WM_MOUSEHWHEEL) {
      const int x = static_cast<short>(LOWORD(lp)), y = static_cast<short>(HIWORD(lp));
      const int sx = static_cast<int>(std::lround(x * g_mouse_sx.load()));
      const int sy = static_cast<int>(std::lround(y * g_mouse_sy.load()));
      lp = MAKELPARAM(static_cast<WORD>(static_cast<short>(sx)), static_cast<WORD>(static_cast<short>(sy)));
    }
    ImGui_ImplWin32_WndProcHandler(hwnd, msg, wp, lp);
    switch (msg) {  // swallow input the game would otherwise also see
      case WM_KEYDOWN: case WM_KEYUP: case WM_CHAR: case WM_SYSKEYDOWN: case WM_SYSKEYUP:
      case WM_MOUSEMOVE: case WM_LBUTTONDOWN: case WM_LBUTTONUP: case WM_RBUTTONDOWN:
      case WM_RBUTTONUP: case WM_MOUSEWHEEL:
        return 0;
    }
  }
  return CallWindowProcA(g_orig_wndproc, hwnd, msg, wp, lp);
}

ImFont* LoadFont(ImGuiIO& io, const std::wstring& folder, const wchar_t* const (&names)[3]) {
  for (const wchar_t* name : names) {
    const std::wstring wpath = folder + name;
    char path[MAX_PATH * 3] = {};
    if (GetFileAttributesW(wpath.c_str()) == INVALID_FILE_ATTRIBUTES ||
        WideCharToMultiByte(CP_UTF8, 0, wpath.c_str(), -1, path, sizeof(path), nullptr, nullptr) <= 0)
      continue;
    ImFontConfig config;
    config.OversampleH = 2;  // the capitals are stretched
    if (ImFont* font = io.Fonts->AddFontFromFileTTF(path, 20, &config)) return font;
  }
  return nullptr;
}

// Fonts that come with Windows, the closest to the game's: Trebuchet for its wide slanted capitals, Palatino for the
// written look of its headings.
void LoadFonts(ImGuiIO& io) {
  wchar_t windir[MAX_PATH] = {};
  GetWindowsDirectoryW(windir, MAX_PATH);
  const std::wstring folder = std::wstring(windir) + L"\\Fonts\\";
  Canvas& c = g_canvas;
  c.text = LoadFont(io, folder, {L"segoeui.ttf", L"tahoma.ttf", L"arial.ttf"});  // the first one added is ImGui's default
  if (!c.text) c.text = io.Fonts->AddFontDefault();
  c.label = LoadFont(io, folder, {L"trebucbi.ttf", L"verdanaz.ttf", L"arialbi.ttf"});
  if (!c.label) c.label = c.text;
  c.title = LoadFont(io, folder, {L"palabi.ttf", L"georgiaz.ttf", L"timesbi.ttf"});
  if (!c.title) c.title = c.label;
}

void Init(IDirect3DDevice9* dev, HWND hwnd) {
  IMGUI_CHECKVERSION();
  ImGui::CreateContext();
  ImGuiIO& io = ImGui::GetIO();
  io.IniFilename = nullptr;  // settings live in dw6overhaul.ini
  io.ConfigFlags |= ImGuiConfigFlags_NoMouseCursorChange;  // the game owns the OS cursor; ImGui draws its own
  io.BackendFlags |= ImGuiBackendFlags_HasGamepad;  // or ImGui drops the keys of PollPads
  LoadFonts(io);
  ImGui_ImplWin32_Init(hwnd);
  ImGui_ImplDX9_Init(dev);
  g_hwnd = menu::g_window = hwnd;
  g_orig_wndproc = reinterpret_cast<WNDPROC>(SetWindowLongPtrA(hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(&WndProc)));
  for (const Item& item : menu::Items()) g_at_start.push_back(menu::Value(item));
  g_init = true;
  LOG("overlay: initialised on hwnd %p", hwnd);
  g_banner_from = kBannerNext;
}

bool KeyDown(int vk) { return GetForegroundWindow() == g_hwnd && (GetAsyncKeyState(vk) & 0x8000) != 0; }

// Opens and closes the menu (L3+R3, F10, Start, B/Esc) and turns pages (LB/RB); while it is open, the pads' other buttons
// become ImGui keys, where the keyboard's arrive too.
void PollPads() {
  gamepad::State s;
  uint32_t buttons = 0;
  float lx = 0, ly = 0;
  for (int i = 0; i < gamepad::kMaxPads; ++i) {
    gamepad::Get(i, &s);
    if (!s.connected) continue;
    buttons |= s.buttons;
    if (std::abs(s.lx) > std::abs(lx)) lx = s.lx;
    if (std::abs(s.ly) > std::abs(ly)) ly = s.ly;
  }
  const uint32_t pressed = buttons & ~g_prev_buttons;
  g_prev_buttons = buttons;
  const bool f10 = KeyDown(VK_F10), esc = KeyDown(VK_ESCAPE);
  const bool f10_pressed = f10 && !g_prev_f10, esc_pressed = esc && !g_prev_esc;
  g_prev_f10 = f10;
  g_prev_esc = esc;

  // The release latch: nothing that opened or closed a menu may reach the game.
  if (g_block_until_release && buttons == 0 && !esc && !f10 && !KeyDown(VK_RETURN) && !KeyDown(VK_SPACE))
    g_block_until_release = false;

  const uint32_t sticks = gamepad::kLS | gamepad::kRS;
  const bool chord = (buttons & sticks) == sticks && (pressed & sticks) != 0;
  if (!g_open) {
    if ((chord || f10_pressed) && !g_external_open) SetOpen(true);
    return;
  }
  const bool back = (pressed & gamepad::kB) || esc_pressed;
  if (back && g_ask) {  // it answers the question first
    g_ask = false;
  } else if (chord || f10_pressed || back || (pressed & gamepad::kStart)) {
    SetOpen(false);
    return;
  }
  if (pressed & gamepad::kLB) --g_page_turn;
  if (pressed & gamepad::kRB) ++g_page_turn;

  ImGuiIO& io = ImGui::GetIO();
  const auto key = [&](ImGuiKey k, bool down) { io.AddKeyEvent(k, down); };
  // The stick, one direction at a time: down a list must not also change its values.
  const bool upright = std::abs(ly) >= std::abs(lx);
  key(ImGuiKey_GamepadDpadUp, (buttons & gamepad::kUp) || (upright && ly < -0.5f));
  key(ImGuiKey_GamepadDpadDown, (buttons & gamepad::kDown) || (upright && ly > 0.5f));
  key(ImGuiKey_GamepadDpadLeft, (buttons & gamepad::kLeft) || (!upright && lx < -0.5f));
  key(ImGuiKey_GamepadDpadRight, (buttons & gamepad::kRight) || (!upright && lx > 0.5f));
  key(ImGuiKey_GamepadFaceDown, (buttons & gamepad::kA) != 0);  // by place: A / Cross / Nintendo B
  key(ImGuiKey_GamepadFaceLeft, (buttons & gamepad::kX) != 0);  // X / Square / Nintendo Y
}

// ---- changing settings ------------------------------------------------------------------------------------------------------
void Change(const Item& item, float value) {
  if (value == menu::Value(item)) return;
  config::Set(item.key, value);
  g_change_time = ImGui::GetTime();
}

// Not at every step of a number that is held.
void SaveChanges(bool now) {
  if (g_change_time < 0 || (!now && ImGui::GetTime() - g_change_time < 0.5)) return;
  g_change_time = -1;
  config::Save();
}

const char* Blocked(const Item& item) { return item.blocked ? item.blocked(config::Get()) : nullptr; }

// Changed since the game started, and it shows only after the next start.
bool Due(const Item& item) {
  if (item.due) return item.due();
  const size_t i = static_cast<size_t>(&item - menu::Items().data());
  return (item.applies == menu::Applies::kStart || item.applies == menu::Applies::kScreen) && i < g_at_start.size() &&
         g_at_start[i] != menu::Value(item);
}

// ---- the rows of a page -------------------------------------------------------------------------------------------------------
struct Layout {
  uint32_t position;     // [Menu] menu_position
  float x0, y0, x1, y1;  // of the whole menu
  Bow bow;
  float label, value, right;  // left edges of the names and the values, right end of both
  float line;                 // under the heading
};

Layout Place(ImVec2 screen, const DW6OV_Settings& s) {
  Layout l = {};
  l.position = s.menu_position;
  // The 16:9 area the HUD uses, on wider screens.
  float area_x = 0, area_w = screen.x;
  if (s.hud_mode == 0 && screen.x > screen.y * 16.f / 9.f) area_w = screen.y * 16.f / 9.f, area_x = (screen.x - area_w) * 0.5f;
  if (l.position == 0) {
    const float w = std::min(Px(1160), screen.x * 0.94f), h = std::min(Px(900), screen.y * 0.96f);
    l.x0 = (screen.x - w) * 0.5f, l.y0 = (screen.y - h) * 0.5f, l.x1 = l.x0 + w, l.y1 = l.y0 + h;
  } else {
    const float w = std::min(screen.x, std::max(area_w * 0.355f, Px(615)));
    // Slides in from its side.
    const float t = std::clamp(static_cast<float>((ImGui::GetTime() - g_open_time) / kSlideTime), 0.f, 1.f);
    const float away = (1 - t) * (1 - t) * (1 - t) * w;
    l.x0 = l.position == 1 ? area_x - away : area_x + area_w - w + away;
    l.x1 = l.x0 + w, l.y0 = 0, l.y1 = screen.y;
  }
  l.x0 = std::round(l.x0), l.x1 = std::round(l.x1);
  l.line = l.y0 + Px(96);
  l.bow = {l.x0 + Px(34), l.line + Px(4), l.y1 - Px(20), Px(l.position == 0 ? 52.f : 36.f)};
  l.label = l.bow.x + l.bow.depth + Px(12);
  l.right = l.x1 - Px(l.position == 0 ? 44.f : 26.f);
  l.value = l.label + std::round((l.right - l.label) * (l.position == 0 ? 0.40f : 0.475f));
  return l;
}

constexpr float kRowGap = 4;
Face RowFace() { return LabelFace(20); }
Face NoteFace() { return TextFace(17.5f); }

std::vector<Row> RowsOf(menu::Page page, const Layout& l, const DW6OV_Settings& s) {
  std::vector<Row> rows;
  const float width = l.right - l.label;
  const auto line = [&](const menu::Note& note) {
    if (note.text.empty()) return;
    rows.push_back({RowKind::kLine, nullptr, note.text, note.alert,
                    Paragraph(NoteFace(), 0, 0, width, note.text, {}, false) + Px(8)});
  };
  const auto heading = [&](const char* text) { rows.push_back({RowKind::kHeading, nullptr, text, false, Px(36)}); };
  line(menu::PageNote(page, s));
  const char* section = "";
  int hidden = 0;
  // The button to restart is right under what waits for it; with several, under the last one.
  const Item* waits = nullptr;
  for (const Item& item : menu::Items())
    if (item.page == page && !item.advanced && Due(item)) waits = &item;
  if (page == menu::Page::kChallenges) {
    const auto& all = menu::Challenges();
    for (size_t i = 0; i < all.size(); ++i) {
      if (std::strcmp(section, all[i].section)) heading(section = all[i].section);
      rows.push_back({RowKind::kInfo, nullptr, all[i].officer, false, Px(38), 0, false, static_cast<int>(i)});
    }
    if (!all.empty()) return rows;
  }
  for (const Item& item : menu::Items()) {
    if (item.page != page) continue;
    if (item.advanced) {
      ++hidden;
      continue;
    }
    if (std::strcmp(section, item.section)) {
      section = item.section;
      heading(section);
      line(menu::SectionNote(page, section, s));
    }
    rows.push_back({RowKind::kItem, &item, item.label, false, Px(38)});
    if (&item == waits) rows.push_back({RowKind::kRestart, nullptr, "Restart the game", false, Px(38)});
  }
  if (page == menu::Page::kControls) {
    heading("Connected controllers");
    int n = 0;
    for (int i = 0; i < gamepad::kMaxPads; ++i) {
      gamepad::State pad;
      gamepad::Get(i, &pad);
      if (pad.connected) ++n, line({"Player " + std::to_string(i + 1) + ":  " + pad.name});
    }
    if (!n) line({"None. An Xbox, PlayStation or Switch Pro controller can be plugged in at any time."});
  }
  if (hidden) {
    heading("");
    rows.push_back({RowKind::kFold, nullptr, "Advanced", false, Px(38)});
    if (g_unfolded)
      for (const Item& item : menu::Items())
        if (item.page == page && item.advanced) rows.push_back({RowKind::kItem, &item, item.label, false, Px(38)});
  }
  if (!hidden) heading("");
  rows.push_back({RowKind::kDefault, nullptr, "Default", false, Px(38)});
  for (Row& r : rows)
    if (r.kind == RowKind::kHeading && r.text.empty()) r.height = Px(12);
  return rows;
}

int IndexOf(const std::vector<Row>& rows, const Focus& f) {
  for (size_t i = 0; i < rows.size(); ++i)
    if (rows[i].CanFocus() && rows[i].AsFocus() == f) return static_cast<int>(i);
  return -1;
}
int FirstRow(const std::vector<Row>& rows) {
  for (size_t i = 0; i < rows.size(); ++i)
    if (rows[i].CanFocus()) return static_cast<int>(i);
  return 0;
}

// Only whole rows are shown, so nothing has to be cut off. Returns whether there is more below.
bool Scroll(std::vector<Row>& rows, int focus, float top, float bottom) {
  const float room = bottom - top;
  const auto height = [&](size_t from, size_t to) {  // of the rows from..to
    float h = 0;
    for (size_t i = from; i <= to; ++i) h += rows[i].height + Px(kRowGap);
    return h - Px(kRowGap);
  };
  const size_t last = rows.size() - 1, at = static_cast<size_t>(focus);
  size_t end = last;  // the furthest first row: the last one is at the bottom then
  while (end > 0 && height(end - 1, last) <= room) --end;
  if (g_follow) {
    // One row more in both directions, and everything above the first setting.
    const size_t below = std::min(at + 1, last), above = focus == FirstRow(rows) ? 0 : at - 1;
    while (g_top < at && height(g_top, below) > room) ++g_top;
    if (g_top > above) g_top = above;
    g_follow = false;
  }
  g_top = std::min(g_top, end);
  float y = top;
  size_t i = g_top;
  for (; i < rows.size() && y + rows[i].height <= bottom + 0.5f; ++i) {
    rows[i].shown = true, rows[i].y = std::round(y);
    y += rows[i].height + Px(kRowGap);
  }
  if (i > g_top && i < rows.size() && rows[i - 1].kind == RowKind::kHeading) rows[i - 1].shown = false;  // not a heading alone
  return i < rows.size();
}

// ---- input ---------------------------------------------------------------------------------------------------------------------
// How often these keys count this frame: at once, then again and again while held. `held`: for how long, in seconds.
int Pressed(std::initializer_list<ImGuiKey> keys, float* held = nullptr) {
  int n = 0;
  for (const ImGuiKey key : keys) {
    n += ImGui::GetKeyPressedAmount(key, 0.35f, 0.085f);
    if (held) *held = std::max(*held, ImGui::GetKeyData(key)->DownDuration);
  }
  return std::min(n, 3);
}
bool PressedOnce(std::initializer_list<ImGuiKey> keys) {
  return std::any_of(keys.begin(), keys.end(), [](ImGuiKey key) { return ImGui::IsKeyPressed(key, false); });
}

bool Inside(ImVec2 a, ImVec2 b) {
  const ImVec2 m = ImGui::GetIO().MousePos;
  return g_mouse_used && m.x >= a.x && m.x < b.x && m.y >= a.y && m.y < b.y;
}
bool Clicked(ImVec2 a, ImVec2 b) { return Inside(a, b) && ImGui::IsMouseClicked(ImGuiMouseButton_Left); }

void TurnPage(int to) {
  to = (to % menu::kPageCount + menu::kPageCount) % menu::kPageCount;
  if (to == g_page) return;
  g_page = to;
  g_focus = {}, g_top = 0, g_follow = true, g_ask = false, g_drag = nullptr;
}

void PressDefault() {
  if (g_ask)
    for (const Item& item : menu::Items())
      if (static_cast<int>(item.page) == g_page) Change(item, menu::Default(item));
  g_ask = !g_ask;
}

// Another copy of the game starts and waits, then this one ends.
void PressRestart() {
  if (g_restarting) return;
  g_ask = !g_ask;
  if (g_ask) return;
  SaveChanges(true);
  if (!restart::Start()) {
    Toast("The game could not be started again. Close it and start it yourself.");
    return;
  }
  g_restarting = true;
  SetOpen(false);
  PostMessageA(g_hwnd, kQuitNow, 0, 0);
}

void PressConfirm(const Focus& f) {
  if (f.kind == RowKind::kFold) {
    g_unfolded = !g_unfolded;
    g_follow = true;
  } else if (f.kind == RowKind::kDefault) {
    PressDefault();
  } else if (f.kind == RowKind::kRestart) {
    PressRestart();
  } else if (f.item && !f.item->choices.empty() && !Blocked(*f.item)) {
    const float value = menu::Value(*f.item), next = menu::Step(*f.item, value, 1);
    Change(*f.item, next != value ? next : f.item->choices.front().value);  // round and round
  }
}

void MoveFocus(const std::vector<Row>& rows, int by) {
  int i = std::max(0, IndexOf(rows, g_focus));
  const int n = static_cast<int>(rows.size());
  for (; by; by += by > 0 ? -1 : 1)
    do i = (i + (by > 0 ? 1 : n - 1)) % n;
    while (!rows[i].CanFocus());
  g_focus = rows[i].AsFocus();
  g_follow = true, g_ask = false;
}

void Keys(const std::vector<Row>& rows) {
  const int down = Pressed({ImGuiKey_DownArrow, ImGuiKey_GamepadDpadDown}) - Pressed({ImGuiKey_UpArrow, ImGuiKey_GamepadDpadUp});
  if (down) MoveFocus(rows, down);
  float held = 0;
  const int right = Pressed({ImGuiKey_RightArrow, ImGuiKey_GamepadDpadRight}, &held) - Pressed({ImGuiKey_LeftArrow, ImGuiKey_GamepadDpadLeft}, &held);
  if (right && g_focus.item && !Blocked(*g_focus.item))
    Change(*g_focus.item, menu::Step(*g_focus.item, menu::Value(*g_focus.item), right > 0 ? 1 : -1,
                                     std::abs(right) * (held > 2.5f ? 5 : held > 1.2f ? 2 : 1)));
  if (right && g_focus.kind == RowKind::kFold && g_unfolded != right > 0) PressConfirm(g_focus);
  if (PressedOnce({ImGuiKey_Enter, ImGuiKey_KeypadEnter, ImGuiKey_Space, ImGuiKey_GamepadFaceDown})) PressConfirm(g_focus);
  if (PressedOnce({ImGuiKey_Delete, ImGuiKey_GamepadFaceLeft}) && g_focus.item && !Blocked(*g_focus.item))
    Change(*g_focus.item, menu::Default(*g_focus.item));
}

// ---- drawing -------------------------------------------------------------------------------------------------------------------
void DrawBehind(const Layout& l) {
  // Dark enough to read white letters over a bright sky, and soft at the sides that end in the middle of the picture.
  constexpr int kRows = 41;
  const bool centre = l.position == 0;
  const float soft = Px(46), right = l.position == 2 && l.x1 >= ImGui::GetIO().DisplaySize.x - 1 ? 0 : soft;
  const Bow& b = l.bow;
  ImVec2 at[kRows * 4];
  ImU32 col[kRows * 4];
  for (int i = 0; i < kRows; ++i) {
    const float y = l.y0 + (l.y1 - l.y0) * i / (kRows - 1);
    // Left it goes to the edge of the screen, right it starts at the bow.
    const float x = l.position == 1 ? l.x0 : b.At(y) - Px(10), out = l.position == 1 ? x : x - soft;
    const float edge = centre ? std::clamp(std::min(y - l.y0, l.y1 - y) / Px(50), 0.f, 1.f) : 1;
    const float xs[4] = {out, x, l.x1 - right * (centre ? 1 : 0.4f), l.x1 + (centre ? 0 : right)};
    const float a[4] = {l.position == 1 ? 0.93f : 0, 0.93f, right > 0 ? 0.90f : 0.93f, right > 0 ? 0 : 0.93f};
    for (int k = 0; k < 4; ++k) at[i * 4 + k] = ImVec2(xs[k], y), col[i * 4 + k] = Rgb(kInk, a[k] * edge);
  }
  Mesh(at, col, kRows, 4);
}

void DrawPages(const Layout& l) {
  const float y = l.line + Px(31), h = Px(26), gap = Px(9);
  const float left = l.bow.At(y) + Px(14);
  float x = left;
  const auto turn = [&](Button button, float at, int by) {
    const float w = DrawButton(button, at, y, h);
    if (Clicked(ImVec2(at, y - h * 0.5f), ImVec2(at + w, y + h * 0.5f))) g_page_turn += by;
    return w;
  };
  x += turn(Button::kPageLeft, x, -1) + gap;
  const float end = l.right - DrawButton(Button::kPageRight, 0, 0, h, false);
  turn(Button::kPageRight, end, 1);
  // The names in the same size, spread over the room between the two buttons. Where all of them would be too small to read
  // (a narrow menu at 720 lines), those furthest from this page are left out.
  Face face = LabelFace(l.position == 0 ? 18.f : 16.f);
  face.stretch = 1;
  float widths[menu::kPageCount], total;
  const float room = end - gap - x;
  int from = 0, to = menu::kPageCount;
  for (;;) {
    total = 0;
    for (int i = from; i < to; ++i) total += widths[i] = Width(face, Capitals(menu::kPageNames[i]));
    if (total + (to - from - 1) * Px(8) <= room || to - from == 1) break;
    if (face.size > 10) face.size -= 1;
    else if (to - 1 - g_page > g_page - from) --to;
    else ++from;
  }
  const float space = std::min(Px(34), (room - total) / (to - from));
  x += space * 0.5f + (room - total - space * (to - from)) * 0.5f;
  for (int i = from; i < to; ++i) {
    const ImVec2 a(x - space * 0.5f, y - h * 0.7f), b(x + widths[i] + space * 0.5f, y + h * 0.7f);
    const bool here = i == g_page, over = Inside(a, b);
    if (here) Glow(ImVec2(x + widths[i] * 0.5f, y + Px(2)), widths[i] * 0.75f, Px(22), Rgb(kChosenGlow, 0.75f));
    Text(face, x, y, Capitals(menu::kPageNames[i]), here ? Ink{0xFFE7A0, kChosen, 1, 0, 0, 1, 1} : Plain(over ? kWhite : kSilver, over ? 1 : 0.85f));
    if (here) Fade(x, y + Px(13), x + widths[i], y + Px(15), Rgb(kChosen), Rgb(kChosen, 0.2f));
    if (Clicked(a, b)) TurnPage(i);
    x += widths[i] + space;
  }
}

// The values of a setting: its choices side by side if they fit, else the one that is set between two arrows; numbers as
// the game shows its volumes.
void DrawValue(const Layout& l, const Row& row, bool focused, bool blocked) {
  const Item& item = *row.item;
  const float y = row.y + row.height * 0.5f, x0 = l.value, value = menu::Value(item);
  const float x1 = std::min(l.right, x0 + Px(440));  // in the middle of the screen there is more room than is of use
  const int at = menu::Index(item, value);
  const uint32_t plain = blocked ? kGrey : kWhite;
  const auto chosen = [&](float x, float width) {
    if (!blocked) Glow(ImVec2(x + width * 0.5f, y), width * 0.5f + Px(20), Px(21), Rgb(kChosenGlow, 0.85f));
  };
  const Ink lit = blocked ? Ink{0xC9B994, 0xB79F6E} : Ink{0xFFDB8A, kChosen, 1, 0, 0, 1, 1};
  if (!item.choices.empty()) {
    const Face face = LabelFace(17.5f);
    const float gap = Px(26);
    float total = -gap;
    for (const menu::Choice& c : item.choices) total += Width(face, Capitals(c.name)) + gap;
    if (at >= 0 && item.choices.size() <= 4 && total <= x1 - x0) {
      float x = x0;
      for (size_t i = 0; i < item.choices.size(); ++i) {
        const std::string name = Capitals(item.choices[i].name);
        const float w = Width(face, name);
        const bool set = static_cast<int>(i) == at;
        if (set) chosen(x, w);
        Text(face, x, y, name, set ? lit : Ink{plain, plain, blocked ? 0.75f : 0.92f, 0, 0, 1, 1});
        if (!blocked && Clicked(ImVec2(x - gap * 0.5f, row.y), ImVec2(x + w + gap * 0.5f, row.y + row.height))) Change(item, item.choices[i].value);
        x += w + gap;
      }
      return;
    }
    const float size = Px(13), left = x0 + size * 0.5f, right = x1 - size * 0.5f, middle = (x0 + x1) * 0.5f;
    for (const bool to : {false, true}) {
      const float x = to ? right : left;
      const bool more = menu::Step(item, value, to ? 1 : -1) != value && !blocked;
      DrawArrow(ImVec2(x, y), size, to, more ? focused ? Rgb(kChosen) : Rgb(kWhite, 0.8f) : Rgb(kGrey, 0.35f));
      if (more && Clicked(ImVec2(x - size * 1.4f, row.y), ImVec2(x + size * 1.4f, row.y + row.height))) Change(item, menu::Step(item, value, to ? 1 : -1));
    }
    const std::string name = Capitals(menu::Shown(item, value));
    const float room = x1 - x0 - size * 3.4f;
    chosen(middle - std::min(room, Width(face, name)) * 0.5f, std::min(room, Width(face, name)));
    Text(face, middle, y, name, lit, 0.5f, room);
    return;
  }
  const float number = Px(84), b0 = x0, b1 = x1 - number;
  DrawBlocks(b0, y - Px(13), b1, y + Px(12), (value - item.min) / (item.max - item.min), blocked);
  Text(TextFace(19), x1, y, menu::Shown(item, value), Plain(plain), 1, number - Px(6));
  if (!blocked && Clicked(ImVec2(b0 - Px(6), row.y), ImVec2(b1 + Px(6), row.y + row.height))) g_drag = &item;
  if (g_drag == &item) {
    const float part = std::clamp((ImGui::GetIO().MousePos.x - b0) / (b1 - b0), 0.f, 1.f);
    Change(item, std::clamp(item.min + std::round(part * (item.max - item.min) / item.step) * item.step, item.min, item.max));
  }
}

void DrawRowOf(const Layout& l, const Row& row, bool focused) {
  const float y = row.y + row.height * 0.5f;
  if (row.kind == RowKind::kLine) {
    Paragraph(NoteFace(), l.label, row.y + Px(2), l.right - l.label, row.text, Plain(row.alert ? kAlert : kSilver));
    return;
  }
  if (row.kind == RowKind::kHeading) {
    if (row.text.empty()) return;
    const Face face = {g_canvas.title, std::round(Px(21)), 1.04f, 0};
    const float base = row.y + row.height - Px(13), w = Text(face, l.label - Px(4), base, row.text, {0xFFFFFF, 0xB9D2D4, 1, 0, 0, 1, 1});
    Fade(l.label + w + Px(10), base, l.right, base + std::max(1.f, std::round(Px(1))), Rgb(kWhite, 0.55f), Rgb(kWhite, 0));
    return;
  }
  const bool blocked = row.item && Blocked(*row.item);
  const float x0 = l.bow.At(y) + Px(1), x1 = l.x1 - (l.position == 2 ? 0 : Px(8));
  DrawRow(x0, row.y, x1, row.y + row.height, focused ? 1.15f : 1);
  float room = l.value - l.label - Px(14);
  if (focused) {
    const float end = l.label + Width(RowFace(), Capitals(row.text)) + Px(80);
    DrawFocus(x0, row.y, std::min(end, l.value - Px(4)), row.y + row.height, blocked ? 0.45f : 0.94f);
  }

  // "next start" behind the name; orange once it is waiting for it.
  if (row.item) {
    const bool due = Due(*row.item);
    if (const char* tag = due ? "restart" : menu::Tag(row.item->applies)) {
      const Face face = TextFace(14.5f);
      const float w = Width(face, tag);
      Text(face, l.value - Px(14), y + Px(1), tag, {due ? kAlert : kSilver, due ? kAlert : kSilver, due || focused ? 1 : 0.8f, 0, 0, 1, 1}, 1);
      room -= w + Px(8);
    }
  }
  const float edge = std::max(1.f, std::round(Px(1.8f)));
  const Ink ink = focused ? blocked ? Ink{0x5E6668, 0x5E6668} : Ink{kGold, kFire, 1, kWhite, edge, 0.95f}
                          : Ink{blocked ? kGrey : kWhite, blocked ? kGrey : 0xE3EDED, 1, 0, 0, 1, 1};
  Text(RowFace(), l.label, y, Capitals(row.text), ink, 0, room);

  if (row.item) return DrawValue(l, row, focused, blocked);
  if (row.kind == RowKind::kInfo) {
    const menu::Challenge& c = menu::Challenges()[row.info];
    const Face face = TextFace(18);
    const float state = Width(face, "Not yet") + Px(14);
    Text(face, l.value, y, c.battle, Plain(c.won ? kSilver : kWhite), 0, l.right - state - l.value);
    Text(face, l.right, y, c.state, Plain(c.won ? kChosen : c.state == "Not yet" ? kGrey : kWhite), 1);
    return;
  }
  if (row.kind == RowKind::kFold) {
    int n = 0;
    for (const Item& item : menu::Items()) n += item.advanced && static_cast<int>(item.page) == g_page;
    Text(TextFace(18), l.value, y, g_unfolded ? "Hide" : std::to_string(n) + " more settings", Plain(kWhite));
  } else {
    const bool ask = g_ask && focused;
    const char* text = row.kind == RowKind::kRestart ? ask ? "Press again to restart" : "To use the change now"
                                                     : ask ? "Press again to reset this page" : "The whole page";
    Text(TextFace(18), l.value, y, text, Plain(ask ? kAlert : kWhite), 0, l.right - l.value);
  }
  if (Clicked(ImVec2(x0, row.y), ImVec2(x1, row.y + row.height))) {
    if (!focused) g_focus = row.AsFocus(), g_ask = false;  // a question of another row is not answered by this
    PressConfirm(row.AsFocus());
  }
}

// ---- the panel with the explanation -------------------------------------------------------------------------------------------
struct HelpText {
  std::string name, body, note, foot;
  bool alert = false;
};
HelpText HelpOf(const Focus& f) {
  const std::string page = menu::kPageNames[g_page];
  if (f.kind == RowKind::kFold) return {"Advanced", "Settings that are right as they are for nearly everybody. Change them only to solve a problem."};
  if (f.kind == RowKind::kDefault)
    return {"Default", "Sets everything on the page " + page + " back to the values the overhaul comes with, the grey and the advanced settings too. "
            "It asks once more before it does.\nA single setting: the button for Default at the bottom of this menu."};
  if (f.kind == RowKind::kRestart)
    return {"Restart the game", "Closes the game and starts it again, so that what waits for a restart counts. It asks once more before it does.",
            "A battle that is running is lost, and so is everything since you last saved.", "", true};
  if (f.kind == RowKind::kInfo) {
    const auto& all = menu::Challenges();
    if (static_cast<size_t>(f.info) >= all.size()) return {};
    const menu::Challenge& c = all[f.info];
    return {c.name, c.help, c.note, c.foot};
  }
  if (!f.item) return {};
  const Item& item = *f.item;
  const DW6OV_Settings& s = config::Get();
  HelpText h = {item.label, item.help};
  if (const char* why = Blocked(item)) {
    h.note = why, h.alert = true;
  } else if (item.note) {
    const menu::Note note = item.note(s);
    h.note = note.text, h.alert = note.alert;
  }
  h.foot = "Default: " + menu::Shown(item, menu::Default(item)) + ".  " + menu::When(item.applies);
  return h;
}

Face BodyFace() { return TextFace(18.5f); }
float HelpHeight(const HelpText& h, const Layout& l) {
  const float width = l.right - l.label;
  float y = Px(44) + Paragraph(BodyFace(), 0, 0, width, h.body, {}, false) + Px(12);
  if (!h.note.empty()) y += Paragraph(BodyFace(), 0, 0, width, h.note, {}, false) + Px(3);
  if (!h.foot.empty()) y += LineHeight(TextFace(16)) + Px(5);
  return y;
}
// The same for the whole page, so that the rows stay where they are.
float HelpRoom(const std::vector<Row>& rows, const Layout& l) {
  float most = 0;
  for (const Row& r : rows)
    if (r.CanFocus()) most = std::max(most, HelpHeight(HelpOf(r.AsFocus()), l));
  return std::round(most);
}

void DrawHelp(const Layout& l, float top, float bottom) {
  const HelpText h = HelpOf(g_focus);
  const float x0 = l.bow.At((top + bottom) * 0.5f) + Px(6), width = l.right - l.label;
  DrawPaper(x0, top, l.x1 - (l.position == 2 ? 0 : Px(8)), bottom);
  Text({g_canvas.label, std::round(Px(19)), 1.05f}, l.label, top + Px(23), h.name, {kIndigo, 0x4E5296}, 0, width);
  float y = top + Px(37);
  y += Paragraph(BodyFace(), l.label, y, width, h.body, Plain(kPaperText));
  if (!h.note.empty()) Paragraph(BodyFace(), l.label, y + Px(3), width, h.note, Plain(h.alert ? kPaperAlert : kIndigo));
  if (!h.foot.empty()) Text(TextFace(16), l.label, bottom - Px(19), h.foot, Plain(0x4D5068), 0, width);
}

void DrawFooter(const Layout& l) {
  const float y = l.y1 - Px(l.position == 0 ? 48.f : 30.f), h = Px(36), x0 = l.bow.At(y) + Px(20), x1 = l.x1 - (l.position == 2 ? 0 : Px(8));
  const float mid = (x0 + x1) * 0.5f, hair = std::max(1.f, std::round(Px(1)));
  for (const bool right : {false, true}) {
    const float a = right ? mid : x0, b = right ? x1 : mid;
    const auto side = [&](float t, float u, uint32_t rgb, float alpha) {
      Fade(a, t, b, u, Rgb(rgb, right ? alpha : 0), Rgb(rgb, right ? 0 : alpha));
    };
    side(y - h * 0.5f, y + h * 0.5f, kTeal, 0.55f);
    for (float line = y - h * 0.5f + Px(3); line < y + h * 0.5f; line += std::max(2.f, std::round(Px(3)))) side(line, line + hair, kTealDark, 0.4f);
    side(y - h * 0.5f, y - h * 0.5f + hair, kWhite, 0.8f), side(y + h * 0.5f - hair, y + h * 0.5f, kWhite, 0.8f);
  }
  struct Hint {
    Button button;
    const char* text;
  };
  std::vector<Hint> hints = {{Button::kUpDown, "Select"}};
  if (g_focus.item) hints.push_back({Button::kLeftRight, "Change"}), hints.push_back({Button::kReset, "Default"});
  else if (g_focus.kind != RowKind::kInfo) hints.push_back({Button::kConfirm, g_focus.kind == RowKind::kFold ? g_unfolded ? "Hide" : "Show" : g_focus.kind == RowKind::kRestart ? "Restart" : "Reset page"});
  hints.push_back({Button::kBack, "Back"});
  const Face face = TextFace(20);
  const float size = Px(26), in = Px(6), gap = Px(22);
  float total = -gap;
  for (const Hint& hint : hints) total += DrawButton(hint.button, 0, 0, size, false) + in + Width(face, hint.text) + gap;
  float x = std::min(l.right - total, l.label + (l.right - l.label - total) * (l.position == 0 ? 1.f : 0.5f));
  for (const Hint& hint : hints) {
    const float from = x;
    x += DrawButton(hint.button, x, y, size) + in;
    x += Text(face, x, y, hint.text, {kWhite, kWhite, 1, 0, 0, 1, 1});
    if (Clicked(ImVec2(from, y - h * 0.5f), ImVec2(x, y + h * 0.5f))) {
      if (hint.button == Button::kBack) SetOpen(false);
      if (hint.button == Button::kReset && !Blocked(*g_focus.item)) Change(*g_focus.item, menu::Default(*g_focus.item));
      if (hint.button == Button::kConfirm) PressConfirm(g_focus);
    }
    x += gap;
  }
}

void DrawMenu() {
  const DW6OV_Settings& s = config::Get();
  const ImGuiIO& io = ImGui::GetIO();
  if (g_just_opened) g_open_time = ImGui::GetTime(), g_follow = true, g_just_opened = false;
  g_canvas.dl = ImGui::GetBackgroundDrawList();
  g_canvas.scale = g_scale;
  g_canvas.alpha = s.menu_position ? 1 : std::clamp(static_cast<float>((ImGui::GetTime() - g_open_time) / kSlideTime), 0.f, 1.f);

  if (PressedOnce({ImGuiKey_PageUp})) --g_page_turn;
  if (PressedOnce({ImGuiKey_PageDown})) ++g_page_turn;
  if (g_page_turn) TurnPage(g_page + std::exchange(g_page_turn, 0));

  // The keys first, on the rows as they were seen, then the rows as they are after that.
  Layout l = Place(io.DisplaySize, s);
  const auto page = [] { return static_cast<menu::Page>(g_page); };
  std::vector<Row> rows = RowsOf(page(), l, s);
  if (IndexOf(rows, g_focus) < 0) g_focus = rows[FirstRow(rows)].AsFocus(), g_follow = true;
  Keys(rows);
  const uint32_t position = l.position;
  l = Place(io.DisplaySize, s);
  if (l.position != position) g_follow = true;  // another side: other heights
  rows = RowsOf(page(), l, s);
  int focus = IndexOf(rows, g_focus);
  if (focus < 0) focus = FirstRow(rows), g_focus = rows[focus].AsFocus();
  if (!ImGui::IsMouseDown(ImGuiMouseButton_Left)) g_drag = nullptr;
  if (io.MouseWheel != 0 && g_mouse_used) g_top = static_cast<size_t>(std::max(0.f, static_cast<float>(g_top) - io.MouseWheel * 2));

  const float footer = l.y1 - Px(l.position == 0 ? 76.f : 58.f), help = footer - HelpRoom(rows, l);
  const float top = l.line + Px(58), bottom = help - Px(16);
  const size_t was = g_top;
  const bool more = Scroll(rows, focus, top, bottom);
  if (g_top != was && !rows[focus].shown) g_follow = false;

  // The mouse takes the focus with it, but only while it moves.
  if ((io.MouseDelta.x != 0 || io.MouseDelta.y != 0) && !g_drag)
    for (const Row& r : rows)
      if (r.shown && r.CanFocus() && Inside(ImVec2(l.x0, r.y), ImVec2(l.x1, r.y + r.height)) && !(r.AsFocus() == g_focus))
        g_focus = r.AsFocus(), g_ask = false;

  DrawBehind(l);
  DrawTitle(l.x0 + Px(l.position == 2 ? 6.f : 14.f), l.line, l.x1, menu::kPageNames[g_page], "DW6 Overhaul");
  for (const Row& r : rows)
    if (r.shown && !(r.AsFocus() == g_focus)) DrawRowOf(l, r, false);
  DrawBow(l.bow);
  for (const Row& r : rows)
    if (r.shown && r.CanFocus() && r.AsFocus() == g_focus) DrawRowOf(l, r, true), DrawBead(l.bow, r.y + r.height * 0.5f);
  // More rows above or below.
  const float pulse = 0.65f + 0.35f * std::sin(static_cast<float>(ImGui::GetTime()) * 4), mid = (l.label + l.right) * 0.5f, a = Px(7);
  const auto hint = [&](float y, float to) {
    g_canvas.dl->AddTriangleFilled(ImVec2(mid - a * 1.6f, y), ImVec2(mid, y + to * a), ImVec2(mid + a * 1.6f, y), Rgb(kChosen, pulse));
  };
  if (g_top > 0) hint(top - Px(1), -1);
  if (more) hint(bottom + Px(4), 1);
  DrawHelp(l, help, footer);
  DrawPages(l);
  DrawFooter(l);
  SaveChanges(false);
}

// The banner at the start: slides in at the top left, stays for 8 seconds and fades. Opening the menu ends it.
// Returns where it ends, 0 when there is none.
float DrawBanner() {
  const double now = ImGui::GetTime();
  if (g_banner_from == kBannerNext) g_banner_from = now;
  const float t = static_cast<float>(now - g_banner_from);
  if (g_banner_from == kNoBanner || g_open || t > 8.5f) {
    g_banner_from = kNoBanner;
    return 0;
  }
  g_canvas.dl = ImGui::GetForegroundDrawList();
  g_canvas.scale = g_scale;
  g_canvas.alpha = std::clamp((8.5f - t) * 2, 0.f, 1.f);
  const float in = 1 - std::clamp(t / 0.35f, 0.f, 1.f), width = Px(800);
  const float x = -width * in * in * in, y0 = Px(26), line = y0 + Px(88), y1 = y0 + Px(134);
  // Dark on the left, running out to the right, with the white hair lines and fine lines of the game's bands.
  const float half = x + width * 0.55f, hair = std::max(1.f, std::round(Px(1)));
  Fade(x, y0, half, y1, Rgb(0x1C4248, 0.92f), Rgb(0x2B6063, 0.80f));
  Fade(half, y0, x + width, y1, Rgb(0x2B6063, 0.80f), Rgb(0x2B6063, 0));
  Fade(x, line, half, y1, Rgb(kInk, 0.55f), Rgb(kInk, 0.45f));
  Fade(half, line, x + width, y1, Rgb(kInk, 0.45f), Rgb(kInk, 0));
  for (float y = y0 + Px(3); y < y1; y += std::max(2.f, std::round(Px(3)))) Fade(x, y, x + width, y + hair, Rgb(kTealDark, 0.40f), Rgb(kTealDark, 0));
  Fade(x, y0, x + width, y0 + hair, Rgb(kWhite, 0.85f), Rgb(kWhite, 0));
  Fade(x, y1 - hair, x + width, y1, Rgb(kWhite, 0.60f), Rgb(kWhite, 0));
  DrawTitle(x + Px(20), line, x + width - Px(40), "Dynasty Warriors 6", "Overhaul");
  Text(TextFace(19), x + Px(62), (line + y1) * 0.5f, "Click both sticks (L3 + R3) or press F10 to open the menu", {kWhite, kWhite, 1, 0, 0, 1, 1}, 0, width - Px(120));
  return y1;
}

void DrawToast(float below) {
  std::lock_guard lock(g_toast_mutex);
  if (g_toast.empty() || ImGui::GetTime() > g_toast_until) return;
  g_canvas.dl = ImGui::GetForegroundDrawList();
  g_canvas.scale = g_scale;
  g_canvas.alpha = std::clamp(static_cast<float>(g_toast_until - ImGui::GetTime()) * 2, 0.f, 1.f);
  const Face face = TextFace(20);
  float width = 0, height = 0;
  std::vector<std::string> lines(1);
  for (const char c : g_toast) c == '\n' ? (void)lines.emplace_back() : lines.back().push_back(c);
  for (const std::string& line : lines) width = std::max(width, Width(face, line)), height += LineHeight(face);
  // Beside the menu if it is open on the left.
  const float in = Px(20), x = g_open && config::Get().menu_position == 1 ? ImGui::GetIO().DisplaySize.x - width - in * 3 : in, y = below + Px(20);
  Fade(x - in, y, x + width * 0.7f, y + height + in, Rgb(kInk, 0.85f), Rgb(kInk, 0.8f));
  Fade(x + width * 0.7f, y, x + width + in * 2, y + height + in, Rgb(kInk, 0.8f), Rgb(kInk, 0));
  DrawRow(x - in, y, x + width + in * 2, y + height + in, 0.8f);
  float at = y + in * 0.5f;
  for (const std::string& line : lines) {
    Paragraph(face, x, at, 1e6f, line, {kWhite, kWhite, 1, 0, 0, 1, 1});
    at += LineHeight(face);
  }
}

// Input, the menu and the message in the corner for a back buffer of this size. False: nothing to draw.
bool BuildFrame(unsigned width, unsigned height, HWND hwnd) {
  // Scale the UI with the back buffer (1.0 at 1080p).
  const float scale = std::max(0.75f, height / 1080.0f);
  if (std::abs(scale - g_scale) > 0.01f) {
    g_scale = scale;
    ImGui::GetStyle().MouseCursorScale = scale;
  }
  RECT rc = {};
  if (GetClientRect(hwnd, &rc) && rc.right > 0 && rc.bottom > 0) {
    g_mouse_sx = static_cast<float>(width) / static_cast<float>(rc.right);
    g_mouse_sy = static_cast<float>(height) / static_cast<float>(rc.bottom);
  }
  PollPads();
  if (g_open && !g_mouse_used) {
    POINT pt;
    if (GetCursorPos(&pt) && (std::abs(pt.x - g_open_cursor.x) > 4 || std::abs(pt.y - g_open_cursor.y) > 4))
      g_mouse_used = true;
  }
  // Pause live battle under the menu (framerate.cpp skips the update; render runs on).
  game::SetMenuPause(g_open && config::Get().menu_pause && game::IsSupportedBuild() && game::InLiveBattle());

  ImGui_ImplDX9_NewFrame();
  ImGui_ImplWin32_NewFrame();
  ImGuiIO& io = ImGui::GetIO();
  io.DisplaySize = ImVec2(static_cast<float>(width), static_cast<float>(height));  // back buffer, not client
  // The backend's fallback reports the cursor in client pixels every frame: report it in back-buffer
  // pixels, and not at all until the mouse moves (no hover highlight under a cursor nobody uses).
  if (g_open && !g_mouse_used) {
    io.AddMousePosEvent(-FLT_MAX, -FLT_MAX);
  } else if (g_open) {
    POINT pt;
    if (GetForegroundWindow() == g_hwnd && GetCursorPos(&pt) && ScreenToClient(g_hwnd, &pt))
      io.AddMousePosEvent(pt.x * g_mouse_sx.load(), pt.y * g_mouse_sy.load());
  }
  ImGui::NewFrame();
  // Once per session, after the start-up banner: RivaTuner holds the game under 60 fps (Display page).
  static bool rtss_toast = false;
  double rtss_game_fps = 0;
  if (!rtss_toast && ImGui::GetTime() > 12.0 && pacing::RtssHoldsGameBelow60(nullptr, &rtss_game_fps)) {
    rtss_toast = true;
    Toast("RivaTuner (RTSS) is holding the game at %.1f fps, under its 60.\nFix: in RivaTuner add DW6_WIN.exe and "
          "set its Framerate limit to 0.\nMore in the overhaul menu, Display.",
          rtss_game_fps);
  }
  io.MouseDrawCursor = g_open.load() && g_mouse_used;
  if (g_open) DrawMenu();
  DrawToast(DrawBanner());
  ImGui::EndFrame();
  ImGui::Render();
  return ImGui::GetDrawData()->TotalVtxCount != 0;
}

}  // namespace

// Draws into the game's D3D9 back buffer just before the real Present. With
// the RenoDX add-on that is before its final encode: the add-on copies this
// buffer (gamma-encoded SDR, 1.0 = SDR white) to its D3D11 scRGB swap chain
// in the D3D9 present event, through swap_chain_proxy_pixel_shader (1.0 ->
// paper white). The menu therefore needs no HDR conversion of its own: it
// shows at paper white, exactly like the game's HUD.
void OnPresent(IDirect3DDevice9* dev, HWND hwnd) {
  if (!g_init) {
    if (!hwnd) return;
    Init(dev, hwnd);
  }
  IDirect3DSurface9* bb = nullptr;
  if (FAILED(dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb)) || !bb) return;
  D3DSURFACE_DESC d;
  bb->GetDesc(&d);
  static bool logged_path = false;
  if (!logged_path) {
    logged_path = true;
    if (gfx::HdrAddonLoaded())
      LOG("overlay: HDR add-on loaded: menu drawn into the D3D9 back buffer (%ux%u, format %d) before the add-on's "
          "scRGB encode, so it shows at paper white like the HUD (%s, paper white %.0f nits)",
          d.Width, d.Height, d.Format, config::Get().hdr_enabled ? "HDR on" : "HDR off: SDR", config::Get().hdr_paper_white_nits);
    else
      LOG("overlay: SDR: menu drawn into the D3D9 back buffer (%ux%u, format %d)", d.Width, d.Height, d.Format);
  }
  // Menu closed, no banner and no toast: nothing to draw, so no state block (a full capture and apply of the
  // device state) and no scene on every frame of play (framerate.md 9.3).
  if (!BuildFrame(d.Width, d.Height, hwnd ? hwnd : g_hwnd)) {
    bb->Release();
    return;
  }

  IDirect3DStateBlock9* sb = nullptr;
  if (FAILED(dev->CreateStateBlock(D3DSBT_ALL, &sb))) {
    bb->Release();
    return;
  }
  sb->Capture();
  // State blocks do not hold render targets: draw to the back buffer whatever
  // the game left bound, and put its targets back afterwards.
  IDirect3DSurface9 *old_rt = nullptr, *old_ds = nullptr;
  dev->GetRenderTarget(0, &old_rt);
  dev->GetDepthStencilSurface(&old_ds);
  dev->SetRenderTarget(0, bb);
  dev->SetDepthStencilSurface(nullptr);
  if (SUCCEEDED(dev->BeginScene())) {
    ImGui_ImplDX9_RenderDrawData(ImGui::GetDrawData());
    dev->EndScene();
  }
  if (old_rt) {
    dev->SetRenderTarget(0, old_rt);
    old_rt->Release();
  }
  dev->SetDepthStencilSurface(old_ds);
  if (old_ds) old_ds->Release();
  sb->Apply();  // after SetRenderTarget, which resets the viewport
  sb->Release();
  bb->Release();
}

void OnBeforeReset() {
  if (g_init) ImGui_ImplDX9_InvalidateDeviceObjects();
}

void OnAfterReset(IDirect3DDevice9*) {
  if (g_init) ImGui_ImplDX9_CreateDeviceObjects();
}

bool IsOpen() { return g_open; }

void SetOpen(bool open) {
  if (g_open == open) return;
  g_open = open;
  if (ImGui::GetCurrentContext()) {
    ImGuiIO& io = ImGui::GetIO();
    io.ClearInputKeys();  // no key stays down across open/close
    if (open) io.AddMousePosEvent(-FLT_MAX, -FLT_MAX);  // no stale hover until the mouse moves
  }
  g_ask = false, g_drag = nullptr, g_page_turn = 0;
  if (open) {
    g_just_opened = true;
    g_mouse_used = false;
    GetCursorPos(&g_open_cursor);
  } else {
    SaveChanges(true);
    g_block_until_release = true;  // the B / Start / L3+R3 / Esc that closed it stays with the menu
  }
  LOG("overlay: %s", open ? "opened" : "closed");
}

bool BlocksInput() { return g_open || g_external_open || g_block_until_release; }

void Toast(const char* fmt, ...) {
  char buf[1024];
  va_list ap;
  va_start(ap, fmt);
  std::vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  std::lock_guard lock(g_toast_mutex);
  g_toast = buf;
  // Time to read it: a second more for each line after the sixth.
  const auto lines = std::count(g_toast.begin(), g_toast.end(), '\n') + 1;
  g_toast_until = (ImGui::GetCurrentContext() ? ImGui::GetTime() : 0) + 8.0 + static_cast<double>(std::max<ptrdiff_t>(0, lines - 6));
}

}  // namespace dw6::overlay

extern "C" {

// Legacy (API v1): the add-on used to open ReShade's overlay when this
// reported Select+Start. The overhaul's own menu (L3+R3 / F10) replaced that,
// so it always reports no chord, also to add-on builds that still poll it.
__declspec(dllexport) int __cdecl DW6OV_PollMenuChord(void) { return 0; }

__declspec(dllexport) void __cdecl DW6OV_SetMenuOpen(int open) {
  using namespace dw6;
  const bool was = overlay::g_external_open.exchange(open != 0);
  if (was && !open) overlay::g_block_until_release = true;
  if (was != (open != 0)) LOG("reshade menu: %s", open ? "opened" : "closed");
}

}  // extern "C"
