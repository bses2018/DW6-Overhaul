#include "gfx/overlay.h"

#include <windows.h>

#include <imgui.h>
#include <imgui_internal.h>  // NavInitWindow, NavMoveRequestCancel, GetKeyData, CloseButton, ImGuiWindow
#include <imgui_impl_dx9.h>
#include <imgui_impl_win32.h>

#include <algorithm>
#include <atomic>
#include <cfloat>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/log.h"
#include "core/pacing.h"
#include "game/game.h"
#include "gfx/d3d9_hooks.h"
#include "gfx/prompt_glyphs.h"
#include "gfx/scene_msaa.h"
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

namespace prompts = gfx::prompts;

std::atomic<bool> g_open{false};
bool g_init = false;
HWND g_hwnd = nullptr;
WNDPROC g_orig_wndproc = nullptr;
float g_scale = 1.0f;
// Back buffer size / client size: mouse messages arrive in client pixels, the
// menu is laid out in back-buffer pixels (they differ when supersampling).
std::atomic<float> g_mouse_sx{1.0f}, g_mouse_sy{1.0f};
ImFont* g_title_font = nullptr;  // Georgia Bold Italic, titles only (null: the body font)

std::mutex g_toast_mutex;
std::string g_toast;
double g_toast_until = 0;

uint32_t g_prev_buttons = 0;
bool g_prev_f10 = false, g_prev_esc = false;

constexpr const char* kPages[] = {"Display", "Image Quality", "HDR", "Controls", "Gameplay", "Audio"};
constexpr int kPageCount = 6;

// Menu navigation state (game thread only).
bool g_just_opened = false;  // focus the window and its first item on the next menu frame
bool g_nav_init = false;     // move the focus into the page just switched to
bool g_back_closes = false;  // end of the last menu frame: no popup open, no item active
bool g_mouse_used = false;   // since opening; shows ImGui's cursor and mouse hover help
POINT g_open_cursor = {};
int g_tab = 0;               // selected page
int g_tab_next = 0;          // index of the next BeginTabItem this frame (centre window)
int g_tab_request = -1;      // page to select (LB/RB, PgUp/PgDn, side-bar page buttons)
int g_tab_force = -1;        // centre window after a layout change: draw no page until the tab bar shows this one
const char* g_help = nullptr;  // help text of the focused (or hovered) setting

// Layout ([Menu] menu_position: 0 centre window, 1 / 2 left / right side bar).
uint32_t g_layout = UINT32_MAX;  // the layout drawn last frame
bool g_side = false;             // this frame: side bar
double g_open_time = 0;          // the side bar slides in for kSlideTime after opening
bool g_scroll_reset = false;     // side bar: show the page from the top (opened, page switched)
bool g_focus_position = false;   // the layout just changed: focus "Menu position" again
float g_field_top = -1;          // side bar: top of the label above the widget being drawn
bool g_focus_valid = false;      // this frame: the focused setting's row, for the highlight band
ImRect g_focus_bb, g_focus_clip;

constexpr float kFontSize = 19.0f;  // at 1080p; scaled with the back buffer
constexpr double kSlideTime = 0.15;

// DW6's own menu colours, sampled from the PC UI textures (ui/option_e, camp_e, title_e .lzp).
constexpr uint32_t kGold = 0xFFF086;    // option screen: callout lines, highlight box
constexpr uint32_t kLine = 0x5A554A;    // option screen: dark callout lines
constexpr uint32_t kOlive = 0x393421;   // weapon cards: outer frame
constexpr uint32_t kBand = 0x2A2611;    // title screen: selection band (0x322D0F at 50 %), opaque here
constexpr uint32_t kBlue = 0x10507D;    // option screen: selected value cell (dark)
constexpr uint32_t kBlueHi = 0x0084FF;  // option screen: selected value cell
constexpr uint32_t kOrange = 0xFF9423;  // option screen: volume bars
constexpr uint32_t kInk = 0x100E0B;     // panels: the stock ones are black at 72 %, more opaque here over a live battle
constexpr uint32_t kFrame = 0x221E18;   // widget backgrounds

ImU32 Col(uint32_t rgb, int a = 255) { return IM_COL32((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255, a); }
ImVec4 V(uint32_t rgb, float a = 1.0f) {
  return ImVec4(((rgb >> 16) & 255) / 255.f, ((rgb >> 8) & 255) / 255.f, (rgb & 255) / 255.f, a);
}

LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {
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

// Sizes are authored for 1080p and scaled with the back buffer (2.0 at 4K).
// The look follows DW6's own menus: dark panels, pale gold lines, blue for the
// selected entry, orange meters, angular frames (the panel is drawn by
// DrawCentrePanel / DrawSidePanel; ImGui's window background stays transparent).
void ApplyStyle(float scale) {
  ImGuiStyle& s = ImGui::GetStyle();
  s = ImGuiStyle();
  ImGui::StyleColorsDark(&s);
  s.FontSizeBase = kFontSize;
  s.WindowRounding = s.ChildRounding = s.PopupRounding = s.TabRounding = 0;
  s.FrameRounding = s.GrabRounding = s.ScrollbarRounding = 2;
  s.WindowBorderSize = 0;
  s.PopupBorderSize = s.FrameBorderSize = s.TabBarBorderSize = 1;
  s.TabBarOverlineSize = 2;
  s.WindowPadding = ImVec2(18, 14);
  s.FramePadding = ImVec2(8, 5);
  s.ItemSpacing = ImVec2(10, 9);
  s.GrabMinSize = 14;
  s.ScaleAllSizes(scale);
  s.FontScaleMain = scale;
  ImVec4* c = s.Colors;
  c[ImGuiCol_Text] = V(0xF4EEDF);
  c[ImGuiCol_TextDisabled] = V(0xB3A98F);
  c[ImGuiCol_WindowBg] = V(kInk, 0.0f);  // the toast's SetNextWindowBgAlpha keeps this colour
  c[ImGuiCol_ChildBg] = V(0, 0.0f);
  c[ImGuiCol_PopupBg] = V(0x14110D, 0.98f);
  c[ImGuiCol_Border] = V(kLine, 0.95f);
  c[ImGuiCol_Separator] = c[ImGuiCol_SeparatorHovered] = c[ImGuiCol_SeparatorActive] = V(kLine);
  c[ImGuiCol_TitleBg] = c[ImGuiCol_TitleBgActive] = c[ImGuiCol_TitleBgCollapsed] = V(0, 0.0f);
  c[ImGuiCol_FrameBg] = V(kFrame);
  c[ImGuiCol_FrameBgHovered] = V(0x2E2920);
  c[ImGuiCol_FrameBgActive] = V(0x3A3324);
  c[ImGuiCol_SliderGrab] = V(kOrange);
  c[ImGuiCol_SliderGrabActive] = V(0xFFB766);
  c[ImGuiCol_CheckMark] = V(kGold);
  c[ImGuiCol_Button] = V(kFrame);
  c[ImGuiCol_ButtonHovered] = c[ImGuiCol_HeaderHovered] = c[ImGuiCol_TabHovered] = V(kBlueHi, 0.55f);
  c[ImGuiCol_ButtonActive] = c[ImGuiCol_HeaderActive] = V(kBlueHi, 0.8f);
  c[ImGuiCol_Header] = V(kBlue);
  c[ImGuiCol_Tab] = c[ImGuiCol_TabDimmed] = V(kFrame);
  c[ImGuiCol_TabSelected] = c[ImGuiCol_TabDimmedSelected] = V(kBlue);
  c[ImGuiCol_TabSelectedOverline] = V(kGold);
  c[ImGuiCol_TabDimmedSelectedOverline] = V(kGold, 0.5f);
  c[ImGuiCol_ScrollbarBg] = V(0, 0.25f);
  c[ImGuiCol_ScrollbarGrab] = V(kLine);
  c[ImGuiCol_ScrollbarGrabHovered] = V(0x7A7363);
  c[ImGuiCol_ScrollbarGrabActive] = V(kGold, 0.8f);
  c[ImGuiCol_ResizeGrip] = c[ImGuiCol_ResizeGripHovered] = c[ImGuiCol_ResizeGripActive] = V(0, 0.0f);
  c[ImGuiCol_TextSelectedBg] = V(kBlueHi, 0.4f);
  c[ImGuiCol_NavCursor] = V(kGold);
}

bool HdrAddonLoaded();

ImFont* LoadFont(ImGuiIO& io, const std::wstring& wpath) {
  char path[MAX_PATH * 3] = {};
  if (GetFileAttributesW(wpath.c_str()) == INVALID_FILE_ATTRIBUTES ||
      WideCharToMultiByte(CP_UTF8, 0, wpath.c_str(), -1, path, sizeof(path), nullptr, nullptr) <= 0)
    return nullptr;
  return io.Fonts->AddFontFromFileTTF(path, kFontSize);
}

void Init(IDirect3DDevice9* dev, HWND hwnd) {
  IMGUI_CHECKVERSION();
  ImGui::CreateContext();
  ImGuiIO& io = ImGui::GetIO();
  io.IniFilename = nullptr;  // settings live in dw6overhaul.ini
  io.ConfigFlags |= ImGuiConfigFlags_NavEnableKeyboard | ImGuiConfigFlags_NavEnableGamepad |
                    ImGuiConfigFlags_NoMouseCursorChange;  // the game owns the OS cursor; ImGui draws its own
  io.BackendFlags |= ImGuiBackendFlags_HasGamepad;
  // Segoe UI stays sharp when scaled to 4K; ImGui's built-in bitmap font does not.
  // Georgia Bold Italic is the Windows face closest to DW6's menu titles (bold,
  // italic, flared serif capitals); both ship with Windows.
  wchar_t windir[MAX_PATH] = {};
  GetWindowsDirectoryW(windir, MAX_PATH);
  const std::wstring fonts = std::wstring(windir) + L"\\Fonts\\";
  ImFont* font = LoadFont(io, fonts + L"segoeui.ttf");  // the first font added is the default
  if (!font) io.Fonts->AddFontDefault();
  g_title_font = LoadFont(io, fonts + L"georgiaz.ttf");
  ApplyStyle(g_scale);
  ImGui_ImplWin32_Init(hwnd);
  ImGui_ImplDX9_Init(dev);
  g_hwnd = hwnd;
  g_orig_wndproc = reinterpret_cast<WNDPROC>(SetWindowLongPtrA(hwnd, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(&WndProc)));
  g_init = true;
  LOG("overlay: initialised on hwnd %p (font: %s, titles: %s)", hwnd, font ? "Segoe UI" : "ImGui default",
      g_title_font ? "Georgia Bold Italic" : "body font");
  Toast("DW6 Overhaul  -  L3+R3 (click both sticks) or F10: open the overhaul menu");
}

bool KeyDown(int vk) { return GetForegroundWindow() == g_hwnd && (GetAsyncKeyState(vk) & 0x8000) != 0; }

// Toggles (L3+R3, F10), closing (Start, B/Esc at the top level) and LB/RB page
// switching; while the menu is open, the pads drive ImGui's gamepad navigation.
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
  if (chord || f10_pressed || (pressed & gamepad::kStart) ||
      ((pressed & gamepad::kB) && g_back_closes) || (esc_pressed && g_back_closes)) {
    SetOpen(false);
    return;
  }
  if (g_back_closes) {  // not under an open list or an active slider
    if (pressed & gamepad::kLB) g_tab_request = (g_tab + kPageCount - 1) % kPageCount;
    if (pressed & gamepad::kRB) g_tab_request = (g_tab + 1) % kPageCount;
  }

  // Only what the menu uses: X / Y / L1 / R1 are ImGui's windowing, text-input
  // and slider-speed keys, which would only get in the way on a pad.
  ImGuiIO& io = ImGui::GetIO();
  auto key = [&](ImGuiKey k, uint32_t bit) { io.AddKeyEvent(k, (buttons & bit) != 0); };
  key(ImGuiKey_GamepadDpadUp, gamepad::kUp);
  key(ImGuiKey_GamepadDpadDown, gamepad::kDown);
  key(ImGuiKey_GamepadDpadLeft, gamepad::kLeft);
  key(ImGuiKey_GamepadDpadRight, gamepad::kRight);
  key(ImGuiKey_GamepadFaceDown, gamepad::kA);   // activate (South: A / Cross / Nintendo B)
  key(ImGuiKey_GamepadFaceRight, gamepad::kB);  // cancel / back (East: B / Circle / Nintendo A)
  io.AddKeyAnalogEvent(ImGuiKey_GamepadLStickUp, ly < -0.3f, std::max(0.f, -ly));
  io.AddKeyAnalogEvent(ImGuiKey_GamepadLStickDown, ly > 0.3f, std::max(0.f, ly));
  io.AddKeyAnalogEvent(ImGuiKey_GamepadLStickLeft, lx < -0.3f, std::max(0.f, -lx));
  io.AddKeyAnalogEvent(ImGuiKey_GamepadLStickRight, lx > 0.3f, std::max(0.f, lx));
}

// ---- help line --------------------------------------------------------------
// Every setting has one: what it does, what each choice means, the cost, when
// it applies. Shown under the page for the focused (or hovered) setting; the
// add-on's tooltips (src/hdr/addon.cpp) carry the same text.
struct Help {
  const char* key;
  const char* text;
};
const Help kHelp[] = {
    // Display
    {"window_mode", "Exclusive fullscreen: the classic mode. Borderless window: fills the screen with instant "
                    "Alt+Tab (recommended; same look and speed). Windowed: a movable window. With the HDR add-on "
                    "the game always runs borderless. Applies on the next resolution change or restart."},
    {"fast_loading", "Shorter loading. The game's loader pauses after every 1 MB it reads (up to 50 ms each, "
                     "meant for the slow DVD drives of 2008); On skips that pause. Off: as shipped. Applies at "
                     "once, from the next thing the game loads."},
    {"fast_buffer_locks", "Smoother frames. Each frame the game refills a few small vertex buffers (batched sprites, "
                          "particles and effects) and waits for the graphics card to finish with them first, up to "
                          "about 4 ms a frame. On: it writes to the part the card is not using and goes on at once. "
                          "Off: as shipped. Applies at once."},
    {"unpin_main_thread", "Fewer random stutters on busy PCs. The game ties its main thread to your first CPU core "
                          "every frame, so when another program or a driver is busy on that core the game waits for "
                          "it. On: Windows may run the game on any core. Off: as shipped. Applies at once."},
    {"vsync", "On: no tearing; the display paces the frames (adds a little input lag). Off: the lowest lag; pair it "
              "with the frame rate limit, or with G-Sync / FreeSync. Applies on the next resolution change or "
              "restart."},
    {"high_refresh", "Battles above 60 fps. 60 fps: the game as shipped. The other choices keep the game's speed and "
                     "rules exactly as they are (60 steps a second) and draw in-between frames, so the camera, "
                     "officers, horses and soldiers move at your display's rate. Match the display: just under its "
                     "refresh rate (for G-Sync / FreeSync), or exactly at it with V-Sync on. Costs: more CPU and "
                     "GPU, about one frame (17 ms) more input delay, and effects, cloth and the HUD still animate "
                     "at 60. Menus, the preparation and pause screens and movies stay at 60 fps. Switching it on "
                     "needs a game restart; the rate, and switching it off, apply at once."},
    {"fps_limit", "An extra frame rate cap on top of the game's own. Unlimited (recommended): DW6 keeps its built-in "
                  "60 fps pacing, so the game runs at the right speed. DW6 advances its simulation once per frame, "
                  "so a cap below 60 slows the whole game down, and a cap above 60 changes nothing. For more than "
                  "60 fps in battle use High frame rate above; while that runs, this cap is ignored. Applies at "
                  "once."},
    {"fov_scale", "Camera field of view. x1.00 = as shipped. Higher shows more of the battlefield around your "
                  "officer (the edges stretch more, and a little more is drawn); lower zooms in. Ultrawide and "
                  "16:10 screens already get their extra width at x1.00. Applies at once."},
    {"hud_mode", "For screens that are not 16:9 (21:9, 32:9, 16:10, Steam Deck). 16:9, centred: the HUD and the "
                 "game's menus keep their designed shape in the middle (recommended). Stretch to fill: they cover "
                 "the whole screen, distorted. Movies always stay 16:9. Applies at once."},
    // Image quality
    {"anisotropy", "Keeps ground, wall and road textures sharp when seen at an angle. Game default: blurry, as "
                   "shipped. 2x to 16x: sharper; 16x is recommended and practically free on any modern GPU. "
                   "Applies at once."},
    {"bloom_strength", "The soft glow around bright areas, sunlight and the Musou star flash. x1.00 = as shipped, "
                       "0 = off, up to 2 = stronger. Needs the RenoDX add-on and the game's Options > Graphics > "
                       "LIGHTING on. Applies at once."},
    {"bloom_threshold", "How bright a pixel must be before it glows. +0.00 = as shipped (much of the scene glows). "
                        "+0.30 to +0.50 keeps the glow on highlights only, for a clearer picture. Needs the RenoDX "
                        "add-on. Applies at once."},
    {"renbu_aura", "The smoky glow around your officer at Renbu rank 1-3. Off: no glow. Stock: the original "
                   "texture. Enhanced: the same smoke rebuilt at 4x resolution (mods\\renbu_aura). Off and Stock "
                   "apply at once; Enhanced, if it was not on when the game started, from the next battle."},
    {"musou_glow", "The blue glow around your officer while the Musou gauge is full. Stock: as shipped. Off: no "
                   "glow; the gauge and its sound stay. Useful with the enraged aura or for screenshots. Applies "
                   "at once."},
    {"tome_aura", "Your officer shows an enraged officer's aura while a Tome special attack is active (looks only: "
                  "no stat change). Level 3: Lu Bu's at Hu Lao Gate. Level 2: Xiahou Yuan's at Tong Gate. Always "
                  "on: for the whole battle, not only during Tome attacks. Off: as shipped. Applies at once."},
    {"draw_distance", "How far buildings and stage objects are drawn, and when they switch to low-detail models. "
                      "Stock: as shipped (visible pop-in). High: every distance doubled. Ultra: buildings to the "
                      "horizon (the most CPU and GPU). Applies from the next battle."},
    {"crowd_detail", "When soldiers and officers switch to low-detail models. Stock: everyone drops detail once "
                     "more than 20 are on screen. High: full models further out. Ultra: furthest (recommended), "
                     "costs the most CPU in big fights. Applies from the next battle."},
    {"fog_scale", "Pushes the distance haze back so far scenery stays visible. x1.00 = as shipped; x2.00 matches "
                  "the Ultra draw distance; higher thins it further. Pair it with High or Ultra draw distance or "
                  "pop-in shows. Applies from the next battle."},
    {"movie_filter", "How the pre-rendered cutscenes (made at a low resolution) are scaled to your screen. "
                     "Bilinear: as shipped, soft. FSR 1: AMD's edge-aware upscale with sharpening, cleaner edges "
                     "(recommended). Applies at once."},
    {"movie_sharpness", "Sharpening on the FSR 1 movies. 0 = none; a low value is a good balance; 1 = strongest, "
                        "which also sharpens the movies' compression noise. Applies at once."},
    {"post_aa", "Smooths jagged edges on the 3D scene only; the HUD and text stay sharp. Off: as shipped. FXAA: "
                "the cheapest, slightly blurs textures. SMAA: cleaner edges and sharper textures (recommended), "
                "still cheap. Works with HDR. Applies at once."},
    {"scene_msaa", "True multisampling of the 3D battle view: steadier edges on characters, weapons and buildings, "
                   "with less crawling in motion than FXAA or SMAA. It smooths outlines, not leaves, hair strands "
                   "or shimmer inside textures, so keep Anti-aliasing above on SMAA as well. Costs graphics card "
                   "time and video memory: at 4K with HDR about 0.2 GB for 2x, 0.4 GB for 4x and 0.8 GB for 8x; "
                   "try 4x first. HUD and menus are not touched. Off: as shipped. Applies at once."},
    {"shadow_stable", "Stops battle shadows crawling and shimmering when the camera moves (a fixed, steadier "
                      "shadow projection). Near shadows can look a little softer: pair it with 4096 or 8192 "
                      "shadow resolution. Off: the original shadows. Applies at once."},
    {"shadow_scale", "Resolution of the battle shadow map. 1024: as shipped (blocky edges). 2048 and 4096: sharper "
                     "shadows. 8192: the sharpest, uses the most video memory. Applies from the next game start."},
    // HDR
    {"hdr_enabled", "HDR output through the RenoDX add-on: brighter highlights and richer colour on an HDR "
                    "display. Needs Windows HDR on for this display (Settings > System > Display > Use HDR). Off: "
                    "the normal SDR picture. Applies at once."},
    {"hdr_peak_nits", "Your display's peak brightness, so highlights are neither clipped nor dimmed. Use the "
                      "Windows HDR Calibration app's value or your display's HDR rating (DisplayHDR 1000 = 1000 "
                      "nits). Applies at once."},
    {"hdr_paper_white_nits", "Overall brightness of the scene, the HUD and this menu in HDR. 203 nits is the "
                             "reference for a dim room; raise it in a bright room. Applies at once."},
    {"hdr_highlight_strength", "How far sunlit surfaces that the original game clipped to white may rise above "
                               "paper white. 0 = clipped exactly like SDR; higher = more HDR punch on highlights. "
                               "Applies at once."},
    // Controls
    {"prompt_style", "The button icons in the game's prompts and in this menu. Automatic: follows the controller "
                     "or keyboard you used last (recommended). Xbox, PlayStation, Nintendo Switch (B/A, Y/X, "
                     "ZL/ZR) or Keyboard: always that set. Applies at once."},
    {"console_layout", "Battle buttons. Console: A/Cross jumps and B/Circle is Musou, as on PS2 and Xbox 360. PC "
                       "original: the other way round, as the PC release shipped. Menus confirm with A/Cross "
                       "either way. Applies at once."},
    {"stick_deadzone", "Ignores small stick movement around the centre. Raise it if your officer walks or the "
                       "camera turns on its own; lower it for finer control. Applies at once."},
    {"menu_position", "Where this menu appears. Right or Left side bar: docked to that edge at full height, the "
                      "battle stays visible beside it. Centre: a window in the middle. With the HUD kept 16:9 on a "
                      "wider screen, the bar docks to the edge of the 16:9 area. Applies at once."},
    {"menu_pause", "Freezes the battle while this menu is open (the picture keeps being drawn), so settings can be "
                   "changed mid-fight. Menus, movies and loading screens are never paused. New and not yet tested "
                   "with the HDR add-on: switch it off again if anything looks wrong."},
    // Gameplay, audio
    {"renbu_mode", "Off: Renbu builds up with hits, decays over time and drops when you are hit, as shipped. "
                   "On: your Renbu rank stays at the highest rank your officer has unlocked, from the start of "
                   "each battle (no build-up, no decay, no loss). AI officers are unchanged. Applies at once."},
    {"voice_language", "Character voices. English: as shipped. Japanese: the original Japanese cast, in the dialogue "
                       "and in the battle shouts and grunts; needs the Japanese voice files in "
                       "mods\\sound\\voice_jp\\ and mods\\sound\\se_jp\\ (English is used without them). "
                       "Subtitles, and sounds your Japanese copy does not have, stay English. Applies the next time "
                       "the game starts."},
    // Gameplay, guest characters
    {"menghuo", "Meng Huo as a playable officer in the Other list. Needs his files: install them in the overhaul "
                "installer, Mods tab. Off: he is gone from the lists, and his progress is kept. Applies the next "
                "time the game starts."},
    {"menghuo_level50", "Meng Huo is level 50 with all 49 skills, which also opens his second outfit. What he has "
                        "earned himself is kept: switch this off and it is back. Experience he gains while this is on "
                        "does not count. Other officers are not changed. Applies the next time the game starts."},
    {"menghuo_unlock_in_battle", "Off: Meng Huo can be chosen right away. On: you unlock him in Musou mode, in the "
                                 "Battle of Han Zhong on the Shu side, with the target \"Take West Fort and Northeast "
                                 "Fort in 15 min.\" Once you have him he stays unlocked. Applies the next time the "
                                 "game starts."},
};

// Tall enough for the longest help text at this width (the help box never
// scrolls and must not change height from one setting to the next).
float HelpHeight(float wrap) {
  float h = ImGui::GetTextLineHeightWithSpacing() * 3.f;
  for (const Help& x : kHelp)
    h = std::max(h, ImGui::CalcTextSize(x.text, nullptr, false, wrap).y + ImGui::GetStyle().ItemSpacing.y * 0.5f);
  return h;
}

// After a widget: remember its help if it is the one being looked at, and its
// row for the highlight band.
void ItemHelp(const char* key) {
  if (ImGui::IsItemFocused()) {
    ImVec2 lo = ImGui::GetItemRectMin();
    if (g_field_top >= 0) lo.y = g_field_top;  // side bar: include the label above
    g_focus_bb = ImRect(lo, ImGui::GetItemRectMax());
    g_focus_clip = ImGui::GetCurrentWindow()->ClipRect;
    g_focus_valid = true;
  }
  const bool look = g_mouse_used ? ImGui::IsItemHovered() || ImGui::IsItemFocused() : ImGui::IsItemFocused();
  if (!look) return;
  for (const Help& h : kHelp)
    if (std::strcmp(h.key, key) == 0) g_help = h.text;
}

// -1 / +1 when the focused setting is nudged with d-pad, stick or arrow left /
// right (repeats while held, x5 after a second). ImGui itself only changes a
// slider after A activates it; on a pad this is the quicker way, and it also
// steps combos and checkboxes without opening them.
int Nudge(float* speed) {
  if (!ImGui::IsItemFocused() || ImGui::IsItemActive()) return 0;
  struct K {
    ImGuiKey key;
    int dir;
  };
  static const K keys[] = {{ImGuiKey_GamepadDpadLeft, -1}, {ImGuiKey_GamepadLStickLeft, -1}, {ImGuiKey_LeftArrow, -1},
                           {ImGuiKey_GamepadDpadRight, 1}, {ImGuiKey_GamepadLStickRight, 1}, {ImGuiKey_RightArrow, 1}};
  for (const K& k : keys) {
    if (!ImGui::IsKeyPressed(k.key, true)) continue;
    ImGui::NavMoveRequestCancel();  // the same press would otherwise also move the focus
    if (speed) *speed = ImGui::GetKeyData(k.key)->DownDuration > 1.0f ? 5.f : 1.f;
    return k.dir;
  }
  return 0;
}

// ---- widgets bound to settings ------------------------------------------------
// Centre window: ImGui's widget-then-label row. Side bar (too narrow for that and
// for long list entries): the label on its own line, the widget full width below.
struct Field {
  const char* id;
  explicit Field(const char* label) : id(label) {
    if (!g_side) return;
    g_field_top = ImGui::GetCursorScreenPos().y;
    ImGui::TextUnformatted(label);
    ImGui::SetCursorPosY(ImGui::GetCursorPosY() - ImGui::GetStyle().ItemSpacing.y * 0.5f);
    ImGui::SetNextItemWidth(-FLT_MIN);
    ImGui::PushID(label);
    id = "##v";
  }
  ~Field() {
    if (g_side) ImGui::PopID();
    g_field_top = -1;
  }
  Field(const Field&) = delete;
  Field& operator=(const Field&) = delete;
};

bool SliderU(const char* label, const char* key, uint32_t value, uint32_t lo, uint32_t hi, const char* fmt) {
  Field f(label);
  int v = static_cast<int>(value);
  bool changed = ImGui::SliderInt(f.id, &v, static_cast<int>(lo), static_cast<int>(hi), fmt, ImGuiSliderFlags_AlwaysClamp);
  float speed = 1;
  if (const int d = Nudge(&speed)) {
    const int step = static_cast<int>(std::max<uint32_t>(1, (hi - lo) / 48) * speed);
    v = std::clamp(v + d * step, static_cast<int>(lo), static_cast<int>(hi));
    changed = v != static_cast<int>(value);
  }
  ItemHelp(key);
  if (changed) config::Set(key, v);
  return changed;
}
bool SliderF(const char* label, const char* key, float value, float lo, float hi, const char* fmt) {
  Field f(label);
  const float before = value;
  bool changed = ImGui::SliderFloat(f.id, &value, lo, hi, fmt, ImGuiSliderFlags_AlwaysClamp);
  float speed = 1;
  if (const int d = Nudge(&speed)) {
    const float step = (hi - lo) / 100.f;
    value = std::clamp(std::round((value + d * step * speed) / step * 10.f) / 10.f * step, lo, hi);
    changed = value != before;
  }
  ItemHelp(key);
  if (changed) config::Set(key, value);
  return changed;
}
bool Toggle(const char* label, const char* key, uint32_t value) {
  bool b = value != 0;
  bool changed = ImGui::Checkbox(label, &b);
  if (const int d = Nudge(nullptr)) {
    b = d > 0;
    changed = b != (value != 0);
  }
  ItemHelp(key);
  if (changed) config::Set(key, b ? 1 : 0);
  return changed;
}
// A list whose index is not the stored value; the caller converts.
bool ComboIdx(const char* label, const char* help_key, int* index, const char* const* items, int count) {
  Field f(label);
  const int before = *index;
  bool changed = ImGui::Combo(f.id, index, items, count);
  if (const int d = Nudge(nullptr)) {
    *index = std::clamp(*index + d, 0, count - 1);
    changed = *index != before;
  }
  ItemHelp(help_key);
  return changed;
}
bool Combo(const char* label, const char* key, uint32_t value, const char* const* items, int count) {
  int v = static_cast<int>(value);
  if (ComboIdx(label, key, &v, items, count)) {
    config::Set(key, v);
    return true;
  }
  return false;
}
void Note(const char* text) {
  ImGui::PushStyleColor(ImGuiCol_Text, ImGui::GetStyle().Colors[ImGuiCol_TextDisabled]);
  ImGui::TextWrapped("%s", text);
  ImGui::PopStyleColor();
}

// Focus the first setting of the page (after a layout change: "Menu position",
// see the Controls page). Called in the menu's root window before the page's
// widgets; in the side bar they are in a NavFlattened child, which takes the
// root's init request.
void InitNavHere() {
  if (!g_nav_init || !ImGui::IsWindowFocused(ImGuiFocusedFlags_RootAndChildWindows)) return;
  g_nav_init = false;
  ImGui::SetWindowFocus();  // the root, also when the focus was in a child window
  ImGui::NavInitWindow(ImGui::GetCurrentWindow(), true);
  ImGui::SetNavCursorVisible(true);
}

// One page of the centre window's tab bar; LB/RB (PgUp/PgDn) select the neighbour.
// After a switch from the side bar the tab bar first shows its old page (or, the
// first time it is drawn, the first page) and selects the requested one a frame
// later: until then no page is drawn or adopted, so the pending focus (g_nav_init,
// g_focus_position) lands on the right page.
bool Tab(const char* name) {
  const int index = g_tab_next++;
  const ImGuiTabItemFlags flags =
      index == g_tab_request || index == g_tab_force ? ImGuiTabItemFlags_SetSelected : 0;
  if (!ImGui::BeginTabItem(name, nullptr, flags)) return false;
  if (g_tab_force >= 0) {
    if (index != g_tab_force) {
      ImGui::EndTabItem();
      return false;
    }
    g_tab_force = -1;
  }
  if (g_tab != index) {
    g_tab = index;
    g_nav_init = true;
  }
  InitNavHere();
  return true;
}

// ---- button glyphs for the footer (same look as prompt_glyphs.cpp) -------------
enum class Btn { South, East, Start, Dpad };

void SmallText(ImDrawList* dl, ImVec2 center, const char* text, ImU32 col, float size) {
  ImFont* f = ImGui::GetFont();
  const ImVec2 sz = f->CalcTextSizeA(size, FLT_MAX, 0.f, text);
  dl->AddText(f, size, ImVec2(center.x - sz.x * 0.5f, center.y - sz.y * 0.5f), col, text);
}

// A rounded key cap with a label (shoulders, stick clicks, Start, keyboard keys).
void Cap(const char* label) {
  ImDrawList* dl = ImGui::GetWindowDrawList();
  const float h = ImGui::GetTextLineHeight(), size = ImGui::GetFontSize() * 0.72f;
  const ImVec2 tsz = ImGui::GetFont()->CalcTextSizeA(size, FLT_MAX, 0.f, label);
  const ImVec2 p = ImGui::GetCursorScreenPos();
  const ImVec2 box(std::max(h, tsz.x + h * 0.6f), h);
  dl->AddRectFilled(p, ImVec2(p.x + box.x, p.y + box.y), Col(0x1E2430, 245), h * 0.3f);
  dl->AddRect(p, ImVec2(p.x + box.x, p.y + box.y), Col(0x9AA4B4), h * 0.3f, std::max(1.f, g_scale));
  SmallText(dl, ImVec2(p.x + box.x * 0.5f, p.y + box.y * 0.5f), label, Col(0xF2F2F2), size);
  ImGui::Dummy(box);
}

void Glyph(Btn b, prompts::Active style) {
  ImDrawList* dl = ImGui::GetWindowDrawList();
  const float h = ImGui::GetTextLineHeight();
  const ImVec2 p = ImGui::GetCursorScreenPos();
  const ImVec2 c(p.x + h * 0.5f, p.y + h * 0.5f);
  const float r = h * 0.48f, line = std::max(1.5f, 1.6f * g_scale);
  if (b == Btn::Dpad) {
    const float arm = r * 0.95f, half = r * 0.36f;
    dl->AddRectFilled(ImVec2(c.x - half, c.y - arm), ImVec2(c.x + half, c.y + arm), Col(0x9AA4B4), half * 0.4f);
    dl->AddRectFilled(ImVec2(c.x - arm, c.y - half), ImVec2(c.x + arm, c.y + half), Col(0x9AA4B4), half * 0.4f);
    dl->AddCircleFilled(c, half * 0.6f, Col(0x1E2430));
    ImGui::Dummy(ImVec2(h, h));
    return;
  }
  if (b == Btn::Start) {
    Cap(style == prompts::Active::PlayStation ? "OPTIONS" : style == prompts::Active::Nintendo ? "+" : "MENU");
    return;
  }
  const bool south = b == Btn::South;
  uint32_t color;
  const char* letter = nullptr;
  switch (style) {
    case prompts::Active::PlayStation: color = south ? 0x7FB2EC : 0xF06A6A; break;
    case prompts::Active::Nintendo: color = 0xE8E8E8; letter = south ? "B" : "A"; break;  // positional: south is B
    default: color = south ? 0x6CCB2C : 0xE5483C; letter = south ? "A" : "B"; break;
  }
  dl->AddCircleFilled(c, r, Col(0x1E2430, 245));
  dl->AddCircle(c, r, Col(color), 0, line);
  if (letter) {
    SmallText(dl, c, letter, Col(color), ImGui::GetFontSize() * 0.78f);
  } else if (south) {  // cross
    const float k = r * 0.45f;
    dl->AddLine(ImVec2(c.x - k, c.y - k), ImVec2(c.x + k, c.y + k), Col(color), line * 1.4f);
    dl->AddLine(ImVec2(c.x - k, c.y + k), ImVec2(c.x + k, c.y - k), Col(color), line * 1.4f);
  } else {  // circle
    dl->AddCircle(c, r * 0.5f, Col(color), 0, line * 1.4f);
  }
  ImGui::Dummy(ImVec2(h, h));
}

void Label(const char* text) {
  ImGui::SameLine(0, ImGui::GetStyle().ItemInnerSpacing.x);
  ImGui::TextUnformatted(text);
  ImGui::SameLine(0, ImGui::GetFontSize() * 1.2f);
}

// Control hints in the glyphs of the controller in use (or the keyboard). One
// row in the centre window; two in the side bar (move / select / back, then
// page / close), which DrawMenu reserves below the page.
constexpr int kFooterRowsSide = 2;
void Footer(bool two_rows) {
  const prompts::Active style = prompts::ActiveStyle();
  ImGui::PushStyleColor(ImGuiCol_Text, ImGui::GetStyle().Colors[ImGuiCol_TextDisabled]);
  if (style == prompts::Active::Keyboard) {
    Cap("Arrows"); Label("Move / change");
    Cap("Enter"); Label("Select");
    Cap("Esc"); Label("Back");
    if (two_rows) ImGui::NewLine();
    Cap("PgUp"); ImGui::SameLine(0, 4 * g_scale); Cap("PgDn"); Label("Page");
    Cap("F10"); Label("Close");
  } else {
    const bool ps = style == prompts::Active::PlayStation, nin = style == prompts::Active::Nintendo;
    Glyph(Btn::Dpad, style); Label("Move / change");
    Glyph(Btn::South, style); Label("Select");
    Glyph(Btn::East, style); Label("Back");
    if (two_rows) ImGui::NewLine();
    Cap(ps ? "L1" : nin ? "L" : "LB"); ImGui::SameLine(0, 4 * g_scale); Cap(ps ? "R1" : nin ? "R" : "RB"); Label("Page");
    Cap(ps ? "L3" : "LS"); ImGui::SameLine(0, 4 * g_scale); Cap(ps ? "R3" : "RS"); Label("or");
    Glyph(Btn::Start, style); Label("Close");
  }
  ImGui::NewLine();
  ImGui::PopStyleColor();
}

// ---- panel, rules, titles (DW6 style) ------------------------------------------
// The window background is transparent: the panel goes on the background draw
// list (behind every window), followed by the focus band, so the band sits
// between the panel and the widgets.

// A thin pale-gold line fading out at both ends, like the title screen's rules.
void GoldLine(ImDrawList* dl, float x0, float x1, float y, int alpha) {
  const float h = std::max(1.f, g_scale), m = (x0 + x1) * 0.5f;
  const ImU32 end = Col(kGold, 0), mid = Col(kGold, alpha);
  dl->AddRectFilledMultiColor(ImVec2(x0, y), ImVec2(m, y + h), end, mid, mid, end);
  dl->AddRectFilledMultiColor(ImVec2(m, y), ImVec2(x1, y + h), mid, end, end, mid);
}

// The same as a layout item, full content width (replaces ImGui::Separator).
void Rule() {
  const ImVec2 p = ImGui::GetCursorScreenPos();
  const float w = ImGui::GetContentRegionAvail().x;
  GoldLine(ImGui::GetWindowDrawList(), p.x, p.x + w, p.y, 170);
  ImGui::Dummy(ImVec2(w, std::max(1.f, g_scale)));
}

void Octagon(ImVec2* o, ImVec2 a, ImVec2 b, float c) {
  o[0] = ImVec2(a.x + c, a.y);
  o[1] = ImVec2(b.x - c, a.y);
  o[2] = ImVec2(b.x, a.y + c);
  o[3] = ImVec2(b.x, b.y - c);
  o[4] = ImVec2(b.x - c, b.y);
  o[5] = ImVec2(a.x + c, b.y);
  o[6] = ImVec2(a.x, b.y - c);
  o[7] = ImVec2(a.x, a.y + c);
}

// Centre window: chamfered corners and a dark olive-brown outer line with a pale
// gold line inside it (the weapon cards' frame), dark olive title band.
void DrawCentrePanel(ImDrawList* dl, ImVec2 a, ImVec2 b, float title_h) {
  const float s = g_scale, c = 12 * s, in = 4 * s;
  ImVec2 o[8];
  Octagon(o, a, b, c);
  dl->AddConvexPolyFilled(o, 8, Col(kInk, 242));
  if (title_h > c) {
    const ImVec2 band[6] = {o[0], o[1], o[2], ImVec2(b.x, a.y + title_h), ImVec2(a.x, a.y + title_h), o[7]};
    dl->AddConvexPolyFilled(band, 6, Col(kBand));
    const ImU32 lit = Col(0x6E5C22, 150), none = Col(0x6E5C22, 0);
    dl->AddRectFilledMultiColor(ImVec2(a.x + c, a.y), ImVec2((a.x + b.x) * 0.5f, a.y + title_h), lit, none, none, lit);
    GoldLine(dl, a.x, b.x, a.y + title_h, 200);
  }
  dl->AddPolyline(o, 8, Col(kOlive), 2 * s, ImDrawFlags_Closed);
  ImVec2 i[8];
  Octagon(i, ImVec2(a.x + in, a.y + in), ImVec2(b.x - in, b.y - in), c - in * 0.6f);
  dl->AddPolyline(i, 8, Col(kGold, 120), std::max(1.f, s), ImDrawFlags_Closed);
}

// Side bar: full height, slightly more transparent towards the game, the header
// on a dark olive band fading downwards; on the inner edge a soft shadow over
// the game, an olive-brown line and a pale gold line. Docked to the 16:9 area on
// an ultrawide screen, the game also shows beyond the outer edge: it gets the
// two lines too.
void DrawSidePanel(ImDrawList* dl, ImVec2 a, ImVec2 b, bool right, float header_h, bool outer_lines) {
  const float s = g_scale;
  const ImU32 outer = Col(kInk, 246), inner = Col(kInk, 228);
  const ImU32 l = right ? inner : outer, r = right ? outer : inner;
  dl->AddRectFilledMultiColor(a, b, l, r, r, l);
  const ImU32 band = Col(kBand, 235), none = Col(kBand, 0);
  dl->AddRectFilledMultiColor(a, ImVec2(b.x, a.y + header_h), band, band, none, none);
  const float x = right ? a.x : b.x, sh = 36 * s;
  const ImU32 dark = Col(0, 120), clear = Col(0, 0);
  if (right)
    dl->AddRectFilledMultiColor(ImVec2(x - sh, a.y), ImVec2(x, b.y), clear, dark, dark, clear);
  else
    dl->AddRectFilledMultiColor(ImVec2(x, a.y), ImVec2(x + sh, b.y), dark, clear, clear, dark);
  const auto lines = [&](float edge, float inward) {
    dl->AddLine(ImVec2(edge, a.y), ImVec2(edge, b.y), Col(kOlive), 3 * s);
    dl->AddLine(ImVec2(edge + inward * 5 * s, a.y), ImVec2(edge + inward * 5 * s, b.y), Col(kGold, 130),
                std::max(1.f, s));
  };
  lines(x, right ? 1.f : -1.f);
  if (outer_lines) lines(right ? b.x : a.x, right ? -1.f : 1.f);
}

// The focused setting's row: a dark gold band fading to the right with a gold
// marker on the left (DW6's selection band), under ImGui's gold focus frame.
void DrawFocusBand(ImDrawList* dl) {
  if (!g_focus_valid || !GImGui->NavCursorVisible) return;
  const float pad = ImGui::GetStyle().ItemSpacing.y * 0.4f;
  const ImVec2 a(g_focus_clip.Min.x, std::max(g_focus_clip.Min.y, g_focus_bb.Min.y - pad));
  const ImVec2 b(g_focus_clip.Max.x, std::min(g_focus_clip.Max.y, g_focus_bb.Max.y + pad));
  if (b.y <= a.y || b.x <= a.x) return;
  const ImU32 lit = Col(0x6E5C22, 170), none = Col(0x6E5C22, 0);
  dl->AddRectFilledMultiColor(a, b, lit, none, none, lit);
  dl->AddRectFilled(a, ImVec2(a.x + 3 * g_scale, b.y), Col(kGold, 230));
}

// Title lettering: Georgia Bold Italic capitals, parchment with a dark shadow.
void TitleText(const char* text, float size) {
  ImGui::PushFont(g_title_font, size);
  const ImVec2 p = ImGui::GetCursorScreenPos();
  const float o = std::max(1.f, 1.5f * g_scale);
  ImGui::GetWindowDrawList()->AddText(ImVec2(p.x + o, p.y + o), Col(0, 220), text);
  ImGui::PushStyleColor(ImGuiCol_Text, V(0xF2E3B8));
  ImGui::TextUnformatted(text);
  ImGui::PopStyleColor();
  ImGui::PopFont();
}

// Side bar: the pages as a 3 x 2 grid of buttons (mouse; they take no pad focus,
// LB/RB switch pages). The current page is DW6's selected-option blue.
void PageGrid() {
  const ImGuiStyle& st = ImGui::GetStyle();
  const float gap = st.ItemSpacing.x * 0.5f;
  const float cell = (ImGui::GetContentRegionAvail().x - 2 * gap) / 3;
  const ImVec4 button = st.Colors[ImGuiCol_Button], border = st.Colors[ImGuiCol_Border], text = st.Colors[ImGuiCol_Text];
  ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(gap, gap));
  for (int i = 0; i < kPageCount; ++i) {
    if (i % 3) ImGui::SameLine();
    const bool sel = i == g_tab;
    ImGui::PushStyleColor(ImGuiCol_Button, sel ? V(kBlue) : button);
    ImGui::PushStyleColor(ImGuiCol_Border, sel ? V(kGold, 0.9f) : border);
    ImGui::PushStyleColor(ImGuiCol_Text, sel ? V(0xFFFFFF) : text);
    if (ImGui::Button(kPages[i], ImVec2(cell, 0))) g_tab_request = i;
    ImGui::PopStyleColor(3);
  }
  ImGui::PopStyleVar();
}

bool HdrAddonLoaded() { return GetModuleHandleW(gfx::kHdrAddonFile) != nullptr; }

// Windows' own HDR switch for the monitor the game is on. HDR output needs it;
// the addon falls back to SDR when it is off. Polled at most once a second.
bool WindowsHdrEnabled() {
  static bool enabled = false;
  static DWORD last_check = 0;
  const DWORD now = GetTickCount();
  if (last_check != 0 && now - last_check < 1000) return enabled;
  last_check = now;
  enabled = false;

  MONITORINFOEXW mi = {};
  mi.cbSize = sizeof(mi);
  if (!GetMonitorInfoW(MonitorFromWindow(g_hwnd, MONITOR_DEFAULTTONEAREST), &mi)) return enabled;
  UINT32 path_count = 0, mode_count = 0;
  if (GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, &path_count, &mode_count) != ERROR_SUCCESS) return enabled;
  std::vector<DISPLAYCONFIG_PATH_INFO> paths(path_count);
  std::vector<DISPLAYCONFIG_MODE_INFO> modes(mode_count);
  if (QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, &path_count, paths.data(), &mode_count, modes.data(), nullptr) !=
      ERROR_SUCCESS)
    return enabled;
  for (UINT32 i = 0; i < path_count; ++i) {
    DISPLAYCONFIG_SOURCE_DEVICE_NAME source = {};
    source.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME;
    source.header.size = sizeof(source);
    source.header.adapterId = paths[i].sourceInfo.adapterId;
    source.header.id = paths[i].sourceInfo.id;
    if (DisplayConfigGetDeviceInfo(&source.header) != ERROR_SUCCESS) continue;
    if (wcscmp(source.viewGdiDeviceName, mi.szDevice) != 0) continue;
    DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO color = {};
    color.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_ADVANCED_COLOR_INFO;
    color.header.size = sizeof(color);
    color.header.adapterId = paths[i].targetInfo.adapterId;
    color.header.id = paths[i].targetInfo.id;
    if (DisplayConfigGetDeviceInfo(&color.header) == ERROR_SUCCESS)
      enabled = color.advancedColorSupported && color.advancedColorEnabled;
    break;
  }
  return enabled;
}

// The settings of one page (same widgets in both layouts). Returns true if one changed.
bool Page(int page, const DW6OV_Settings& s) {
  bool changed = false;
  switch (page) {
    case 0: {  // Display
      // RivaTuner's frame limit counts both presents of an HDR frame (core/pacing.cpp; framerate.md 9.1).
      double rtss_fps = 0, game_fps = 0;
      if (pacing::RtssHoldsGameBelow60(&rtss_fps, &game_fps)) {
        ImGui::TextColored(ImVec4(1, 0.6f, 0.3f, 1), "RivaTuner is holding the game at %.1f fps.", game_fps);
        char text[640];
        std::snprintf(text, sizeof(text),
                      "With HDR on, every frame is presented twice, and RivaTuner Statistics Server's frame limit "
                      "(%.1f fps) counts both. The game then runs %.1f%% slow and has half the time to finish each "
                      "frame, which can show as stutter. Fix, in RivaTuner itself: Add > DW6_WIN.exe, then set "
                      "Framerate limit to 0 for that profile. The overhaul never changes RivaTuner's settings. "
                      "Once that is done, this notice is gone the next time the game starts.",
                      rtss_fps, game_fps < 60.0 ? 100.0 * (1.0 - game_fps / 60.0) : 0.0);
        Note(text);
      }
      static const char* modes[] = {"Exclusive fullscreen", "Borderless window", "Windowed"};
      changed |= Combo("Window mode", "window_mode", s.window_mode, modes, 3);
      if (s.window_mode == DW6OV_WINDOW_FULLSCREEN && gfx::HdrAddonInstalled())
        Note("With the HDR add-on installed the game runs borderless; it looks and performs the same.");
      changed |= Toggle("V-Sync", "vsync", s.vsync);
      {
        // High refresh rate (game/framerate.cpp, framerate.md 11). Stored value: 0, 1, or the frame rate.
        static const char* rates[] = {"60 fps (as shipped)", "Match the display", "90 fps", "120 fps",
                                      "144 fps",             "165 fps",           "240 fps"};
        static const int values[] = {0, 1, 90, 120, 144, 165, 240};
        int idx = 0;
        for (int i = 1; i < 7; ++i)
          if (s.high_refresh == 1 ? i == 1 : (s.high_refresh > 60 && i >= 2 && static_cast<int>(s.high_refresh) >= values[i]))
            idx = i;
        if (ComboIdx("High frame rate in battle", "high_refresh", &idx, rates, 7)) {
          config::Set("high_refresh", values[idx]);
          changed = true;
        }
        uint32_t cap = 0;
        switch (game::IsSupportedBuild() ? game::HighRefreshStatus(&cap) : 0) {
          case 1:
            ImGui::TextColored(ImVec4(1, 0.6f, 0.3f, 1), "Restart the game to switch the high frame rate on.");
            break;
          case 2:
            Note("High frame rate is ready: it runs in battle, not on menus, preparation or pause screens.");
            break;
          case 3:
            Note("High frame rate cannot run: the display is at 60 Hz, or its hooks did not install (see "
                 "dw6overhaul.log). The game stays at 60 fps.");
            break;
          case 4: {
            char text[160];
            std::snprintf(text, sizeof(text), "High frame rate is running: up to %u fps, game speed unchanged.", cap);
            Note(text);
            break;
          }
          default:
            break;
        }
      }
      changed |= Toggle("Fast loading", "fast_loading", s.fast_loading);
      changed |= Toggle("Fast buffer uploads", "fast_buffer_locks", s.fast_buffer_locks);
      changed |= Toggle("Free main thread", "unpin_main_thread", s.unpin_main_thread);
      changed |= SliderU("Frame rate limit", "fps_limit", s.fps_limit, 0, 240,
                         s.fps_limit ? "%d fps" : "Unlimited");
      if (s.fps_limit != 0 && s.fps_limit < 60)
        Note("DW6 advances its simulation once per frame: a cap below 60 slows the whole game down. "
             "Unlimited keeps the game's own 60 fps pacing.");
      Note("Resolution is chosen in the game's own Options > Display menu (now up to 5K). Window mode "
           "and V-Sync apply the next time the resolution is changed or the game restarts.");
      // Any aspect ratio (game/aspect.cpp): both live.
      changed |= SliderF("Field of view", "fov_scale", s.fov_scale, 0.75f, 1.5f, "x%.2f");
      static const char* hud[] = {"16:9, centred", "Stretch to fill"};
      changed |= Combo("HUD on wide / tall screens", "hud_mode", s.hud_mode, hud, 2);
      Note("Ultrawide (21:9), super-ultrawide (32:9), 16:10 and Steam Deck resolutions show more of the "
           "battlefield; the HUD, menus and movies keep their 16:9 shape unless stretched.");
      break;
    }
    case 1: {  // Image quality
      static const char* af[] = {"Game default", "2x", "4x", "8x", "16x"};
      int af_idx = s.anisotropy >= 16 ? 4 : s.anisotropy >= 8 ? 3 : s.anisotropy >= 4 ? 2 : s.anisotropy >= 2 ? 1 : 0;
      if (ComboIdx("Anisotropic filtering", "anisotropy", &af_idx, af, 5)) {
        static const int vals[] = {0, 2, 4, 8, 16};
        config::Set("anisotropy", vals[af_idx]);
        changed = true;
      }
      // Applied by the RenoDX add-on's bright-pass replacement (HDR on or off).
      ImGui::BeginDisabled(!HdrAddonLoaded());
      changed |= SliderF("Bloom strength", "bloom_strength", s.bloom_strength, 0.0f, 2.0f, "%.2f");
      changed |= SliderF("Bloom threshold", "bloom_threshold", s.bloom_threshold, 0.0f, 0.8f, "+%.2f");
      ImGui::EndDisabled();
      static const char* aura[] = {"Off", "Stock", "Enhanced"};
      changed |= Combo("Renbu aura", "renbu_aura", s.renbu_aura, aura, 3);
      static const char* glow[] = {"Off", "Stock"};
      changed |= Combo("Musou-full glow", "musou_glow", s.musou_glow, glow, 2);
      static const char* tome[] = {"Off", "Level 3 (Lu Bu, Hu Lao Gate)", "Level 2 (Xiahou Yuan, Tong Gate)",
                                   "Level 3, always on", "Level 2, always on"};
      changed |= Combo("Enraged aura (Tome attacks)", "tome_aura", s.tome_aura, tome, 5);
      static const char* dist[] = {"Stock", "High", "Ultra"};
      int dd = s.draw_distance >= 2.5f ? 2 : s.draw_distance >= 1.5f ? 1 : 0;
      if (ComboIdx("Draw distance", "draw_distance", &dd, dist, 3)) {
        config::Set("draw_distance", dd + 1);
        changed = true;
      }
      changed |= Combo("Character detail distance", "crowd_detail", s.crowd_detail, dist, 3);
      changed |= SliderF("Fog distance", "fog_scale", s.fog_scale, 1.0f, 3.0f, "x%.2f");
      static const char* movie[] = {"Bilinear (stock)", "FSR 1"};
      changed |= Combo("Movie upscaling", "movie_filter", s.movie_filter, movie, 2);
      ImGui::BeginDisabled(s.movie_filter == 0);
      changed |= SliderF("Movie sharpness", "movie_sharpness", s.movie_sharpness, 0.0f, 1.0f, "%.2f");
      ImGui::EndDisabled();
      static const char* aa[] = {"Off", "FXAA", "SMAA"};
      changed |= Combo("Anti-aliasing", "post_aa", s.post_aa, aa, 3);
      static const char* msaa[] = {"Off", "2x", "4x", "8x"};
      int ms = s.scene_msaa >= 8 ? 3 : s.scene_msaa >= 4 ? 2 : s.scene_msaa >= 2 ? 1 : 0;
      if (ComboIdx("MSAA (battle view)", "scene_msaa", &ms, msaa, 4)) {
        config::Set("scene_msaa", ms ? 1 << ms : 0);
        changed = true;
      }
      char msaa_status[256];
      gfx::scene_msaa::Status(msaa_status, sizeof(msaa_status));
      if (msaa_status[0]) Note(msaa_status);
      changed |= Toggle("Stable shadows", "shadow_stable", s.shadow_stable);
      static const char* shadow[] = {"1024 (stock)", "2048", "4096", "8192"};
      static const float shadow_vals[] = {1, 2, 4, 8};
      int sh = s.shadow_scale >= 7.5f ? 3 : s.shadow_scale >= 3.5f ? 2 : s.shadow_scale >= 1.5f ? 1 : 0;
      if (ComboIdx("Shadow resolution", "shadow_scale", &sh, shadow, 4)) {
        config::Set("shadow_scale", shadow_vals[sh]);
        changed = true;
      }
      Note("The game's own AA option is greyed out on purpose (KOEI disabled it on GeForce cards and in window "
           "mode). For a cleaner image still, pick a resolution above your monitor's in Options > Display (up to "
           "5120x2880): it is downsampled automatically.");
      break;
    }
    case 2: {  // HDR
      const bool addon = HdrAddonLoaded();
      if (!addon) {
        ImGui::TextColored(ImVec4(1, 0.6f, 0.3f, 1), "HDR add-on not loaded.");
        Note("Install ReShade (with add-on support) as d3d9.dll in the game folder and copy "
             "renodx-dynastywarriors6.addon32 next to it. See README.");
      } else if (!WindowsHdrEnabled()) {
        ImGui::TextColored(ImVec4(1, 0.6f, 0.3f, 1), "Windows HDR is off for this display.");
        Note("Turn on \"Use HDR\" in Windows Settings > System > Display. Until then the game is shown in SDR.");
      }
      ImGui::BeginDisabled(!addon);
      changed |= Toggle("HDR", "hdr_enabled", s.hdr_enabled);
      ImGui::BeginDisabled(!s.hdr_enabled);
      changed |= SliderF("Peak brightness", "hdr_peak_nits", s.hdr_peak_nits, 400, 10000, "%.0f nits");
      changed |= SliderF("Paper white", "hdr_paper_white_nits", s.hdr_paper_white_nits, 80, 500, "%.0f nits");
      changed |= SliderF("Highlights", "hdr_highlight_strength", s.hdr_highlight_strength, 0.0f, 3.0f, "%.2f");
      Note("Set peak brightness to your display's peak (see its HDR certification or the Windows HDR "
           "Calibration app). Paper white sets overall scene and HUD brightness; 203 nits is the reference. "
           "Changes apply instantly.");
      ImGui::EndDisabled();
      ImGui::EndDisabled();
      break;
    }
    case 3: {  // Controls
      // After a layout change the focus returns to "Menu position": the settings
      // above it are not candidates for the first focus that frame.
      const bool skip = g_focus_position;
      if (skip) ImGui::PushItemFlag(ImGuiItemFlags_NoNavDefaultFocus, true);
      // Listed in a friendlier order than the stored values (Nintendo was appended as 4).
      static const char* ps[] = {"Automatic", "Xbox", "PlayStation", "Nintendo Switch", "Keyboard"};
      static const uint32_t ps_vals[] = {DW6OV_PROMPTS_AUTO, DW6OV_PROMPTS_XBOX, DW6OV_PROMPTS_PLAYSTATION,
                                         DW6OV_PROMPTS_NINTENDO, DW6OV_PROMPTS_KEYBOARD};
      int pi = 0;
      for (int i = 0; i < 5; ++i)
        if (ps_vals[i] == s.prompt_style) pi = i;
      if (ComboIdx("Button prompts", "prompt_style", &pi, ps, 5)) {
        config::Set("prompt_style", ps_vals[pi]);
        changed = true;
      }
      static const char* layout[] = {"PC original", "Console"};
      changed |= Combo("Battle buttons", "console_layout", s.console_layout, layout, 2);
      changed |= SliderF("Stick deadzone", "stick_deadzone", s.stick_deadzone, 0.0f, 0.4f, "%.2f");
      if (skip) ImGui::PopItemFlag();
      static const char* where[] = {"Centre", "Left side bar", "Right side bar"};
      changed |= Combo("Menu position", "menu_position", s.menu_position, where, 3);
      changed |= Toggle("Pause the battle while this menu is open", "menu_pause", s.menu_pause);
      ImGui::SeparatorText("Connected controllers");
      int n = 0;
      for (int i = 0; i < gamepad::kMaxPads; ++i) {
        gamepad::State st;
        gamepad::Get(i, &st);
        if (!st.connected) continue;
        ImGui::BulletText("Player %d: %s", i + 1, st.name);
        ++n;
      }
      if (!n) Note("No controllers detected. Any Xbox, PlayStation (DS3/DS4/DualSense) or Switch Pro "
                   "controller can be plugged in at any time.");
      break;
    }
    case 4: {  // Gameplay
      static const char* renbu[] = {"Off (stock: builds up, decays)", "On (stays at your unlocked maximum)"};
      changed |= Combo("Renbu overhaul", "renbu_mode", s.renbu_mode, renbu, 2);
      Note("On: your Renbu rank stays at the highest rank your officer has unlocked, from the start of "
           "each battle, with no build-up, no decay and no loss when hit. Base officers have ranks 1-2; "
           "the skill tree's \"Unlocks Renbu Rank 3\" and \"Unlocks the highest Renbu rank\" raise it. "
           "AI officers are unchanged. Applies at once.");
      ImGui::SeparatorText("Meng Huo");  // game/slot42.cpp, all at start
      changed |= Toggle("Playable", "menghuo", s.menghuo);
      ImGui::BeginDisabled(!s.menghuo);
      changed |= Toggle("Start at level 50", "menghuo_level50", s.menghuo_level50);
      changed |= Toggle("Unlock him in battle", "menghuo_unlock_in_battle", s.menghuo_unlock_in_battle);
      ImGui::EndDisabled();
      Note("These three apply the next time the game starts.");
      break;
    }
    case 5: {  // Audio
      static const char* lang[] = {"English", "Japanese"};
      changed |= Combo("Voices", "voice_language", s.voice_language, lang, 2);
      Note("Applies the next time the game starts. Japanese needs the Japanese voice bank in "
           "mods\\sound\\voice_jp\\ (English is used without it). Lines that exist only on PS2 stay in English; "
           "subtitles stay English.");
      break;
    }
  }
  return changed;
}

void DrawMenu() {
  const DW6OV_Settings& s = config::Get();
  const ImGuiStyle& st = ImGui::GetStyle();
  bool changed = false;
  ImGuiViewport* vp = ImGui::GetMainViewport();
  if (g_just_opened) {
    g_open_time = ImGui::GetTime();
    g_scroll_reset = true;
  }
  // The layout changed while open ("Menu position" or the add-on): the settings
  // now live in another window, so put the focus back on "Menu position".
  if (s.menu_position != g_layout) {
    if (g_layout != UINT32_MAX && !g_just_opened) {
      g_nav_init = true;
      g_focus_position = true;
      g_scroll_reset = true;
    }
    g_layout = s.menu_position;
    g_tab_force = s.menu_position == 0 ? g_tab : -1;  // the centre window's tab bar shows the side bar's page
  }
  g_side = s.menu_position != 0;
  const bool right = s.menu_position == 2;
  g_focus_valid = false;
  g_help = nullptr;

  ImGuiWindowFlags flags = ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove |
                           ImGuiWindowFlags_NoSavedSettings;
  float width;
  bool side_outer_lines = false;
  if (g_side) {
    // Docked to the edge of the 16:9 area the HUD uses (on 21:9 / 32:9 with the
    // HUD kept 16:9), otherwise to the screen edge. Full height, ~31 % of a 16:9 width.
    float area_x = 0, area_w = vp->Size.x;
    if (s.hud_mode == 0 && vp->Size.x > vp->Size.y * 16.f / 9.f) {
      area_w = vp->Size.y * 16.f / 9.f;
      area_x = (vp->Size.x - area_w) * 0.5f;
    }
    width = std::min(vp->Size.x, std::max(area_w * 0.31f, 500.f * g_scale));
    // Slides in from its edge when opened (ease-out); a layout change just moves it.
    const float t = std::clamp(static_cast<float>((ImGui::GetTime() - g_open_time) / kSlideTime), 0.f, 1.f);
    const float slide = (1 - t) * (1 - t) * (1 - t) * width;
    const float x = right ? area_x + area_w - width + slide : area_x - slide;
    side_outer_lines = area_w < vp->Size.x - 0.5f;
    ImGui::SetNextWindowPos(ImVec2(x, 0), ImGuiCond_Always);
    ImGui::SetNextWindowSize(ImVec2(width, vp->Size.y), ImGuiCond_Always);
    flags |= ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_NoScrollWithMouse;
  } else {
    width = std::min(820 * g_scale, vp->Size.x * 0.95f);
    ImGui::SetNextWindowPos(ImVec2(vp->Size.x * 0.5f, vp->Size.y * 0.5f), ImGuiCond_Always, ImVec2(0.5f, 0.5f));
    ImGui::SetNextWindowSizeConstraints(ImVec2(width, 0), ImVec2(width, vp->Size.y * 0.94f));
    flags |= ImGuiWindowFlags_AlwaysAutoResize;
  }
  if (g_just_opened) {
    ImGui::SetNextWindowFocus();
    g_nav_init = true;
  }
  bool open = true;
  ImGui::PushFont(g_title_font, kFontSize * 1.15f);  // the centre window's title bar
  const bool visible = ImGui::Begin("DW6 OVERHAUL###dw6ov_menu", g_side ? nullptr : &open, flags);
  ImGui::PopFont();
  if (!visible) {
    ImGui::End();
    return;
  }
  g_just_opened = false;
  if (!open) SetOpen(false);
  ImGuiWindow* win = ImGui::GetCurrentWindow();
  if (ImGui::IsWindowFocused(ImGuiFocusedFlags_RootAndChildWindows) && g_back_closes) {
    // Keyboard page switching (the pads' LB/RB come from PollPads).
    if (ImGui::IsKeyPressed(ImGuiKey_PageUp, false)) g_tab_request = (g_tab + kPageCount - 1) % kPageCount;
    if (ImGui::IsKeyPressed(ImGuiKey_PageDown, false)) g_tab_request = (g_tab + 1) % kPageCount;
  }

  float help_h = 0, header_h = 0;
  if (g_side) {
    if (g_tab_request >= 0) {
      if (g_tab_request != g_tab) {
        g_tab = g_tab_request;
        g_nav_init = true;
        g_scroll_reset = true;
      }
      g_tab_request = -1;
    }
    // Header: title, a close button for the mouse, the page grid.
    const float title_y = ImGui::GetCursorScreenPos().y;
    TitleText("DW6 OVERHAUL", kFontSize * 1.45f);
    const float title_h = ImGui::GetCursorScreenPos().y - st.ItemSpacing.y - title_y;
    const float fs = ImGui::GetFontSize();
    ImGui::PushItemFlag(ImGuiItemFlags_NoNav, true);
    if (ImGui::CloseButton(ImGui::GetID("##close"), ImVec2(win->Pos.x + win->Size.x - st.WindowPadding.x - fs,
                                                           title_y + std::max(0.f, (title_h - fs) * 0.5f))))
      SetOpen(false);
    PageGrid();
    ImGui::PopItemFlag();
    header_h = ImGui::GetCursorScreenPos().y - win->Pos.y;
    Rule();
    // The page scrolls between the header and the help box + footer pinned at the bottom.
    help_h = HelpHeight(ImGui::GetContentRegionAvail().x);
    const float rule = std::max(1.f, g_scale);
    const float reserved = 2 * rule + help_h + kFooterRowsSide * ImGui::GetTextLineHeight() + 5 * st.ItemSpacing.y +
                           2 * g_scale;
    InitNavHere();
    if (g_scroll_reset) {
      ImGui::SetNextWindowScroll(ImVec2(0, 0));
      g_scroll_reset = false;
    }
    if (ImGui::BeginChild("##page", ImVec2(0, -reserved), ImGuiChildFlags_NavFlattened)) changed |= Page(g_tab, s);
    ImGui::EndChild();
  } else {
    g_tab_next = 0;
    ImGui::PushItemWidth(width * 0.5f);
    if (ImGui::BeginTabBar("tabs", ImGuiTabBarFlags_NoTabListScrollingButtons)) {
      for (int i = 0; i < kPageCount; ++i) {
        if (!Tab(kPages[i])) continue;
        changed |= Page(i, s);
        ImGui::EndTabItem();
      }
      ImGui::EndTabBar();
    }
    g_tab_request = -1;
    ImGui::PopItemWidth();
    help_h = HelpHeight(ImGui::GetContentRegionAvail().x);
  }
  // What the focused setting does; fixed height so the window does not jump.
  Rule();
  if (ImGui::BeginChild("##help", ImVec2(0, help_h), ImGuiChildFlags_None,
                        ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_NoScrollWithMouse)) {
    if (g_help) ImGui::TextWrapped("%s", g_help);
  }
  ImGui::EndChild();
  Rule();
  Footer(g_side);
  // Read by the next PollPads: B / Esc close the menu only when ImGui has nothing to cancel.
  g_back_closes = !ImGui::IsAnyItemActive() && !ImGui::IsPopupOpen("", ImGuiPopupFlags_AnyPopupId);
  // The panel and the focus band, behind the widgets.
  ImDrawList* bg = ImGui::GetBackgroundDrawList();
  const ImVec2 a = win->Pos, b(win->Pos.x + win->Size.x, win->Pos.y + win->Size.y);
  if (g_side)
    DrawSidePanel(bg, a, b, right, header_h, side_outer_lines);
  else
    DrawCentrePanel(bg, a, b, win->TitleBarHeight);
  DrawFocusBand(bg);
  if (!g_nav_init) g_focus_position = false;
  ImGui::End();
  if (changed) config::Save();
}

void DrawToast() {
  std::lock_guard lock(g_toast_mutex);
  if (g_toast.empty() || ImGui::GetTime() > g_toast_until) return;
  ImGui::SetNextWindowPos(ImVec2(16 * g_scale, 16 * g_scale));
  ImGui::SetNextWindowBgAlpha(0.6f);
  ImGui::Begin("##toast", nullptr,
               ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoInputs |
                   ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoFocusOnAppearing);
  ImGui::TextUnformatted(g_toast.c_str());
  ImGui::End();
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
    if (HdrAddonLoaded())
      LOG("overlay: HDR add-on loaded: menu drawn into the D3D9 back buffer (%ux%u, format %d) before the add-on's "
          "scRGB encode, so it shows at paper white like the HUD (%s, paper white %.0f nits)",
          d.Width, d.Height, d.Format, config::Get().hdr_enabled ? "HDR on" : "HDR off: SDR", config::Get().hdr_paper_white_nits);
    else
      LOG("overlay: SDR: menu drawn into the D3D9 back buffer (%ux%u, format %d)", d.Width, d.Height, d.Format);
  }
  // Scale the UI with the back buffer (1.0 at 1080p).
  const float scale = std::max(0.75f, d.Height / 1080.0f);
  if (std::abs(scale - g_scale) > 0.01f) {
    g_scale = scale;
    ApplyStyle(g_scale);
  }
  RECT rc = {};
  if (GetClientRect(hwnd ? hwnd : g_hwnd, &rc) && rc.right > 0 && rc.bottom > 0) {
    g_mouse_sx = static_cast<float>(d.Width) / static_cast<float>(rc.right);
    g_mouse_sy = static_cast<float>(d.Height) / static_cast<float>(rc.bottom);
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
  io.DisplaySize = ImVec2(static_cast<float>(d.Width), static_cast<float>(d.Height));  // back buffer, not client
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
  // Once per session, after the start-up toast: RivaTuner holds the game under 60 fps (Display page).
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
  DrawToast();
  ImGui::EndFrame();
  // Menu closed and no toast: nothing to draw, so no state block (a full capture and apply of the
  // device state) and no scene on every frame of play (framerate.md 9.3).
  ImGui::Render();
  if (ImGui::GetDrawData()->TotalVtxCount == 0) {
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
  if (open) {
    g_just_opened = true;
    g_mouse_used = false;
    g_back_closes = false;
    GetCursorPos(&g_open_cursor);
  } else {
    g_block_until_release = true;  // the B / Start / L3+R3 / Esc that closed it stays with the menu
  }
  LOG("overlay: %s", open ? "opened" : "closed");
}

bool BlocksInput() { return g_open || g_external_open || g_block_until_release; }

void Toast(const char* fmt, ...) {
  char buf[256];
  va_list ap;
  va_start(ap, fmt);
  std::vsnprintf(buf, sizeof(buf), fmt, ap);
  va_end(ap);
  std::lock_guard lock(g_toast_mutex);
  g_toast = buf;
  g_toast_until = (ImGui::GetCurrentContext() ? ImGui::GetTime() : 0) + 8.0;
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
