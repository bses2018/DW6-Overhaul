// Controller button prompts.
//
// The prompt bars ("Select / Enter / Back") draw key caps from a 1024x1024
// A8R8G8B8 UI atlas (station_e). It holds keyboard caps only, so with a pad
// the game still shows Enter and Esc. Here the atlas is recognised when it is
// bound (size, format and a checksum of the Enter cap), and its Enter, Esc and
// arrow cells are repainted with pad glyphs drawn at runtime, or restored to
// the original caps when the keyboard is in use. The wide Home / End /
// Delete / PgDn caps are 64x32 cells. The screens that read Delete / PgDn
// directly also read the second stick's X: the pause map (FUN_005FA0F0), the
// select screen's model preview (FUN_005a8120) and FUN_005e27c0. controls.cpp
// feeds the pad's right stick to that second stick, so those two caps are
// right-stick left / right everywhere. Home / End depend on the screen. On
// the camp/pause menu's map page (game::PauseMapActive) the map zooms with
// them or the second stick's down / up, so they are stick arrows there.
// Everywhere else (e.g. the Weapons tab) they are the triggers that set the
// same input bits: Home = LT/L2, End = RT/R2 (measured at 0x75BEE8: 0x80 /
// 0x40). The Tab cap (outfit change on the select screen's Models tab) is the
// west face button.
#include "gfx/prompt_glyphs.h"

#include <windows.h>
#include <objidl.h>
#include <gdiplus.h>

#include <array>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <vector>

#include "core/config.h"
#include "core/log.h"
#include "game/game.h"
#include "input/gamepad.h"

namespace dw6::gfx::prompts {
namespace {

enum class Style : int { Keyboard, Xbox, PlayStation, Nintendo };
enum class Glyph {
  Confirm, Back, DpadVertical, DpadHorizontal, DpadAll, StickUp, StickDown, StickLeft, StickRight,
  LT, RT, West, North
};
// Where a cell's glyph applies: always, only on the pause map page, or everywhere but there.
enum class Ctx { Any, Map, NotMap };

struct Cell {
  int x, y;  // top-left of the cell in the atlas
  Glyph glyph;
  int w = 32;  // 32x32 caps; the wide navigation-key caps are 64x32
  Ctx ctx = Ctx::Any;
};
constexpr int kCell = 32;     // cell height, and width of the square cells
constexpr int kMaxW = 64;     // widest cell
// Sprite ids (table 0x712CA8, texture 26 of station_e): Enter 35/36/34, Esc 38/39/37,
// arrows 43/44/42, End 48, Home 47, Delete 45, PgDn 46, Tab 40.
constexpr Cell kCells[] = {
    {936, 648, Glyph::Confirm}, {936, 712, Glyph::Confirm}, {824, 800, Glyph::Confirm},
    {968, 648, Glyph::Back},    {936, 680, Glyph::Back},    {968, 712, Glyph::Back},
    {968, 680, Glyph::DpadHorizontal}, {792, 768, Glyph::DpadVertical}, {792, 800, Glyph::DpadAll},
    {936, 520, Glyph::StickDown, 64, Ctx::Map}, {936, 456, Glyph::StickUp, 64, Ctx::Map},  // Home, End
    {936, 520, Glyph::LT, 64, Ctx::NotMap}, {936, 456, Glyph::RT, 64, Ctx::NotMap},
    {936, 552, Glyph::StickLeft, 64}, {936, 584, Glyph::StickRight, 64},  // Delete, PgDn
    // Face buttons beyond Enter / Esc: Tab = north (Triangle; outfit change on the Models tab, user
    // 2026-12-20), Shift = west (Square; the select screen's model view). 60x32 Shift cap painted 64 wide.
    {992, 776, Glyph::North},  // Tab
    {936, 488, Glyph::West, 64},  // Shift
};
constexpr int kNumCells = static_cast<int>(std::size(kCells));

// Byte sum of the stock Enter cap, x 937..965, y 650..676.
constexpr uint64_t kEnterCapSum = 423654;

// {B6E1F3A0-6C1D-4F57-9A51-0D7E5C3B2A11}: set on textures already examined;
// the value says whether it is the prompt atlas.
const GUID kCheckedGuid = {0xb6e1f3a0, 0x6c1d, 0x4f57, {0x9a, 0x51, 0x0d, 0x7e, 0x5c, 0x3b, 0x2a, 0x11}};

std::atomic<uint32_t> g_keyboard_tick{0};
bool g_have_originals = false;
std::array<std::array<uint32_t, kMaxW * kCell>, kNumCells> g_originals;
std::array<std::array<std::array<uint32_t, kMaxW * kCell>, kNumCells>, 4> g_rendered;
std::array<bool, 4> g_have_rendered{};

// ---- glyph drawing (GDI+, straight-alpha ARGB) ---------------------------------
ULONG_PTR g_gdiplus = 0;

Gdiplus::Color Rgb(uint32_t rgb, BYTE a = 255) {
  return Gdiplus::Color(a, (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255);
}

void DrawFace(Gdiplus::Graphics& g, Style style, bool confirm) {
  using namespace Gdiplus;
  // Disc with a coloured ring and symbol, sized like the game's key caps.
  const RectF disc(3.5f, 2.5f, 25.f, 25.f);
  SolidBrush shadow(Color(110, 0, 0, 0));
  g.FillEllipse(&shadow, RectF(disc.X + 1, disc.Y + 2, disc.Width, disc.Height));
  SolidBrush body(Rgb(0x1E2430, 245));
  g.FillEllipse(&body, disc);
  uint32_t color;
  if (style == Style::PlayStation) color = confirm ? 0x7FB2EC : 0xF06A6A;
  else if (style == Style::Nintendo) color = 0xE8E8E8;
  else color = confirm ? 0x6CCB2C : 0xE5483C;
  Pen ring(Rgb(color), 1.6f);
  g.DrawEllipse(&ring, disc);
  const float cx = disc.X + disc.Width / 2, cy = disc.Y + disc.Height / 2;
  if (style == Style::PlayStation) {
    Pen sym(Rgb(color), 2.4f);
    sym.SetLineCap(LineCapRound, LineCapRound, DashCapRound);
    if (confirm) {  // cross
      const float r = 6.2f;
      g.DrawLine(&sym, cx - r, cy - r, cx + r, cy + r);
      g.DrawLine(&sym, cx - r, cy + r, cx + r, cy - r);
    } else {  // circle
      g.DrawEllipse(&sym, RectF(cx - 6.5f, cy - 6.5f, 13.f, 13.f));
    }
    return;
  }
  // Letter: south button is A on Xbox, B on Nintendo; east is B / A.
  const wchar_t* letter = (style == Style::Nintendo) ? (confirm ? L"B" : L"A") : (confirm ? L"A" : L"B");
  FontFamily family(L"Segoe UI");
  Font font(&family, 15.f, FontStyleBold, UnitPixel);
  StringFormat fmt;
  fmt.SetAlignment(StringAlignmentCenter);
  fmt.SetLineAlignment(StringAlignmentCenter);
  SolidBrush ink(Rgb(color));
  g.DrawString(letter, -1, &font, RectF(disc.X, disc.Y + 0.5f, disc.Width, disc.Height), &fmt, &ink);
}

// West face button (Square / X / Y) or north face button (Triangle / Y / X), centred in a w-wide cell.
void DrawFaceButton(Gdiplus::Graphics& g, Style style, bool north, int w) {
  using namespace Gdiplus;
  const float ox = (w - 32) / 2.f;
  const RectF disc(3.5f + ox, 2.5f, 25.f, 25.f);
  SolidBrush shadow(Color(110, 0, 0, 0));
  g.FillEllipse(&shadow, RectF(disc.X + 1, disc.Y + 2, disc.Width, disc.Height));
  SolidBrush body(Rgb(0x1E2430, 245));
  g.FillEllipse(&body, disc);
  const uint32_t color = style == Style::Nintendo ? 0xE8E8E8
                         : style == Style::PlayStation ? (north ? 0x3EC9A7 : 0xE58BD0)
                         : (north ? 0xF0C419 : 0x3B9BEA);
  Pen ring(Rgb(color), 1.6f);
  g.DrawEllipse(&ring, disc);
  const float cx = disc.X + disc.Width / 2, cy = disc.Y + disc.Height / 2;
  if (style == Style::PlayStation) {
    Pen sym(Rgb(color), 2.4f);
    sym.SetLineJoin(LineJoinRound);
    if (north) {
      const PointF tri[3] = {PointF(cx, cy - 6.5f), PointF(cx + 6.5f, cy + 5.f), PointF(cx - 6.5f, cy + 5.f)};
      g.DrawPolygon(&sym, tri, 3);
    } else {
      g.DrawRectangle(&sym, RectF(cx - 5.5f, cy - 5.5f, 11.f, 11.f));
    }
    return;
  }
  FontFamily family(L"Segoe UI");
  Font font(&family, 15.f, FontStyleBold, UnitPixel);
  StringFormat fmt;
  fmt.SetAlignment(StringAlignmentCenter);
  fmt.SetLineAlignment(StringAlignmentCenter);
  SolidBrush ink(Rgb(color));
  const wchar_t* letter = style == Style::Nintendo ? (north ? L"X" : L"Y") : (north ? L"Y" : L"X");
  g.DrawString(letter, -1, &font, RectF(disc.X, disc.Y + 0.5f, disc.Width, disc.Height),
               &fmt, &ink);
}

// Trigger (LT/RT, L2/R2, ZL/ZR) on a 64x32 cell.
void DrawTrigger(Gdiplus::Graphics& g, Style style, Glyph glyph) {
  using namespace Gdiplus;
  const bool left = glyph == Glyph::LT;
  const wchar_t* label;
  if (style == Style::PlayStation) label = left ? L"L2" : L"R2";
  else if (style == Style::Nintendo) label = left ? L"ZL" : L"ZR";
  else label = left ? L"LT" : L"RT";
  const RectF box(13.5f, 2.5f, 37.f, 25.f);
  const float r = 8.f;
  auto rounded = [&](GraphicsPath& p, RectF b) {  // round top, square-ish bottom corners
    const float d = r * 2;
    p.AddArc(b.X, b.Y, d, d, 180, 90);
    p.AddArc(b.X + b.Width - d, b.Y, d, d, 270, 90);
    p.AddLine(b.X + b.Width, b.Y + r, b.X + b.Width, b.Y + b.Height - 3);
    p.AddArc(b.X + b.Width - 6, b.Y + b.Height - 6, 6.f, 6.f, 0, 90);
    p.AddArc(b.X, b.Y + b.Height - 6, 6.f, 6.f, 90, 90);
    p.CloseFigure();
  };
  GraphicsPath shadow_path, body_path;
  rounded(shadow_path, RectF(box.X + 1, box.Y + 2, box.Width, box.Height));
  rounded(body_path, box);
  SolidBrush shadow(Color(110, 0, 0, 0));
  g.FillPath(&shadow, &shadow_path);
  SolidBrush body(Rgb(0x1E2430, 245));
  g.FillPath(&body, &body_path);
  Pen edge(Rgb(0x9AA4B4), 1.4f);
  g.DrawPath(&edge, &body_path);
  FontFamily family(L"Segoe UI");
  Font font(&family, 14.f, FontStyleBold, UnitPixel);
  StringFormat fmt;
  fmt.SetAlignment(StringAlignmentCenter);
  fmt.SetLineAlignment(StringAlignmentCenter);
  SolidBrush ink(Rgb(0xF2F2F2));
  g.DrawString(label, -1, &font, RectF(box.X, box.Y + 0.5f, box.Width, box.Height), &fmt, &ink);
}

void DrawDpad(Gdiplus::Graphics& g, bool vertical, bool horizontal) {
  using namespace Gdiplus;
  const float c = 16.f, arm = 11.5f, half = 4.6f;
  GraphicsPath plus;
  plus.AddRectangle(RectF(c - half, c - arm - 1, half * 2, arm * 2));
  plus.AddRectangle(RectF(c - arm, c - half - 1, arm * 2, half * 2));
  plus.SetFillMode(FillModeWinding);
  Matrix down;
  down.Translate(1, 2);
  GraphicsPath shadow_path;
  shadow_path.AddPath(&plus, FALSE);
  shadow_path.Transform(&down);
  SolidBrush shadow(Color(110, 0, 0, 0));
  g.FillPath(&shadow, &shadow_path);
  SolidBrush body(Rgb(0x1E2430, 245));
  g.FillPath(&body, &plus);
  Pen edge(Rgb(0x9AA4B4), 1.2f);
  g.DrawPath(&edge, &plus);
  // Arrow heads on the active arms.
  SolidBrush lit(Rgb(0xF2F2F2));
  auto tri = [&](float x0, float y0, float x1, float y1, float x2, float y2) {
    PointF p[3] = {{x0, y0}, {x1, y1}, {x2, y2}};
    g.FillPolygon(&lit, p, 3);
  };
  const float t = 3.2f, tip = arm - 2.2f, base = arm - 6.f, y = c - 1;
  if (vertical) {
    tri(c, y - tip, c - t, y - base, c + t, y - base);
    tri(c, y + tip, c - t, y + base, c + t, y + base);
  }
  if (horizontal) {
    tri(c - tip, y, c - base, y - t, c - base, y + t);
    tri(c + tip, y, c + base, y - t, c + base, y + t);
  }
}

// Right stick with one direction arrow, on a 64x32 cell.
void DrawStick(Gdiplus::Graphics& g, Style style, Glyph glyph) {
  using namespace Gdiplus;
  const float cx = 32.f, cy = 15.5f, r = 9.f;
  SolidBrush shadow(Color(110, 0, 0, 0));
  g.FillEllipse(&shadow, RectF(cx - r + 1, cy - r + 2, r * 2, r * 2));
  SolidBrush body(Rgb(0x1E2430, 245));
  g.FillEllipse(&body, RectF(cx - r, cy - r, r * 2, r * 2));
  Pen edge(Rgb(0x9AA4B4), 1.4f);
  g.DrawEllipse(&edge, RectF(cx - r, cy - r, r * 2, r * 2));
  FontFamily family(L"Segoe UI");
  Font font(&family, style == Style::Xbox ? 10.f : 12.f, FontStyleBold, UnitPixel);
  StringFormat fmt;
  fmt.SetAlignment(StringAlignmentCenter);
  fmt.SetLineAlignment(StringAlignmentCenter);
  SolidBrush ink(Rgb(0xF2F2F2));
  const wchar_t* label = style == Style::Xbox ? L"RS" : L"R";
  g.DrawString(label, -1, &font, RectF(cx - r, cy - r + 0.5f, r * 2, r * 2), &fmt, &ink);
  // Arrow just outside the stick.
  SolidBrush lit(Rgb(0xF2F2F2));
  const float t = 4.f, gap = r + 1.f, len = 4.f;
  PointF p[3];
  switch (glyph) {
    case Glyph::StickUp: p[0] = {cx, cy - gap - len}; p[1] = {cx - t, cy - gap}; p[2] = {cx + t, cy - gap}; break;
    case Glyph::StickDown: p[0] = {cx, cy + gap + len}; p[1] = {cx - t, cy + gap}; p[2] = {cx + t, cy + gap}; break;
    case Glyph::StickLeft: p[0] = {cx - gap - len - 2, cy}; p[1] = {cx - gap - 2, cy - t}; p[2] = {cx - gap - 2, cy + t}; break;
    default: p[0] = {cx + gap + len + 2, cy}; p[1] = {cx + gap + 2, cy - t}; p[2] = {cx + gap + 2, cy + t}; break;
  }
  g.FillPolygon(&lit, p, 3);
}

bool RenderStyle(Style style) {
  const int s = static_cast<int>(style);
  if (g_have_rendered[s]) return true;
  if (g_gdiplus == 0) {
    Gdiplus::GdiplusStartupInput in;
    if (Gdiplus::GdiplusStartup(&g_gdiplus, &in, nullptr) != Gdiplus::Ok) return false;
  }
  for (int i = 0; i < kNumCells; ++i) {
    const int w = kCells[i].w;
    Gdiplus::Bitmap bmp(w, kCell, PixelFormat32bppARGB);
    {
      Gdiplus::Graphics g(&bmp);
      g.Clear(Gdiplus::Color(0, 0, 0, 0));
      g.SetSmoothingMode(Gdiplus::SmoothingModeAntiAlias);
      g.SetTextRenderingHint(Gdiplus::TextRenderingHintAntiAliasGridFit);
      g.SetPixelOffsetMode(Gdiplus::PixelOffsetModeHalf);
      switch (kCells[i].glyph) {
        case Glyph::Confirm: DrawFace(g, style, true); break;
        case Glyph::Back: DrawFace(g, style, false); break;
        case Glyph::DpadVertical: DrawDpad(g, true, false); break;
        case Glyph::DpadHorizontal: DrawDpad(g, false, true); break;
        case Glyph::DpadAll: DrawDpad(g, true, true); break;
        case Glyph::LT:
        case Glyph::RT: DrawTrigger(g, style, kCells[i].glyph); break;
        case Glyph::West: DrawFaceButton(g, style, false, w); break;
        case Glyph::North: DrawFaceButton(g, style, true, w); break;
        default: DrawStick(g, style, kCells[i].glyph); break;
      }
    }
    Gdiplus::BitmapData data;
    Gdiplus::Rect r(0, 0, w, kCell);
    if (bmp.LockBits(&r, Gdiplus::ImageLockModeRead, PixelFormat32bppARGB, &data) != Gdiplus::Ok) return false;
    for (int y = 0; y < kCell; ++y)
      std::memcpy(&g_rendered[s][i][y * w], static_cast<uint8_t*>(data.Scan0) + y * data.Stride, w * 4);
    bmp.UnlockBits(&data);
  }
  g_have_rendered[s] = true;
  return true;
}

// ---- atlas detection and update --------------------------------------------------
struct AtlasState {
  int painted = -1;  // PaintKey painted into this texture, -1 = stock, -2 = not the atlas
};

// -1 = stock keyboard caps, else Style * 2 + 1 on the pause map page.
int PaintKey(int style, bool map) { return style < 0 ? -1 : style * 2 + (map ? 1 : 0); }

// D3DPOOL_MANAGED_EX: what managed textures report under a D3D9Ex device
// (the HDR addon's device proxy).
constexpr D3DPOOL kPoolManagedEx = static_cast<D3DPOOL>(6);

bool IsPromptAtlas(IDirect3DTexture9* tex) {
  D3DSURFACE_DESC d;
  if (FAILED(tex->GetLevelDesc(0, &d))) return false;
  if (d.Width != 1024 || d.Height != 1024) return false;
  if (d.Format != D3DFMT_A8R8G8B8 || (d.Pool != D3DPOOL_MANAGED && d.Pool != kPoolManagedEx)) return false;
  D3DLOCKED_RECT lr;
  RECT rc = {937, 650, 966, 677};
  if (FAILED(tex->LockRect(0, &lr, &rc, D3DLOCK_READONLY))) return false;
  uint64_t sum = 0;
  for (int y = 0; y < rc.bottom - rc.top; ++y) {
    const uint8_t* row = static_cast<const uint8_t*>(lr.pBits) + y * lr.Pitch;
    for (int x = 0; x < (rc.right - rc.left) * 4; ++x) sum += row[x];
  }
  tex->UnlockRect(0);
  return sum == kEnterCapSum;
}

bool CopyCells(IDirect3DTexture9* tex, bool write, int style, bool map = false) {
  for (int i = 0; i < kNumCells; ++i) {
    // Cells sharing a rect: write only the one for this screen (any of them restores the stock cap).
    if (write && kCells[i].ctx == (map || style < 0 ? Ctx::NotMap : Ctx::Map)) continue;
    const int w = kCells[i].w;
    RECT rc = {kCells[i].x, kCells[i].y, kCells[i].x + w, kCells[i].y + kCell};
    D3DLOCKED_RECT lr;
    if (FAILED(tex->LockRect(0, &lr, &rc, write ? 0 : D3DLOCK_READONLY))) return false;
    for (int y = 0; y < kCell; ++y) {
      auto* row = reinterpret_cast<uint32_t*>(static_cast<uint8_t*>(lr.pBits) + y * lr.Pitch);
      if (!write) {
        std::memcpy(&g_originals[i][y * w], row, w * 4);
      } else {
        const auto& src = (style < 0) ? g_originals[i] : g_rendered[style][i];
        std::memcpy(row, &src[y * w], w * 4);
      }
    }
    tex->UnlockRect(0);
  }
  return true;
}

int WantedStyle() {
  switch (config::Get().prompt_style) {
    case DW6OV_PROMPTS_XBOX: return static_cast<int>(Style::Xbox);
    case DW6OV_PROMPTS_PLAYSTATION: return static_cast<int>(Style::PlayStation);
    case DW6OV_PROMPTS_NINTENDO: return static_cast<int>(Style::Nintendo);
    case DW6OV_PROMPTS_KEYBOARD: return -1;
    default: break;
  }
  // Automatic: whichever was used last; a connected pad wins before any input.
  const uint32_t pad = gamepad::LastInputTick(), kb = g_keyboard_tick;
  if (kb != 0 && static_cast<int32_t>(kb - pad) > 0) return -1;
  gamepad::Family family = gamepad::LastUsedFamily();
  if (family == gamepad::Family::None) {
    if (gamepad::ConnectedCount() == 0) return -1;
    gamepad::State s;
    gamepad::Get(0, &s);
    family = s.family;
  }
  switch (family) {
    case gamepad::Family::PlayStation: return static_cast<int>(Style::PlayStation);
    case gamepad::Family::Nintendo: return static_cast<int>(Style::Nintendo);
    default: return static_cast<int>(Style::Xbox);
  }
}

}  // namespace

void OnSetTexture(IDirect3DBaseTexture9* base) {
  if (base == nullptr || base->GetType() != D3DRTYPE_TEXTURE) return;
  auto* tex = static_cast<IDirect3DTexture9*>(base);
  AtlasState state;
  DWORD size = sizeof(state);
  if (FAILED(tex->GetPrivateData(kCheckedGuid, &state, &size))) {
    // First time this texture is bound: is it the prompt atlas?
    state.painted = IsPromptAtlas(tex) ? -1 : -2;
    if (state.painted == -1) {
      if (!g_have_originals) g_have_originals = CopyCells(tex, false, 0);
      LOG("prompts: UI atlas found (%p)", static_cast<void*>(tex));
    }
    tex->SetPrivateData(kCheckedGuid, &state, sizeof(state), 0);
  }
  if (state.painted == -2 || !g_have_originals) return;  // not the atlas
  const int want = WantedStyle();
  const bool map = want >= 0 && game::PauseMapActive();
  const int key = PaintKey(want, map);
  if (key == state.painted) return;
  if (want >= 0 && !RenderStyle(static_cast<Style>(want))) return;
  if (!CopyCells(tex, true, want, map)) return;
  static const char* kNames[] = {"keyboard", "keyboard", "Xbox", "PlayStation", "Nintendo"};
  // want: -1 = stock keyboard caps, else Style
  LOG("prompts: %s glyphs%s", kNames[want + 1], map ? " (pause map: right stick)" : "");
  state.painted = key;
  tex->SetPrivateData(kCheckedGuid, &state, sizeof(state), 0);
}

Active ActiveStyle() {
  static_assert(static_cast<int>(Style::Xbox) == static_cast<int>(Active::Xbox) &&
                static_cast<int>(Style::PlayStation) == static_cast<int>(Active::PlayStation) &&
                static_cast<int>(Style::Nintendo) == static_cast<int>(Active::Nintendo));
  return static_cast<Active>(WantedStyle());
}

void OnPresent(HWND game_window) {
  // Any key (not mouse buttons) while the game has focus counts as keyboard use.
  if (game_window == nullptr || GetForegroundWindow() != game_window) return;
  for (int vk = 0x08; vk <= 0xFE; ++vk) {
    if (GetAsyncKeyState(vk) & 0x8000) {
      g_keyboard_tick = GetTickCount() | 1;
      return;
    }
  }
}

}  // namespace dw6::gfx::prompts
