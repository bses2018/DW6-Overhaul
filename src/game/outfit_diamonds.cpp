// The row of numbered diamonds for up to nine outfits (extra_outfits.h; docs/re/more_outfits.md 16.4).
//
// Each of the four screens keeps two sprites of 0x34 bytes for the game's own two diamonds, between the other sprites
// of its panel, and draws them all in one walk: sprite->Draw(device, renderer) returns the next one. In place of the
// first one we put an object with a Draw of our own, which draws all diamonds through the game's sprite code and then
// goes on to the second one (hidden). So the row has the place, the order and the movement of the stock diamonds.
//
// The pictures are drawn at run time, in the style of the stock ones, with the number large and in the middle: at the
// size that nine of them need, the small number of the stock picture could not be read.
#include <windows.h>
#include <objidl.h>
#include <gdiplus.h>

#include <cstdint>
#include <cstring>
#include <vector>

#include "core/log.h"
#include "game/extra_outfits.h"

namespace dw6::game {
namespace {

constexpr int kGrid = 4;  // the picture has 4 x 4 cells, by outfit number
static_assert(kMaxOutfits <= 9 && kMaxOutfits <= kGrid * kGrid);  // one digit each

struct Sprite {
  const void* vtable;
  uint8_t flags;       // bit 7: hidden
  uint8_t blend;       // 0 bright, 4 dimmed
  uint16_t size;       // of the rest, and the sampler
  void* texture;       // a texture object of the game
  float u0, v0, u1, v1;
  uint8_t colour[4];
  float x0, y0, x1, y1;
  float rotation;
};
static_assert(sizeof(Sprite) == 0x34);

struct Row {  // our object, in the memory of the first sprite
  const void* vtable;
  uint8_t flags, blend;
  uint16_t size;
  void* texture;
  float right, top;
  uint8_t count, chosen;
  uint8_t slot[kMaxOutfits];
  uint8_t unused[17];
  float rotation;
};
static_assert(sizeof(Row) == sizeof(Sprite) && offsetof(Row, rotation) == offsetof(Sprite, rotation));

constexpr uintptr_t kStockVtable = 0x720FA0, kStockDelete = 0x5676E0, kStockDraw = 0x566630;
constexpr float kStockHeight = 48;

// The game's screen is 1280 wide here. The stock diamonds are 48 x 48, two of them take 96 x 48. The names of the
// officers left of them end about 137 before the right edge, and the level stands right below. Three or four stand in
// a line; more are set in a zigzag, where the slanted sides fit together: eight of 30 take 135 x 45, nine of 27 take
// 135 x 41.
struct Place {
  float x, y, size;
};
Place PlaceOf(int i, int count) {
  if (count <= 4) {
    const float size = count <= 2 ? 48.f : 32.f;
    return {(i - count) * size, (kStockHeight - size) / 2, size};
  }
  const float size = count <= 8 ? 30.f : 27.f, step = size / 2;
  return {(i - count) * step - step, (kStockHeight - size - step) / 2 + (i & 1) * step, size};
}

Sprite* __fastcall DrawRow(Row* row, void*, void* device, void* renderer) {
  auto* next = reinterpret_cast<Sprite*>(row) + 1;
  if (row->flags & 0x80) return next;
  // The chosen one last, so that nothing lies over it.
  for (int n = 0; n <= row->count; ++n) {
    const int i = n == row->count ? row->chosen : n;
    if (i >= row->count || (n < row->count && n == row->chosen)) continue;
    const Place at = PlaceOf(i, row->count);
    const bool chosen = i == row->chosen;
    Sprite s;
    std::memcpy(&s, row, sizeof s);
    s.vtable = reinterpret_cast<const void*>(kStockVtable);
    s.blend = chosen ? 0 : 4;  // both as FUN_0056D7A0 does it
    std::memset(s.colour, chosen ? 0xFF : 0xA0, 3);
    s.colour[3] = 0xFF;
    const int cell = row->slot[i] - 1;
    s.u0 = static_cast<float>(cell % kGrid) / kGrid;
    s.v0 = static_cast<float>(cell / kGrid) / kGrid;
    s.u1 = s.u0 + 1.f / kGrid;
    s.v1 = s.v0 + 1.f / kGrid;
    s.x0 = row->right + at.x;
    s.y0 = row->top + at.y;
    s.x1 = s.x0 + at.size;
    s.y1 = s.y0 + at.size;
    reinterpret_cast<void*(__thiscall*)(Sprite*, void*, void*)>(kStockDraw)(&s, device, renderer);
  }
  return next;
}
const void* const kRowVtable[2] = {reinterpret_cast<const void*>(kStockDelete), reinterpret_cast<const void*>(DrawRow)};

// ---- the pictures -----------------------------------------------------------------------------------------------
constexpr int kCell = 128, kMips = 4;

void Paint(Gdiplus::Graphics& g, int slot) {
  using namespace Gdiplus;
  const int cell = slot - 1;
  const float r = 56, mid = 64;
  g.ResetTransform();
  g.TranslateTransform(static_cast<float>(cell % kGrid * kCell), static_cast<float>(cell / kGrid * kCell));
  const auto diamond = [&](float by, float dy) {
    const PointF p[4] = {{mid, 64 - by + dy}, {mid + by, 64 + dy}, {mid, 64 + by + dy}, {mid - by, 64 + dy}};
    GraphicsPath* path = new GraphicsPath;
    path->AddPolygon(p, 4);
    return path;
  };
  const auto fill = [&g](GraphicsPath* path, const Brush& brush) {
    g.FillPath(&brush, path);
    delete path;
  };
  fill(diamond(r + 3, 3), SolidBrush(Color(110, 0, 0, 0)));  // shadow, rim, light edge, face
  fill(diamond(r, 0), SolidBrush(Color(255, 122, 42, 10)));
  fill(diamond(r - 5, 0), SolidBrush(Color(255, 255, 250, 205)));
  fill(diamond(r - 11, 0), LinearGradientBrush(PointF(mid, 16), PointF(mid, 112), Color(255, 255, 240, 130),
                                               Color(255, 224, 196, 84)));
  // A bust like the one on the stock diamonds, cut to the face of the diamond.
  GraphicsPath* face = diamond(r - 11, 0);
  g.SetClip(face);
  GraphicsPath bust;
  bust.SetFillMode(FillModeWinding);
  bust.AddEllipse(mid - 13, 24.f, 26.f, 30.f);
  bust.AddEllipse(mid - 34, 50.f, 68.f, 90.f);
  LinearGradientBrush dark(PointF(mid, 20), PointF(mid, 112), Color(255, 20, 16, 6), Color(255, 130, 114, 60));
  g.FillPath(&dark, &bust);
  g.ResetClip();
  delete face;

  FontFamily family(L"Segoe UI");
  StringFormat centre;
  centre.SetAlignment(StringAlignmentCenter);
  centre.SetLineAlignment(StringAlignmentCenter);
  const wchar_t digit[2] = {static_cast<wchar_t>(L'0' + slot), 0};
  GraphicsPath number;
  number.AddString(digit, 1, &family, FontStyleBold, 76, RectF(0, 2, kCell, kCell), &centre);
  Pen outline(Color(255, 10, 8, 4), 13);
  outline.SetLineJoin(LineJoinRound);
  g.DrawPath(&outline, &number);
  const SolidBrush white(Color(255, 245, 245, 245));
  g.FillPath(&white, &number);
}

// A G1T file with one square picture, A8R8G8B8.
std::vector<uint8_t> MakeFile() {
  constexpr int width = kCell * kGrid;
  std::vector<uint8_t> file;
  Gdiplus::GdiplusStartupInput in;
  ULONG_PTR token = 0;
  if (Gdiplus::GdiplusStartup(&token, &in, nullptr) != Gdiplus::Ok) return file;
  {
    Gdiplus::Bitmap picture(width, width, PixelFormat32bppARGB);
    {
      Gdiplus::Graphics g(&picture);
      g.Clear(Gdiplus::Color(0, 0, 0, 0));
      g.SetSmoothingMode(Gdiplus::SmoothingModeAntiAlias);
      g.SetPixelOffsetMode(Gdiplus::PixelOffsetModeHalf);
      for (int slot = 1; slot <= kMaxOutfits; ++slot) Paint(g, slot);
    }
    Gdiplus::BitmapData data;
    Gdiplus::Rect all(0, 0, width, width);
    if (picture.LockBits(&all, Gdiplus::ImageLockModeRead, PixelFormat32bppARGB, &data) == Gdiplus::Ok) {
      // magic, size, table at 32, one picture; the offset table; the picture's header as station_e's, with mips
      static constexpr uint8_t kHeader[44] = {'G', 'T', '1', 'G', '0', '5', '0', '0', 0, 0, 0, 0, 32, 0, 0, 0,
                                              1,   0,   0,   0,   0,   0,   0,   0,   0, 0, 0, 0, 1,  0, 0, 0,
                                              4,   0,   0,   0,   kMips << 4, 1, 0x99, 0, 0, 0x10, 0x21, 0};
      file.assign(kHeader, kHeader + sizeof kHeader);
      std::vector<uint8_t> level(width * width * 4);
      for (int y = 0; y < width; ++y)
        std::memcpy(&level[y * width * 4], static_cast<uint8_t*>(data.Scan0) + y * data.Stride, width * 4);
      picture.UnlockBits(&data);
      int w = width, h = width;
      for (int mip = 0; mip < kMips; ++mip) {
        file.insert(file.end(), level.begin(), level.end());
        std::vector<uint8_t> half(level.size() / 4);
        for (int y = 0; y < h / 2; ++y)
          for (int x = 0; x < w / 2; ++x) {
            // Colours weighted by alpha, or the edges would turn dark.
            uint32_t sum[4] = {};
            for (int k = 0; k < 4; ++k) {
              const uint8_t* p = &level[((y * 2 + (k >> 1)) * w + x * 2 + (k & 1)) * 4];
              for (int c = 0; c < 3; ++c) sum[c] += p[c] * p[3];
              sum[3] += p[3];
            }
            uint8_t* to = &half[(y * (w / 2) + x) * 4];
            for (int c = 0; c < 3; ++c) to[c] = static_cast<uint8_t>(sum[3] ? sum[c] / sum[3] : 0);
            to[3] = static_cast<uint8_t>(sum[3] / 4);
          }
        level.swap(half);
        w /= 2;
        h /= 2;
      }
      const uint32_t size = static_cast<uint32_t>(file.size());
      std::memcpy(&file[8], &size, 4);
    }
  }
  Gdiplus::GdiplusShutdown(token);
  return file;
}

// FUN_006259A0: EAX = file reader, (device, 0) -> texture resource.
__declspec(naked) void* __cdecl MakeResource(void* /*reader*/, void* /*device*/) {
  __asm {
    mov eax, [esp + 4]
    push 0
    push [esp + 12]
    mov ecx, 0x6259A0
    call ecx
    ret
  }
}

// Made once, at the first row, and kept until the game ends.
void* Texture() {
  static void* s_texture = nullptr;
  static bool s_tried = false;
  if (s_tried) return s_texture;
  s_tried = true;
  const std::vector<uint8_t> file = MakeFile();
  if (!file.empty()) {
    alignas(16) uint8_t reader[0x80] = {};  // as the texture bank does it (0x50EADE-0x50EB85)
    reinterpret_cast<void(__thiscall*)(void*)>(0x67CC40)(reader);
    if (reinterpret_cast<bool(__thiscall*)(void*, const void*, uint32_t, uint32_t)>(0x67CC70)(
            reader, file.data(), 0, static_cast<uint32_t>(file.size()))) {
      const auto r = static_cast<uint8_t*>(MakeResource(reader, *reinterpret_cast<void**>(0x75C650)));
      if (r && *reinterpret_cast<int32_t*>(r + 8) == 1) s_texture = **reinterpret_cast<void***>(r + 0x10);
      reinterpret_cast<void(__thiscall*)(void*)>(0x67CCA0)(reader);
    }
    reinterpret_cast<void(__thiscall*)(void*)>(0x67CC60)(reader);
  }
  if (!s_texture) LOG("extra_outfits: the diamonds could not be made, the screens show the stock ones");
  return s_texture;
}

}  // namespace

bool SetOutfitDiamonds(uint8_t* sprites, const float* right_top, const OutfitRow& row) {
  void* texture = Texture();
  if (!texture) return false;
  auto* own = reinterpret_cast<Row*>(sprites);
  auto* second = reinterpret_cast<Sprite*>(sprites) + 1;
  own->vtable = kRowVtable;
  own->flags &= 0x7F;
  own->texture = texture;
  own->right = right_top[0];
  own->top = right_top[1];
  own->count = static_cast<uint8_t>(row.count);
  own->chosen = static_cast<uint8_t>(row.chosen);
  std::memcpy(own->slot, row.slot, sizeof own->slot);
  second->flags |= 0x80;
  return true;
}

void ResetOutfitDiamonds(uint8_t* sprites) {
  auto* own = reinterpret_cast<Row*>(sprites);
  if (own->vtable == kRowVtable) own->vtable = reinterpret_cast<const void*>(kStockVtable);
}

}  // namespace dw6::game
