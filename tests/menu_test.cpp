// The overhaul menu (gfx/overlay.cpp, menu_items.cpp, menu_draw.cpp, core/config.cpp) without the game, a window or a
// graphics card: the menu's own code runs, its input comes from this file and the pictures are filled in by the processor.
// It writes dw6overhaul.ini next to this program.
//
//   menu_test                                     the checks
//   menu_test <addon.cpp>                         the checks, with the settings page of the HDR add-on
//   menu_test pictures <folder> <background.png> <width>x<height>...   a PNG of every page in all three positions
//
// menu_device_test is the same file with ImGui's real backends (MENU_TEST_DEVICE): a small hidden Direct3D 9 device draws
// the menu through OnPresent, before and after device resets, and the result is compared with the processor's picture.
#include <windows.h>

// The keyboard of this test instead of the real one.
static bool g_keys_down[256];
static SHORT TestKey(int vk) { return g_keys_down[vk & 255] ? static_cast<SHORT>(0x8000) : 0; }
static HWND TestWindow() { return nullptr; }
static BOOL TestCursor(POINT* p) { return *p = {}, TRUE; }
// Fonts this PC seems to have. 0: all, 1: only the replacements, 2: none (as under Proton).
static int g_fonts = 0;
static DWORD TestFile(const wchar_t* path) {
  static const wchar_t* const kFirst[] = {L"segoeui.ttf", L"trebucbi.ttf", L"palabi.ttf"};
  for (const wchar_t* first : kFirst)
    if (g_fonts == 2 || (g_fonts == 1 && wcsstr(path, first))) return INVALID_FILE_ATTRIBUTES;
  return GetFileAttributesW(path);
}
#define GetAsyncKeyState TestKey
#define GetForegroundWindow TestWindow
#define GetCursorPos TestCursor
#define GetFileAttributesW TestFile
#include "gfx/overlay.cpp"  // for its insides
#undef GetFileAttributesW
#undef GetCursorPos
#undef GetForegroundWindow
#undef GetAsyncKeyState

#include <wincodec.h>

#include <chrono>
#include <fstream>
#include <map>
#include <set>
#include <sstream>

#include "core/hooks.h"
#include "core/restart.h"
#include "game/challenges.h"
#include "game/extra_outfits.h"
#include "game/king_horses.h"
#include "game/mythic_weapons.h"
#include "game/ps2content.h"
#include "gfx/prompt_glyphs.h"
#include "gfx/scene_msaa.h"

// ---- in place of the graphics and window backends, the pads and the game -------------------------------------------------
#ifndef MENU_TEST_DEVICE
void ImGui_ImplDX9_Shutdown() {}
bool ImGui_ImplDX9_Init(IDirect3DDevice9*) { return true; }
void ImGui_ImplDX9_NewFrame() {}
void ImGui_ImplDX9_RenderDrawData(ImDrawData*) {}
bool ImGui_ImplDX9_CreateDeviceObjects() { return true; }
void ImGui_ImplDX9_InvalidateDeviceObjects() {}
bool ImGui_ImplWin32_Init(void*) {
  ImGui::GetIO().BackendFlags |= ImGuiBackendFlags_RendererHasTextures | ImGuiBackendFlags_RendererHasVtxOffset;
  return true;
}
void ImGui_ImplWin32_NewFrame() { ImGui::GetIO().DeltaTime = 1 / 60.f; }
LRESULT ImGui_ImplWin32_WndProcHandler(HWND, UINT msg, WPARAM wp, LPARAM) {
  static const std::map<WPARAM, ImGuiKey> kKeys = {
      {VK_UP, ImGuiKey_UpArrow},   {VK_DOWN, ImGuiKey_DownArrow}, {VK_LEFT, ImGuiKey_LeftArrow}, {VK_RIGHT, ImGuiKey_RightArrow},
      {VK_RETURN, ImGuiKey_Enter}, {VK_PRIOR, ImGuiKey_PageUp},   {VK_NEXT, ImGuiKey_PageDown},  {VK_DELETE, ImGuiKey_Delete}};
  if (const auto it = kKeys.find(wp); it != kKeys.end() && (msg == WM_KEYDOWN || msg == WM_KEYUP))
    ImGui::GetIO().AddKeyEvent(it->second, msg == WM_KEYDOWN);
  return 0;
}
#endif

namespace dw6 {
static gamepad::State g_pads[gamepad::kMaxPads];
static gfx::prompts::Active g_style = gfx::prompts::Active::Xbox;
static bool g_addon = true, g_windows_hdr = true, g_paused = false, g_battle = true, g_rtss = false;
static int g_evolved = 41, g_refresh_status = 0;
void gamepad::Get(int slot, State* out) { *out = g_pads[slot]; }
gfx::prompts::Active gfx::prompts::ActiveStyle() { return g_style; }
bool gfx::HdrAddonLoaded() { return g_addon; }
bool gfx::HdrAddonInstalled() { return g_addon; }
bool gfx::WindowsHdrEnabled(HWND) { return g_windows_hdr; }
void gfx::scene_msaa::Status(char* out, size_t size) {
  std::snprintf(out, size, "%s", config::Get().scene_msaa == 8 ? "MSAA runs at 4x, the most this graphics card allows here." : "");
}
bool pacing::RtssHoldsGameBelow60(double* limit, double* fps) {
  if (limit) *limit = 100;
  if (fps) *fps = 50;
  return g_rtss;
}
static int g_restarts = 0;
static bool g_can_restart = true;
bool restart::Start() { return ++g_restarts, g_can_restart; }
void restart::Quit(HWND) {}
int game::EvolvedOutfits() { return g_evolved; }
int game::HighRefreshStatus(uint32_t* cap) { return *cap = 117, g_refresh_status; }
bool game::IsSupportedBuild() { return true; }
bool game::InLiveBattle() { return g_battle; }
void game::SetMenuPause(bool on) { g_paused = on; }
// The rules and their words are the real ones (game/challenges.cpp); what the save has is not.
static bool g_ps2 = true;
static int g_missing = -1;  // an officer who is not installed
static std::map<int, uint32_t> g_mythic;
bool game::Ps2ContentActive() { return g_ps2; }
const char* game::MythicWeaponName(int officer) { return officer == g_missing ? "" : "Heavens Conqueror Blade"; }
uint32_t game::OwnedMythicAttack(int officer) { return g_mythic.contains(officer) ? g_mythic[officer] : 0; }
uint32_t game::MythicAttack(const WeaponRecord&) { return 0; }
game::WeaponRecord game::MakeMythicWeapon(int, uint32_t, const MythicStrength&) { return {}; }
bool game::AddWeapon(uint8_t*, uint32_t, const WeaponRecord&) { return false; }
const char* game::TrueHorseName(int number) { return number == 8 ? "Demonic Red Hare" : "True Shadow Runner"; }
uint32_t game::OwnedTrueHorse(int number) { return number == 3 ? game::kChaosHorse : number == 7 ? game::kMasterHorse : 0; }
uint32_t game::TrueHorseStat(const HorseRecord&) { return 0; }
int game::TrueHorseNumber(const HorseRecord&) { return 0; }
game::HorseRecord game::MakeTrueHorse(int, uint32_t, uint32_t) { return {}; }
bool game::AddHorse(uint8_t*, const HorseRecord&) { return false; }
bool hooks::Matches(uintptr_t, const uint8_t*, size_t) { return false; }
bool hooks::WriteMemory(void*, const void*, size_t) { return false; }
void log::Write(const char*, ...) {}
}  // namespace dw6

namespace dw6::overlay {
namespace {

int g_checks = 0, g_failed = 0;
void Check(bool ok, const std::string& what) {
  ++g_checks;
  if (!ok) ++g_failed, std::printf("FAIL  %s\n", what.c_str());
}

// ---- pictures ----------------------------------------------------------------------------------------------------------------
UINT g_w = 1920, g_h = 1080;
std::vector<uint32_t> g_px;  // 0xFFrrggbb

struct Image {
  UINT w = 0, h = 0;
  std::vector<uint32_t> px;
};
IWICImagingFactory* Wic() {
  static IWICImagingFactory* f = [] {
    (void)CoInitialize(nullptr);
    IWICImagingFactory* p = nullptr;
    (void)CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&p));
    return p;
  }();
  return f;
}
std::wstring Wide(const std::string& s) { return std::wstring(s.begin(), s.end()); }
Image Read(const std::string& path) {
  Image out;
  IWICBitmapDecoder* d = nullptr;
  IWICBitmapFrameDecode* f = nullptr;
  IWICBitmapSource* c = nullptr;
  if (FAILED(Wic()->CreateDecoderFromFilename(Wide(path).c_str(), nullptr, GENERIC_READ, WICDecodeMetadataCacheOnDemand, &d)) ||
      FAILED(d->GetFrame(0, &f)) || FAILED(WICConvertBitmapSource(GUID_WICPixelFormat32bppBGRA, f, &c)))
    return out;
  c->GetSize(&out.w, &out.h);
  out.px.resize(static_cast<size_t>(out.w) * out.h);
  c->CopyPixels(nullptr, out.w * 4, static_cast<UINT>(out.px.size() * 4), reinterpret_cast<BYTE*>(out.px.data()));
  return out;
}
bool Write(const std::string& path) {
  IWICStream* s = nullptr;
  IWICBitmapEncoder* e = nullptr;
  IWICBitmapFrameEncode* f = nullptr;
  WICPixelFormatGUID format = GUID_WICPixelFormat24bppBGR;
  std::vector<uint8_t> rgb;
  for (const uint32_t p : g_px)
    for (int k = 0; k < 24; k += 8) rgb.push_back(static_cast<uint8_t>(p >> k));
  return SUCCEEDED(Wic()->CreateStream(&s)) && SUCCEEDED(s->InitializeFromFilename(Wide(path).c_str(), GENERIC_WRITE)) &&
         SUCCEEDED(Wic()->CreateEncoder(GUID_ContainerFormatPng, nullptr, &e)) && SUCCEEDED(e->Initialize(s, WICBitmapEncoderNoCache)) &&
         SUCCEEDED(e->CreateNewFrame(&f, nullptr)) && SUCCEEDED(f->Initialize(nullptr)) && SUCCEEDED(f->SetSize(g_w, g_h)) &&
         SUCCEEDED(f->SetPixelFormat(&format)) && SUCCEEDED(f->WritePixels(g_h, g_w * 3, static_cast<UINT>(rgb.size()), rgb.data())) &&
         SUCCEEDED(f->Commit()) && SUCCEEDED(e->Commit()) && (f->Release(), e->Release(), s->Release(), true);
}
// The middle of the picture in the shape of the screen, each pixel the mean of what it covers.
void Background(const Image& from) {
  g_px.assign(static_cast<size_t>(g_w) * g_h, 0xFF4A5A60);
  if (from.px.empty()) return;
  const double step = std::min(static_cast<double>(from.w) / g_w, static_cast<double>(from.h) / g_h);
  const double left = (from.w - step * g_w) / 2, top = (from.h - step * g_h) / 2;
  const int n = std::max(1, static_cast<int>(std::ceil(step)));
  for (UINT y = 0; y < g_h; ++y)
    for (UINT x = 0; x < g_w; ++x) {
      uint32_t sum[3] = {};
      for (int j = 0; j < n; ++j)
        for (int i = 0; i < n; ++i) {
          const size_t sx = std::min<size_t>(from.w - 1, static_cast<size_t>(left + (x + (i + 0.5) / n) * step));
          const size_t sy = std::min<size_t>(from.h - 1, static_cast<size_t>(top + (y + (j + 0.5) / n) * step));
          for (int k = 0; k < 3; ++k) sum[k] += (from.px[sy * from.w + sx] >> (8 * k)) & 255;
        }
      uint32_t p = 0xFF000000;
      for (int k = 0; k < 3; ++k) p |= (sum[k] / (n * n)) << (8 * k);
      g_px[static_cast<size_t>(y) * g_w + x] = p;
    }
}

void Textures(ImDrawData* dd) {
  if (!dd->Textures) return;
  for (ImTextureData* t : *dd->Textures) {
    if (t->Status == ImTextureStatus_WantCreate || t->Status == ImTextureStatus_WantUpdates) {
      t->SetTexID(static_cast<ImTextureID>(reinterpret_cast<uintptr_t>(t)));
      t->SetStatus(ImTextureStatus_OK);
    } else if (t->Status == ImTextureStatus_WantDestroy && t->UnusedFrames > 0) {
      t->SetTexID(ImTextureID_Invalid);
      t->SetStatus(ImTextureStatus_Destroyed);
    }
  }
}

float Texel(const ImTextureData* t, int x, int y, int c) {  // c: 0 red, 1 green, 2 blue, 3 alpha
  const uint8_t* p =
      t->Pixels + (static_cast<size_t>(std::clamp(y, 0, t->Height - 1)) * t->Width + std::clamp(x, 0, t->Width - 1)) * t->BytesPerPixel;
  return t->BytesPerPixel == 4 ? p[c] : c == 3 ? p[0] : 255.f;
}

void Triangle(const ImDrawVert& a, const ImDrawVert& b, const ImDrawVert& c, const ImVec4& clip, const ImTextureData* t) {
  const float area = (b.pos.x - a.pos.x) * (c.pos.y - a.pos.y) - (b.pos.y - a.pos.y) * (c.pos.x - a.pos.x);
  if (area == 0) return;
  const int x0 = static_cast<int>(std::max({0.f, clip.x, std::floor(std::min({a.pos.x, b.pos.x, c.pos.x}))}));
  const int y0 = static_cast<int>(std::max({0.f, clip.y, std::floor(std::min({a.pos.y, b.pos.y, c.pos.y}))}));
  const int x1 = static_cast<int>(std::min({static_cast<float>(g_w), clip.z, std::ceil(std::max({a.pos.x, b.pos.x, c.pos.x}))}));
  const int y1 = static_cast<int>(std::min({static_cast<float>(g_h), clip.w, std::ceil(std::max({a.pos.y, b.pos.y, c.pos.y}))}));
  // An edge belongs to one of the two triangles that share it.
  const auto edge = [&](const ImVec2& p, const ImVec2& q, float x, float y, bool* in) {
    const float e = ((q.x - p.x) * (y - p.y) - (q.y - p.y) * (x - p.x)) / area;
    const float dx = (q.x - p.x) * (area > 0 ? 1 : -1), dy = (q.y - p.y) * (area > 0 ? 1 : -1);
    *in &= e > 0 || (e == 0 && (dy < 0 || (dy == 0 && dx > 0)));
    return e;
  };
  const bool plain = a.uv.x == b.uv.x && a.uv.y == b.uv.y && a.uv.x == c.uv.x && a.uv.y == c.uv.y;
  for (int y = y0; y < y1; ++y)
    for (int x = x0; x < x1; ++x) {
      bool in = true;
      const float px = x + 0.5f, py = y + 0.5f;
      const float wa = edge(b.pos, c.pos, px, py, &in), wb = edge(c.pos, a.pos, px, py, &in), wc = edge(a.pos, b.pos, px, py, &in);
      if (!in) continue;
      float col[4];
      for (int i = 0; i < 4; ++i) col[i] = wa * ((a.col >> (8 * i)) & 255) + wb * ((b.col >> (8 * i)) & 255) + wc * ((c.col >> (8 * i)) & 255);
      if (!plain) {
        const float u = (wa * a.uv.x + wb * b.uv.x + wc * c.uv.x) * t->Width - 0.5f, v = (wa * a.uv.y + wb * b.uv.y + wc * c.uv.y) * t->Height - 0.5f;
        const int ix = static_cast<int>(std::floor(u)), iy = static_cast<int>(std::floor(v));
        const float fx = u - ix, fy = v - iy;
        for (int i = 0; i < 4; ++i)
          col[i] *= ((Texel(t, ix, iy, i) * (1 - fx) + Texel(t, ix + 1, iy, i) * fx) * (1 - fy) +
                     (Texel(t, ix, iy + 1, i) * (1 - fx) + Texel(t, ix + 1, iy + 1, i) * fx) * fy) / 255;
      }
      uint32_t& d = g_px[static_cast<size_t>(y) * g_w + x];
      const float k = std::clamp(col[3] / 255, 0.f, 1.f);
      uint32_t out = 0xFF000000;
      for (int i = 0; i < 3; ++i) {  // ImGui: red lowest; the picture: blue lowest
        const float old = static_cast<float>((d >> (16 - 8 * i)) & 255);
        out |= static_cast<uint32_t>(std::lround(old + (std::clamp(col[i], 0.f, 255.f) - old) * k)) << (16 - 8 * i);
      }
      d = out;
    }
}

void Rasterise() {
  for (const ImDrawList* dl : ImGui::GetDrawData()->CmdLists)
    for (const ImDrawCmd& cmd : dl->CmdBuffer) {
      const ImTextureData* t = nullptr;
      for (const ImTextureData* one : *ImGui::GetDrawData()->Textures)
        if (one->GetTexID() == cmd.GetTexID()) t = one;
      if (!t) continue;
      for (unsigned i = 0; i + 2 < cmd.ElemCount; i += 3) {
        const auto at = [&](unsigned k) -> const ImDrawVert& { return dl->VtxBuffer[cmd.VtxOffset + dl->IdxBuffer[cmd.IdxOffset + i + k]]; };
        Triangle(at(0), at(1), at(2), cmd.ClipRect, t);
      }
    }
}

// ---- playing with the menu ------------------------------------------------------------------------------------------------------
std::vector<Written> g_texts;  // of the last frame
bool g_drew = false;
void Frames(int n) {
  for (int i = 0; i < n; ++i) {
    g_texts.clear();
    g_drew = BuildFrame(g_w, g_h, nullptr);
    Textures(ImGui::GetDrawData());
  }
}
void Press(uint32_t buttons, int frames = 2) {
  g_pads[0].buttons = buttons;
  Frames(frames);
  g_pads[0].buttons = 0;
  Frames(2);
}
void Key(WPARAM vk) {
  g_keys_down[vk] = true;
  WndProc(g_hwnd, vk == VK_F10 ? WM_SYSKEYDOWN : WM_KEYDOWN, vk, 1);
  Frames(2);
  g_keys_down[vk] = false;
  if (g_open || vk == VK_F10) WndProc(g_hwnd, vk == VK_F10 ? WM_SYSKEYUP : WM_KEYUP, vk, static_cast<LPARAM>(0xC0000001));
  Frames(2);
}
void Open() {
  if (!g_open) Press(gamepad::kLS | gamepad::kRS);
  Frames(15);  // past the slide
}
void Start() {
  g_px.clear();
  config::Load();
  g_written = &g_texts;
  ImGui::SetCurrentContext(nullptr);
  g_at_start.clear();
  Init(nullptr, nullptr);
  g_pads[0].connected = true;
  std::snprintf(g_pads[0].name, sizeof(g_pads[0].name), "Xbox Wireless Controller");
}
const Item* Find(const std::string& key) {
  for (const Item& item : menu::Items())
    if (key == item.key) return &item;
  return nullptr;
}
std::string Focused() {
  if (g_focus.kind == RowKind::kInfo) return "(challenge " + std::to_string(g_focus.info) + ")";
  return g_focus.kind == RowKind::kFold ? "(advanced)" : g_focus.kind == RowKind::kDefault ? "(default)" : g_focus.kind == RowKind::kRestart ? "(restart)" : g_focus.item ? g_focus.item->key : "(nothing)";
}

// ---- the checks ---------------------------------------------------------------------------------------------------------------------
// Settings that are not in the menu any more: the launcher is to set them. Their ini keys stay.
constexpr const char* kGone[] = {"test_orochi_chain", "test_true_horse", "test_mythic_weapon", "menghuo", "menghuo_unlock_in_battle",
                                 "orochi", "jiangwei", "daqiao", "extra_outfits", "outfit_unlock"};

// Every key an ini of the version before this menu has, with a value that is not the default.
struct Old {
  const char *section, *key, *value;
};
constexpr Old kOld[] = {
    {"Display", "width", "2560"}, {"Display", "height", "1440"}, {"Display", "refresh_hz", "144"}, {"Display", "window_mode", "2"},
    {"Display", "vsync", "1"}, {"Display", "fps_limit", "55"}, {"Quality", "anisotropy", "8"}, {"Quality", "msaa", "2"},
    {"Quality", "render_scale", "1.5"}, {"Quality", "draw_distance", "2"}, {"HDR", "hdr_enabled", "1"}, {"HDR", "hdr_peak_nits", "850"},
    {"HDR", "hdr_paper_white_nits", "180"}, {"HDR", "hdr_ui_nits", "210"}, {"Input", "prompt_style", "4"}, {"Input", "stick_deadzone", "0.2"},
    {"Quality", "shadow_scale", "8"}, {"Input", "console_layout", "0"}, {"Quality", "post_aa", "1"}, {"Display", "frame_decouple", "1"},
    {"Content", "ps2_roster", "0"}, {"Content", "ps2_content", "3"}, {"Content", "ps2_select_all", "1"}, {"Display", "frame_interp", "2"},
    {"Content", "ps2_maps", "1"}, {"Quality", "bloom_strength", "1.25"}, {"Quality", "bloom_threshold", "0.35"}, {"HDR", "hdr_highlight_strength", "2"},
    {"Quality", "texture_replace", "0"}, {"Quality", "texture_replace_log", "1"}, {"Quality", "renbu_aura", "2"}, {"Quality", "crowd_detail", "1"},
    {"Quality", "fog_scale", "1.7"}, {"Quality", "movie_filter", "0"}, {"Quality", "movie_sharpness", "0.3"}, {"Quality", "shadow_stable", "0"},
    {"Audio", "voice_language", "1"}, {"Quality", "musou_glow", "1"}, {"Quality", "tome_aura", "3"}, {"Gameplay", "renbu_mode", "0"},
    {"Menu", "menu_pause", "1"}, {"Display", "fov_scale", "1.1"}, {"Display", "hud_mode", "1"}, {"Display", "keep_life_bars", "0"},
    {"Menu", "menu_position", "1"}, {"Display", "high_refresh", "100"}, {"Loading", "fast_loading", "0"}, {"Display", "fast_buffer_locks", "0"},
    {"Display", "unpin_main_thread", "0"}, {"Quality", "scene_msaa", "4"}, {"Content", "menghuo", "1"},
    {"Content", "menghuo_unlock_in_battle", "1"}, {"Content", "orochi", "1"}, {"Content", "jiangwei", "1"},
    {"Content", "daqiao", "1"}, {"Content", "extra_outfits", "1"}, {"Content", "outfit_unlock", "2"}, {"Quality", "evolved_aura", "3"},
    {"Quality", "evolved_aura_when", "1"}, {"Tests", "test_orochi_chain", "1"}, {"Tests", "test_true_horse", "1"}, {"Tests", "test_mythic_weapon", "1"}};

std::wstring IniPath() { return config::GameDir() + L"dw6overhaul.ini"; }
std::string IniValue(const char* section, const char* key) {
  wchar_t out[64];
  GetPrivateProfileStringW(Wide(section).c_str(), Wide(key).c_str(), L"", out, 64, IniPath().c_str());
  std::string s;
  for (const wchar_t* p = out; *p; ++p) s.push_back(static_cast<char>(*p));
  return s;
}

void IniChecks() {
  {
    std::ofstream f(IniPath(), std::ios::binary);
    std::string section;
    for (const Old& o : kOld) {  // a section can come twice: the first one counts, so each once, with all its keys
      if (section.find(std::string("[") + o.section + "]") != std::string::npos) continue;
      section += std::string("[") + o.section + "]";
      f << "[" << o.section << "]\r\n";
      for (const Old& p : kOld)
        if (!std::strcmp(p.section, o.section)) f << p.key << "=" << p.value << "\r\n";
    }
    f << "[Debug]\r\nframe_stats=2\r\n";
  }
  config::Load();
  for (const Old& o : kOld) {
    config::Limits limits = {};
    Check(config::Find(o.key, &limits), std::string("ini: the key is known: ") + o.key);
    Check(std::fabs(config::Value(o.key) - std::atof(o.value)) < 1e-6 * std::max(1.0, std::atof(o.value)), std::string("ini: read: ") + o.key);
    if (std::strcmp(o.key, "width") && std::strcmp(o.key, "height"))
      Check(std::fabs(limits.def - std::atof(o.value)) > 1e-6, std::string("ini: the test value is not the default: ") + o.key);
  }
  config::Save();
  for (const Old& o : kOld) Check(IniValue(o.section, o.key) == o.value, std::string("ini: written as it was: ") + o.key);
  Check(IniValue("Debug", "frame_stats") == "2", "ini: a key the menu does not know stays");
  {
    std::ofstream f(IniPath(), std::ios::binary);
    f << "[Debug]\r\nofficer_slot42=1\r\n";
  }
  config::Load();
  Check(config::Get().menghuo == 1, "ini: Meng Huo's old switch still counts");
  DeleteFileW(IniPath().c_str());
}

void TableChecks() {
  std::set<std::string> keys;
  for (const Item& item : menu::Items()) {
    const std::string key = item.key, help = item.help ? item.help : "";
    config::Limits limits = {};
    Check(config::Find(item.key, &limits), key + " is in the ini");
    Check(keys.insert(key).second, key + " is there once");
    Check(help.size() >= 40 && help.size() <= menu::kLongestHelp && help.back() == '.', key + " has a help text of the right length: " + std::to_string(help.size()));
    if (item.choices.empty()) {
      Check(item.step > 0 && item.min < item.max && item.min >= limits.lo - 1e-6 && item.max <= limits.hi + 1e-6 && item.format, key + ": range");
      Check(limits.def >= item.min - 1e-6 && limits.def <= item.max + 1e-6, key + ": the default is in the range");
    } else {
      Check(menu::Index(item, menu::Default(item)) >= 0, key + ": the default is a choice");
      for (const menu::Choice& c : item.choices) Check(c.value >= limits.lo && c.value <= limits.hi, key + ": a choice the ini takes");
    }
    if (item.advanced) Check(std::string(item.section) == "Advanced", key + ": section");
  }
  for (const char* key : kGone) {
    config::Limits limits = {};
    Check(!keys.contains(key), std::string("not in the menu: ") + key);
    Check(config::Find(key, &limits), std::string("still in the ini: ") + key);
  }
}

// Everything written in the last frame is as large as meant, inside the menu, and on top of nothing else.
void LookChecks(const std::string& where) {
  const Layout l = Place(ImVec2(static_cast<float>(g_w), static_cast<float>(g_h)), config::Get());
  static std::set<std::string> told;
  const auto fail = [&](const std::string& what) {
    ++g_failed;
    if (told.insert(what).second && told.size() < 40) std::printf("FAIL  %s: %s\n", where.c_str(), what.c_str());
  };
  g_checks += 3;
  for (size_t i = 0; i < g_texts.size(); ++i) {
    const Written& a = g_texts[i];
    // The fonts that stand in for missing ones are wider: their text may shrink more, but must stay readable.
    if (a.shrunk < (g_fonts ? 0.65f : 0.88f) || a.size < (g_fonts ? 8 : 10)) fail("\"" + a.text + "\" is small: " + std::to_string(a.shrunk) + ", " + std::to_string(a.size) + " px");
    if (a.a.x < (a.b.y < l.line ? l.x0 : l.bow.At((a.a.y + a.b.y) / 2)) || a.b.x > l.x1 + 0.5f || a.a.y < l.y0 || a.b.y > l.y1) fail("\"" + a.text + "\" is outside the menu");
    for (size_t k = i + 1; k < g_texts.size(); ++k) {
      const Written& b = g_texts[k];
      if (a.a.x + 1 < b.b.x && b.a.x + 1 < a.b.x && a.a.y + 1 < b.b.y && b.a.y + 1 < a.b.y) fail("\"" + a.text + "\" is over \"" + b.text + "\"");
    }
  }
}
bool Shows(const std::string& text) {
  std::string all;
  for (const Written& w : g_texts) all += w.text + (w.text.ends_with(' ') ? "" : " ");
  return all.find(text) != std::string::npos;
}

// Every page at every size and in every place, with the focus on every row, and with every value a setting can have.
struct Size {
  UINT w, h;
};
void ToastChecks() {
  g_rtss = true;  // the message about it comes once, long after the start
  for (int i = 0; i < 1200 && !Shows("RivaTuner"); ++i) Frames(1);
  Check(Shows("its Framerate limit to 0.") && g_texts.size() == 3, "the message about RivaTuner");
  for (const Written& w : g_texts) Check(w.a.x > 0 && w.b.x < g_w / 2.f && w.shrunk == 1, "in the corner, as large as meant");
  // The longest message of the challenges: Lu Bu at Hu Lao Gate, for the horse and the weapon.
  std::string text;
  for (size_t i = 0; i < game::ChallengeCount(); ++i)
    if (const auto& c = game::ChallengeAt(i); c.officer == 16) text += (text.empty() ? "Challenge: " : "\nChallenge: ") + std::string(c.stage) + "\nattack 120, seven attributes\nOn Chaos you get the stronger one: attack 150, eight attributes\n" + game::Conditions(c);
  const UINT w = g_w, h = g_h;
  g_w = 1280, g_h = 720;
  Toast("%s", text.c_str());
  Frames(60 * 14);
  Check(text.size() < 1000 && Shows("before you go near Cao Cao"), "the longest message, still there after 14 seconds");
  for (const Written& t : g_texts) Check(t.a.x > 0 && t.b.x < g_w * 0.6f && t.b.y < g_h * 0.8f, "it fits: " + t.text);
  g_w = w, g_h = h;
  g_toast_until = 0;
}
void PageChecks(std::initializer_list<Size> sizes) {
  int shown = 0;
  for (const Size size : sizes)
    for (int place = 0; place < 3; ++place)
      for (int state = 0; state < 4; ++state) {
        g_w = size.w, g_h = size.h;
        for (const Item& item : menu::Items()) config::Set(item.key, menu::Default(item));
        config::Set("menu_position", place);
        // 0: as installed by most, 1: everything runs, 2: everything has something to say, 3: another keyboard, other icons
        g_addon = state == 1 || state == 2, g_windows_hdr = state != 2, g_rtss = state == 2, g_evolved = state == 0 ? 0 : 41;
        g_refresh_status = state == 1 ? 4 : state == 2 ? 3 : 1, g_unfolded = state > 0;
        config::Set("extra_outfits", state != 3), config::Set("hdr_enabled", state == 1), config::Set("scene_msaa", state == 2 ? 8 : 0);
        // Challenges: everything won, a part, nothing, and few there.
        g_mythic.clear(), g_ps2 = state != 3, g_missing = state == 3 ? 42 : -1;
        for (int o = 0; o < 51 && state < 2; ++o) if (state == 0 || o % 3) g_mythic[o] = o % 3 == 1 ? 120 : 150;
        config::Set("challenges", state == 1), menu::Challenges(true);
        config::Set("fps_limit", state == 2 ? 30 : 0), config::Set("window_mode", state == 2 ? 0 : 1), config::Set("hud_mode", state == 3);
        g_style = state == 0 ? gfx::prompts::Active::Xbox : state == 1 ? gfx::prompts::Active::PlayStation : state == 2 ? gfx::prompts::Active::Nintendo : gfx::prompts::Active::Keyboard;
        const auto at = [&] { return std::to_string(g_w) + "x" + std::to_string(g_h) + " position " + std::to_string(place) + " state " + std::to_string(state) + " " + menu::kPageNames[g_page] + " " + Focused(); };
        Open();
        for (int page = 0; page < menu::kPageCount; ++page) {
          TurnPage(page);
          Frames(1);
          const Focus first = g_focus;
          do {
            Frames(1);
            LookChecks(at());
            const std::string name = g_focus.kind == RowKind::kInfo ? Capitals(menu::Challenges()[g_focus.info].officer) : g_focus.kind == RowKind::kFold ? "ADVANCED" : g_focus.kind == RowKind::kDefault ? "DEFAULT" : g_focus.kind == RowKind::kRestart ? "RESTART THE GAME" : Capitals(g_focus.item->label);
            Check(std::any_of(g_texts.begin(), g_texts.end(), [&](const Written& w) { return w.text == name; }), at() + ": the row is shown");
            ++shown;
            if (g_focus.kind == RowKind::kInfo) {
              const menu::Challenge& c = menu::Challenges()[g_focus.info];
              for (const std::string& t : {c.help, c.note}) Check(Shows(t.substr(t.size() - 12)), at() + ": all of the explanation is shown");
            }
            if (g_focus.item) {
              const Item& item = *g_focus.item;
              Check(Shows(std::string(item.help).substr(std::strlen(item.help) - 12)), at() + ": all of the help is shown");
              const float before = menu::Value(item);
              if (std::strcmp(item.key, "menu_position") && std::strcmp(item.key, "hud_mode")) {
                std::vector<float> values = {item.min, item.max};
                for (const menu::Choice& c : item.choices) values.push_back(c.value);
                if (!std::strcmp(item.key, "high_refresh")) values = {0, 1, 100, 1000};
                for (const float v : values) {
                  config::Set(item.key, v);
                  Frames(1);
                  LookChecks(at() + "=" + menu::Shown(item, v));
                }
              }
              config::Set(item.key, before);
            }
            const std::vector<Row> rows = RowsOf(static_cast<menu::Page>(g_page), Place(ImGui::GetIO().DisplaySize, config::Get()), config::Get());
            MoveFocus(rows, 1);
          } while (!(g_focus == first));
          g_ask = false;
        }
        SetOpen(false);
        Frames(2);
      }
  std::printf("%d rows looked at\n", shown);
  g_addon = g_windows_hdr = true, g_rtss = false, g_evolved = 41, g_refresh_status = 0, g_unfolded = false, g_style = gfx::prompts::Active::Xbox;
  g_w = 1920, g_h = 1080;
  for (const Item& item : menu::Items()) config::Set(item.key, menu::Default(item));
  config::Set("extra_outfits", 1);
}

// The last page: every rule of the table, nothing that can be changed.
void ChallengeChecks() {
  const auto& all = menu::Challenges(true);
  std::set<std::pair<int, int>> rewards;
  for (size_t i = 0; i < game::ChallengeCount(); ++i) {
    const game::Challenge& c = game::ChallengeAt(i);
    rewards.insert({c.horse, c.horse ? 0 : c.officer});
    for (size_t k = 0; k < i; ++k)
      Check(!c.horse || game::ChallengeAt(k).horse != c.horse || game::Conditions(game::ChallengeAt(k)) == game::Conditions(c), "one horse, one set of conditions");
  }
  Check(all.size() == rewards.size() && Focused() == "(challenge " + std::to_string(all.size() - 1) + ")", "up from the first challenge goes to the last");
  for (const menu::Challenge& c : all) Check(c.help.size() <= menu::kLongestHelp && c.help.find('\n') == std::string::npos && c.help.ends_with("."), "challenge: " + c.name + ": " + c.help);
  const DW6OV_Settings before = config::Get();
  for (const auto button : {gamepad::kA, gamepad::kX, gamepad::kLeft, gamepad::kRight}) Press(button);
  Check(!std::memcmp(&before, &config::Get(), sizeof before) && g_open, "no button changes anything there");
  const auto of = [&](const char* officer) { return std::find_if(all.begin(), all.end(), [&](const menu::Challenge& c) { return c.officer == officer && std::string(c.section) == "Mythic weapons"; }); };
  g_mythic = {{16, 120}, {3, 150}}, menu::Challenges(true);
  const auto lubu = of("Lu Bu"), liao = of("Zhang Liao"), dun = of("Xiahou Dun");
  Check(lubu->state == "Master" && !lubu->won && liao->state == "Chaos" && liao->won && dun->state == "Not yet" && !dun->won, "challenges: what is won");
  std::printf("%s\n%s\n%s\n", lubu->name.c_str(), lubu->help.c_str(), lubu->note.c_str());
  const auto frost = std::find_if(all.begin(), all.end(), [](const menu::Challenge& c) { return c.battle == "3 officers"; });
  Check(frost != all.end() && frost->officer.starts_with("True ") && frost->name == frost->officer, "challenges: one row for the horse of three officers");
  Check(frost != all.end() && frost->state == "Master" && !frost->won && frost->note.find("Chaos: 600 in every stat") != std::string::npos, "challenges: the horse of Master is not the best one");
  if (frost != all.end()) std::printf("%s\n%s\n", frost->name.c_str(), frost->help.c_str());
  Check(of("Cao Pi")->battle == "Xu Chang, Cao Pi" && of("Cao Pi")->help.find("also be won in Han Zhong, side: Wei") != std::string::npos, "challenges: the PS2 battle first");
  std::printf("%s\n", of("Cao Pi")->help.c_str());
  g_ps2 = false, g_missing = 42, menu::Challenges(true);
  Check(of("Cao Pi")->battle == "Han Zhong, Wei" && of("Cao Pi")->help.find("also be won") == std::string::npos, "challenges: without the PS2 stages the other one");
  Check(std::none_of(all.begin(), all.end(), [](const menu::Challenge& c) { return c.officer == "Orochi" || c.battle.starts_with("Ru Xu Kou"); }), "challenges: only what is installed");
  g_ps2 = true, g_missing = -1, g_mythic.clear(), menu::Challenges(true);
  Frames(2);
}

void UseChecks() {
  Frames(2);
  Check(!g_open && !BlocksInput(), "closed at first");
  Press(gamepad::kLS), Press(gamepad::kRS);
  Check(!g_open, "one stick click does not open it");
  g_battle = true;
  config::Set("menu_pause", 1);
  g_pads[0].buttons = gamepad::kLS | gamepad::kRS;
  Frames(1);
  Check(g_open && BlocksInput() && g_paused, "L3+R3 opens it, keeps input from the game and holds the battle");
  g_pads[0].buttons = 0;
  Frames(20);
  config::Set("menu_pause", 0);

  config::Set("extra_outfits", 1);

  // With the pad alone, every setting is reached, changed and put back.
  std::set<std::string> reached;
  std::map<std::string, int> page_of;
  g_page = 0, g_focus = {}, g_follow = true;
  config::Set("hdr_enabled", 1);
  Frames(2);
  for (int page = 0; page < menu::kPageCount; ++page) {
    Check(g_page == page, "RB goes to page " + std::to_string(page));
    const std::string first = Focused();
    for (int i = 0; i < 120; ++i) {
      if (Focused() == "(advanced)" && !g_unfolded) {
        Press(gamepad::kA);
        Check(g_unfolded, "A unfolds the advanced settings");
      }
      if (const Item* item = g_focus.item) {
        reached.insert(item->key), page_of[item->key] = page;
        const float before = menu::Value(*item);
        const bool at_end = menu::Step(*item, before, 1) == before;
        Press(at_end ? gamepad::kLeft : gamepad::kRight);
        Check(menu::Value(*item) != before, std::string("left/right changes ") + item->key);
        Press(gamepad::kX);
        Check(menu::Value(*item) == menu::Default(*item), std::string("X puts back ") + item->key);
        if (!std::strcmp(item->key, "menu_position")) Frames(3), Check(g_focus.item == item, "the focus stays when the menu changes sides");
        config::Set(item->key, before);
        if (!item->choices.empty()) {
          for (size_t k = 0; k < item->choices.size(); ++k) Press(gamepad::kA);
          Check(menu::Value(*item) == before, std::string("A goes round the choices of ") + item->key);
        }
      }
      Press(gamepad::kDown);
      if (Focused() == first) break;
    }
    Check(Focused() == first, "down ends at the first row again: " + std::string(menu::kPageNames[page]));
    Press(gamepad::kUp);
    if (page == static_cast<int>(menu::Page::kChallenges)) ChallengeChecks();
    else Check(Focused() == "(default)", "up from the first row goes to the last");
    Press(gamepad::kRB);
  }
  Check(g_page == 0, "RB goes round");
  Press(gamepad::kLB);
  Check(g_page == menu::kPageCount - 1, "LB too");
  for (const Item& item : menu::Items())
    Check(reached.contains(item.key) && page_of[item.key] == static_cast<int>(item.page), std::string("the pad reaches ") + item.key);
  for (const char* key : kGone) Check(!reached.contains(key), std::string("the pad finds no ") + key);

  // The whole page back to its defaults: asks first, and leaves the other pages alone.
  TurnPage(2);
  config::Set("renbu_mode", 0), config::Set("tome_aura", 4), config::Set("fov_scale", 1.2);
  Frames(2);
  Press(gamepad::kUp);
  Press(gamepad::kA);
  Check(config::Get().tome_aura == 4 && Shows("Press again"), "Default asks first");
  Press(gamepad::kB);
  Check(g_open && !g_ask && config::Get().tome_aura == 4, "B answers no, and the menu stays open");
  Press(gamepad::kA), Press(gamepad::kA);
  config::Set("extra_outfits", 0), config::Set("evolved_aura_when", 0);
  const float when = menu::Default(*Find("evolved_aura_when"));
  config::Set("evolved_aura_when", when ? 0 : 1);
  Press(gamepad::kA), Press(gamepad::kA);
  Check(static_cast<float>(config::Get().evolved_aura_when) == when, "a grey setting is reset with its page, as the explanation says");
  config::Set("extra_outfits", 1);
  Check(config::Get().tome_aura == 1 && config::Get().renbu_mode == 1 && std::fabs(config::Get().fov_scale - 1.2f) < 1e-4f, "twice: this page is reset, others are not");
  config::Set("fov_scale", 1);

  // What cannot be changed now says why, and does not change.
  g_addon = false;
  TurnPage(1);
  g_focus = {RowKind::kItem, Find("bloom_strength")}, g_follow = true;
  Frames(2);
  const float bloom = config::Get().bloom_strength;
  Press(gamepad::kRight), Press(gamepad::kA), Press(gamepad::kX);
  Check(config::Get().bloom_strength == bloom && Shows("Needs the HDR add-on"), "without the add-on bloom is grey and says why");
  g_addon = true;

  // What waits for the next start is marked, until it is as it was.
  g_focus = {RowKind::kItem, Find("shadow_scale")}, g_follow = true;
  Frames(2);
  Check(Shows("next start") && !Shows("restart"), "a setting for the next start is marked");
  Press(gamepad::kRight);
  Check(Shows("restart"), "once changed it says restart");
  Press(gamepad::kX);
  Check(!Shows("restart"), "changed back, it does not");

  // The button to restart: under what waits for it, asks once, and says when it did not work.
  TurnPage(2);
  g_focus = {RowKind::kItem, Find("voice_language")}, g_follow = true;
  Frames(2);
  Check(!Shows("RESTART THE GAME"), "nothing waits: no button to restart");
  Press(gamepad::kRight), Press(gamepad::kDown);
  Check(Focused() == "(restart)" && config::Get().voice_language == 1, "changed, the button is right under it");
  Press(gamepad::kA);
  Check(g_open && !g_restarts && Shows("Press again to restart"), "it asks first");
  Press(gamepad::kB);
  Check(g_open && !g_ask && !g_restarts, "B answers no");
  Press(gamepad::kA), Press(gamepad::kUp), Press(gamepad::kDown), Press(gamepad::kA);
  Check(!g_restarts, "going away answers no too");
  g_can_restart = false;
  Press(gamepad::kA);
  Check(g_restarts == 1 && g_open && !g_restarting && Shows("could not be started again"), "it did not work: the game goes on and says so");
  g_toast_until = 0, g_can_restart = true;
  Press(gamepad::kA), Press(gamepad::kA);
  Check(g_restarts == 2 && g_restarting && !g_open && IniValue("Audio", "voice_language") == "1", "twice: saved, closed, and the other copy waits");
  g_restarting = false;
  Open();
  config::Set("voice_language", 0);
  Frames(2);
  Check(!Shows("RESTART THE GAME"), "changed back, the button goes");
  TurnPage(1);

  // A number: held, it gets faster; at its end it stays. A value of the player's between two steps goes to the next one.
  TurnPage(0);
  g_focus = {RowKind::kItem, Find("fov_scale")}, g_follow = true;
  config::Set("fov_scale", 1.02);
  Frames(2);
  Press(gamepad::kRight);
  Check(std::fabs(config::Get().fov_scale - 1.05f) < 1e-4f, "from 1.02 right goes to 1.05");
  Press(gamepad::kRight, 200);
  Check(std::fabs(config::Get().fov_scale - 1.5f) < 1e-4f, "held, to the end");
  config::Set("fov_scale", 1);
  config::Set("high_refresh", 100);
  g_focus = {RowKind::kItem, Find("high_refresh")};
  Frames(2);
  Check(Shows("100 FPS"), "a rate from the ini that is not in the list is shown as it is");
  Press(gamepad::kRight);
  Check(config::Get().high_refresh == 120, "and right goes to the next one in the list");
  config::Set("high_refresh", 1);

  // The stick, and the lines about the evolved outfits.
  TurnPage(2);
  g_focus = {RowKind::kItem, Find("evolved_aura")}, g_follow = true;
  config::Set("evolved_aura_when", 0);
  Frames(2);
  g_pads[0].ly = 0.9f, g_pads[0].lx = 0.4f;
  Frames(2);
  g_pads[0].ly = g_pads[0].lx = 0;
  Frames(2);
  Check(Focused() == "evolved_aura_when" && config::Get().evolved_aura_when == 0, "the stick moves the focus and changes nothing");
  Check(Shows("Installed for 41 officers."), "evolved outfits: how many officers have one");
  g_evolved = 0;
  Frames(1);
  Check(Shows("No evolved outfit is installed."), "evolved outfits: says so when there is none");
  g_evolved = 41;

  // Saved half a second after the last change, and at once when it closes.
  Press(gamepad::kRight);
  Check(IniValue("Quality", "evolved_aura_when") != "1", "not saved at every step");
  Frames(40);
  Check(IniValue("Quality", "evolved_aura_when") == "1", "saved a moment later");
  Press(gamepad::kLeft);
  g_pads[0].buttons = gamepad::kB;
  Frames(1);
  Check(!g_open && BlocksInput() && IniValue("Quality", "evolved_aura_when") == "0", "B closes and saves; the game does not see the press");
  Frames(3);
  Check(BlocksInput() && !g_paused, "nor while it is held");
  g_pads[0].buttons = 0;
  Frames(1);
  Check(!BlocksInput(), "released, the game has its input back");
  g_toast_until = 0;
  Frames(1);
  Check(!g_drew, "closed, nothing is drawn");

  // Keyboard.
  Key(VK_F10);
  Check(g_open && g_page == 2 && Focused() == "evolved_aura_when", "F10 opens it where it was left");
  Key(VK_NEXT);
  Check(g_page == 3, "PgDn");
  Key(VK_PRIOR);
  Check(g_page == 2, "PgUp");
  Key(VK_DOWN), Key(VK_RIGHT);
  Check(Focused() == "keep_life_bars" && config::Get().keep_life_bars == 0, "arrows");
  Key(VK_DELETE);
  Check(config::Get().keep_life_bars == 1, "Del puts it back");
  Key(VK_RETURN);
  Check(config::Get().keep_life_bars == 0, "Enter takes the next choice");
  Key(VK_DELETE);
  Key(VK_ESCAPE);
  Check(!g_open, "Esc closes it");
  Key(VK_F10), Key(VK_F10);
  Check(!g_open, "F10 closes it too");
  Press(gamepad::kLS | gamepad::kRS), Press(gamepad::kStart);
  Check(!g_open, "and Start");

  // Mouse.
  Open();
  ImGuiIO& io = ImGui::GetIO();
  const auto move = [&](ImVec2 to) {
    g_mouse_used = true;
    io.AddMousePosEvent(to.x, to.y);
    Frames(2);
  };
  const auto click = [&](ImVec2 to) {
    move(to);
    io.AddMouseButtonEvent(0, true);
    Frames(1);
    io.AddMouseButtonEvent(0, false);
    Frames(2);
  };
  const auto where = [&](const std::string& text) {
    for (const Written& w : g_texts)
      if (w.text == text) return ImVec2((w.a.x + w.b.x) / 2, (w.a.y + w.b.y) / 2);
    Check(false, "on the page: " + text);
    return ImVec2(-1, -1);
  };
  click(where("GRAPHICS"));
  Check(g_page == 1, "mouse: a page's name");
  move(where("STABLE SHADOWS"));
  Check(Focused() == "shadow_stable", "mouse: the row under it has the focus");
  click(where("FXAA"));
  Check(config::Get().post_aa == 1 && Focused() == "post_aa", "mouse: a choice");
  config::Set("post_aa", 2);
  const Layout l = Place(io.DisplaySize, config::Get());
  move(ImVec2(l.value + 2, where("FOG DISTANCE").y));
  io.AddMouseButtonEvent(0, true);
  Frames(2);
  Check(config::Get().fog_scale == 1, "mouse: the start of the blocks is the lowest value");
  io.AddMousePosEvent(l.right, 5);
  Frames(2);
  Check(config::Get().fog_scale == 3, "mouse: pulled to the right it is the highest, also beside the row");
  io.AddMouseButtonEvent(0, false);
  Frames(1);
  const size_t top = g_top;
  move(where("FOG DISTANCE"));
  io.AddMouseWheelEvent(0, -1);
  Frames(2);
  Check(g_top > top, "mouse: the wheel scrolls");
  click(where("Back"));
  Check(!g_open, "mouse: Back closes it");
  move(ImVec2(-FLT_MAX, -FLT_MAX));

  // Nothing opens while ReShade's own menu is open.
  DW6OV_SetMenuOpen(1);
  Press(gamepad::kLS | gamepad::kRS);
  Check(!g_open && BlocksInput(), "not over ReShade's menu");
  DW6OV_SetMenuOpen(0);
  Frames(2);
  Check(!BlocksInput(), "closed again");
  Check(DW6OV_PollMenuChord() == 0, "the old question of the add-on");
}

// The settings page of the HDR add-on has the same settings, each on the same page.
void AddonChecks(const char* path) {
  std::ifstream f(path, std::ios::binary);
  std::stringstream all;
  all << f.rdbuf();
  const std::string text = all.str();
  Check(text.size() > 1000, "the add-on's source is there");
  for (const Item& item : menu::Items()) {
    if (!std::strcmp(item.key, "menu_pause")) continue;  // it is about this menu, and the add-on never had it
    const std::string key = "\"" + std::string(item.key) + "\"";
    const size_t at = text.find("Forward(" + key), from = text.rfind(".key =", at);
    Check(at != std::string::npos && from != std::string::npos, std::string("add-on: has ") + item.key);
    if (at == std::string::npos || from == std::string::npos) continue;
    const std::string setting = text.substr(from, at - from), page = menu::kPageNames[static_cast<int>(item.page)];
    Check(setting.find(".label = \"" + std::string(item.label) + "\"") != std::string::npos, std::string("add-on: the same name: ") + item.key);
    Check(setting.find(".section = \"" + page + "\"") != std::string::npos || setting.find(".section = \"" + page + ": ") != std::string::npos,
          std::string("add-on: on the same page: ") + item.key);
  }
  for (const char* key : kGone) Check(text.find("\"" + std::string(key) + "\"") == std::string::npos && text.find("ov_" + std::string(key) + "\"") == std::string::npos, std::string("add-on: has no ") + key);
}

void Checks(const char* addon) {
  IniChecks();
  Start();
  TableChecks();
  Frames(2);
  Check(g_drew && Shows("L3 + R3") && Shows("DYNASTY WARRIORS 6"), "the banner at the start");
  Frames(28);
  for (const UINT width : {1280u, 1920u, 3840u, 5120u}) {
    g_w = width, g_h = width == 5120 ? 1440 : width * 9 / 16;
    Frames(2);
    for (const Written& w : g_texts) Check(w.a.x > 0 && w.b.x < g_w * 0.65f && w.shrunk == 1, "the banner's words are whole");
  }
  g_w = 1920, g_h = 1080;
  Toast("below");
  Frames(1);
  float banner_end = 0, toast_top = 0;
  for (const Written& w : g_texts) (w.text == "below" ? toast_top : banner_end) = w.text == "below" ? w.a.y : std::max(banner_end, w.b.y);
  Check(toast_top > banner_end && banner_end > 0, "a message during the banner is below it");
  g_toast_until = 0;
  Frames(520);
  Check(!g_drew && g_banner_from == kNoBanner, "the banner goes by itself");
  g_banner_from = kBannerNext;
  Frames(40);
  Open();
  Frames(1);
  Check(!Shows("L3 + R3"), "opening the menu ends the banner");
  Press(gamepad::kB);
  Frames(2);
  Check(!g_drew, "and it does not come back");
  UseChecks();
  g_toast_until = 0;
  const auto from = std::chrono::steady_clock::now();
  ToastChecks();
  PageChecks({{1280, 720}, {1280, 800}, {1920, 1080}, {3440, 1440}, {3840, 2160}, {5120, 1440}, {5120, 2880}});
  std::printf("%.1f s for the pages\n", std::chrono::duration<double>(std::chrono::steady_clock::now() - from).count());
  Open();
  const auto t0 = std::chrono::steady_clock::now();
  Frames(300);
  const auto t1 = std::chrono::steady_clock::now();
  Press(gamepad::kB);
  const auto t2 = std::chrono::steady_clock::now();
  Frames(3000);
  const auto t3 = std::chrono::steady_clock::now();
  std::printf("a frame on the processor: open %.3f ms, closed %.4f ms\n", std::chrono::duration<double, std::milli>(t1 - t0).count() / 300,
              std::chrono::duration<double, std::milli>(t3 - t2).count() / 3000);
  if (addon) AddonChecks(addon);
  // On a PC without the fonts.
  for (g_fonts = 1; g_fonts <= 2; ++g_fonts) {
    std::printf(g_fonts == 1 ? "with the replacement fonts: " : "with ImGui's own font: ");
    Start();
    g_banner_from = kNoBanner;
    PageChecks({{1280, 720}, {1280, 800}, {1920, 1080}});
  }
  g_fonts = 0;
  DeleteFileW(IniPath().c_str());
}

#ifdef MENU_TEST_DEVICE
void DeviceChecks() {
  HWND window = CreateWindowA("STATIC", "", WS_OVERLAPPEDWINDOW, 0, 0, 640, 480, nullptr, nullptr, nullptr, nullptr);
  IDirect3D9* d3d = Direct3DCreate9(D3D_SDK_VERSION);
  D3DPRESENT_PARAMETERS pp = {};
  pp.BackBufferFormat = D3DFMT_X8R8G8B8, pp.BackBufferCount = 1, pp.SwapEffect = D3DSWAPEFFECT_DISCARD, pp.Windowed = TRUE;
  pp.hDeviceWindow = window, pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
  pp.BackBufferWidth = g_w = 1280, pp.BackBufferHeight = g_h = 720;
  IDirect3DDevice9* dev = nullptr;
  if (!d3d || FAILED(d3d->CreateDevice(0, D3DDEVTYPE_HAL, window, D3DCREATE_HARDWARE_VERTEXPROCESSING, &pp, &dev))) {
    std::printf("no Direct3D 9 device here\n");
    return;
  }
  const auto frame = [&](bool look, const std::string& what) {
    dev->Clear(0, nullptr, D3DCLEAR_TARGET, 0xFF4A5A60, 1, 0);
    dev->SetRenderState(D3DRS_ALPHABLENDENABLE, FALSE), dev->SetRenderState(D3DRS_CULLMODE, D3DCULL_CW);
    OnPresent(dev, window);
    DWORD blend = 1, cull = 0;
    dev->GetRenderState(D3DRS_ALPHABLENDENABLE, &blend), dev->GetRenderState(D3DRS_CULLMODE, &cull);
    Check(blend == FALSE && cull == D3DCULL_CW, what + ": the game's state is put back");
    if (!look) return;
    Background({});
    Rasterise();
    IDirect3DSurface9 *bb = nullptr, *sys = nullptr;
    dev->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb);
    dev->CreateOffscreenPlainSurface(g_w, g_h, D3DFMT_X8R8G8B8, D3DPOOL_SYSTEMMEM, &sys, nullptr);
    D3DLOCKED_RECT r = {};
    double off = 0, drawn = 0;
    if (SUCCEEDED(dev->GetRenderTargetData(bb, sys)) && SUCCEEDED(sys->LockRect(&r, nullptr, D3DLOCK_READONLY)))
      for (UINT y = 0; y < g_h; ++y)
        for (UINT x = 0; x < g_w; ++x) {
          const uint32_t p = reinterpret_cast<const uint32_t*>(static_cast<const char*>(r.pBits) + y * r.Pitch)[x], q = g_px[y * g_w + x];
          for (int k = 0; k < 24; k += 8) off += std::abs(static_cast<int>((p >> k) & 255) - static_cast<int>((q >> k) & 255));
          drawn += (p & 0xFFFFFF) != 0x4A5A60;
        }
    sys->Release(), bb->Release();
    off /= 3.0 * g_w * g_h, drawn /= static_cast<double>(g_w) * g_h;
    std::printf("%s: %.2f of 255 off on average, %.0f %% of the screen drawn on\n", what.c_str(), off, drawn * 100);
    Check(drawn > 0.25 && off < 1.0, what + ": the card draws what the pictures show");
  };
  config::Load();
  g_pads[0].connected = true;
  frame(false, "first frame");
  SetOpen(true);
  for (const Size size : {Size{1280, 720}, Size{1920, 1080}, Size{1280, 720}}) {
    if (size.w != g_w) {
      OnBeforeReset();
      pp.BackBufferWidth = g_w = size.w, pp.BackBufferHeight = g_h = size.h;
      const HRESULT hr = dev->Reset(&pp);
      Check(SUCCEEDED(hr), "the device can be reset with the menu open");
      OnAfterReset(dev);
    }
    for (int page = 0; page < 2; ++page) {
      TurnPage(page);
      for (int i = 0; i < 20; ++i) frame(false, "a frame"), Sleep(12);
      frame(true, std::to_string(g_w) + "x" + std::to_string(g_h) + " " + menu::kPageNames[page]);
    }
  }
  OnBeforeReset();
  dev->Release(), d3d->Release();
  DestroyWindow(window);
  DeleteFileW(IniPath().c_str());
}
#endif

int Pictures(int argc, char** argv) {
  const std::string to = argv[2];
  const Image back = Read(argv[3]);
  static const char* const kPlaces[] = {"centre", "left", "right"};
  Start();
  for (int i = 4; i < argc; ++i) {  // the banner at the start: "1920x1080:banner"
    if (!std::strstr(argv[i], ":banner") || std::sscanf(argv[i], "%ux%u", &g_w, &g_h) != 2) continue;
    Background(back);
    g_banner_from = kBannerNext;
    Frames(60);
    Rasterise();
    const std::string file = to + "\\" + std::string(argv[i], std::strchr(argv[i], ':')) + "_banner.png";
    std::printf("%s %s, %d points\n", Write(file) ? "wrote" : "FAILED", file.c_str(), ImGui::GetDrawData()->TotalVtxCount);
  }
  g_banner_from = kNoBanner;
  config::Set("scene_msaa", 4), config::Set("extra_outfits", 1), config::Set("hdr_enabled", 1);
  for (int i = 4; i < argc; ++i) {
    if (std::strstr(argv[i], ":banner") || std::sscanf(argv[i], "%ux%u", &g_w, &g_h) != 2) continue;
    Background(back);
    const std::vector<uint32_t> clean = g_px;
    const char* only = std::strchr(argv[i], ':');  // 1920x1080:left:Graphics
    for (int place = 0; place < 3; ++place)
      for (int page = 0; page < menu::kPageCount; ++page) {
        if (only && (!std::strstr(only, kPlaces[place]) || (std::strchr(only + 1, ':') && !std::strstr(only, menu::kPageNames[page])))) continue;
        config::Set("menu_position", place);
        // "bare": without the add-on and the evolved outfits
        const bool bare = only && std::strstr(only, "bare");
        g_addon = !bare, g_evolved = bare ? 0 : 41;
        config::Set("hdr_enabled", !bare);
        Open();
        TurnPage(page);
        Frames(3);
        if (page == 2) config::Set("voice_language", 1), g_focus = {RowKind::kItem, Find("voice_language")}, g_follow = true;
        if (page == static_cast<int>(menu::Page::kChallenges)) {
          config::Set("challenges", 1), g_mythic = {{10, 150}, {14, 120}, {16, 120}, {24, 150}};
          const auto& all = menu::Challenges(true);
          const auto lubu = std::find_if(all.begin(), all.end(), [](const menu::Challenge& c) { return c.officer == "Lu Bu"; });
          g_focus = {RowKind::kInfo, nullptr, static_cast<int>(lubu - all.begin())};
          g_follow = true;
        }
        if (page == 1) g_focus = {RowKind::kItem, Find(bare ? "hdr_enabled" : "scene_msaa")}, g_follow = true;
        Frames(3);
        g_px = clean;
        Rasterise();
        const std::string size(argv[i], only ? only - argv[i] : std::strlen(argv[i]));
        const std::string file = to + "\\" + size + "_" + kPlaces[place] + "_" + menu::kPageNames[page] + (bare ? "_bare" : "") + ".png";
        std::printf("%s %s, %d points\n", Write(file) ? "wrote" : "FAILED", file.c_str(), ImGui::GetDrawData()->TotalVtxCount);
      }
  }
  return 0;
}

}  // namespace
}  // namespace dw6::overlay

int main(int argc, char** argv) {
  using namespace dw6::overlay;
#ifdef MENU_TEST_DEVICE
  (void)argc, (void)argv, (void)&Pictures, (void)&Checks;
  DeviceChecks();
#else
  if (argc > 4 && !std::strcmp(argv[1], "pictures")) return Pictures(argc, argv);
  Checks(argc > 1 ? argv[1] : nullptr);
#endif
  std::printf("%d checks, %d failed\n", g_checks, g_failed);
  return g_failed != 0;
}
