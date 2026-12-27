#include "gfx/menu_draw.h"

#include <algorithm>
#include <cctype>
#include <cfloat>
#include <cmath>

#include "gfx/prompt_glyphs.h"

namespace dw6::menu::draw {

Canvas g_canvas;
std::vector<Written>* g_written = nullptr;

namespace {

constexpr float kPi = 3.14159265f;

uint32_t Mix(uint32_t a, uint32_t b, float t) {
  uint32_t out = 0;
  for (int shift = 0; shift < 24; shift += 8) {
    const float p = static_cast<float>((a >> shift) & 255), q = static_cast<float>((b >> shift) & 255);
    out |= static_cast<uint32_t>(std::lround(p + (q - p) * t)) << shift;
  }
  return out;
}

// Where the capitals are in a line of this font: top and bottom, from the top of the line.
void CapitalsOf(ImFont* font, float size, float* top, float* bottom) {
  const ImFontGlyph* h = font->GetFontBaked(size)->FindGlyph('H');
  *top = h->Y0, *bottom = h->Y1;
}

// One line of letters with its left edge at x and its line's top at y; every letter's points are then stretched, slanted
// and coloured from the top of the capitals to their bottom.
void Letters(const Face& f, float x, float y, const char* text, const char* end, uint32_t top, uint32_t bottom, float alpha) {
  ImDrawList* dl = g_canvas.dl;
  float t, b;
  CapitalsOf(f.font, f.size, &t, &b);
  const int first = dl->VtxBuffer.Size;
  dl->AddText(f.font, f.size, ImVec2(x, y), Rgb(top, alpha), text, end);
  x = std::floor(x), y = std::floor(y);  // as AddText does
  if (f.stretch == 1 && f.slant == 0 && top == bottom) return;
  constexpr int kSteps = 16;
  ImU32 ramp[kSteps + 1];
  for (int i = 0; i <= kSteps; ++i) ramp[i] = Rgb(Mix(top, bottom, static_cast<float>(i) / kSteps), alpha);
  for (int i = first; i < dl->VtxBuffer.Size; ++i) {
    ImDrawVert& v = dl->VtxBuffer[i];
    v.pos.x = x + (v.pos.x - x) * f.stretch + (y + b - v.pos.y) * f.slant;
    v.col = ramp[std::clamp(static_cast<int>((v.pos.y - y - t) / (b - t) * kSteps + 0.5f), 0, kSteps)];
  }
}

void Line(const Face& f, float x, float y, const char* text, const char* end, const Ink& ink) {
  if (ink.shadow > 0) {
    const float d = std::max(1.f, f.size * 0.07f);
    Letters(f, x + d, y + d, text, end, 0x101A1C, 0x101A1C, ink.alpha * ink.shadow);
  }
  if (ink.edge_width > 0) {
    const float w = ink.edge_width;
    for (int i = 0; i < 8; ++i) {
      // Whole pixels: AddText puts letters on whole pixels.
      const float dx = std::round(std::cos(i * kPi / 4) * w), dy = std::round(std::sin(i * kPi / 4) * w);
      Letters(f, std::floor(x) + dx, std::floor(y) + dy, text, end, ink.edge, ink.edge, ink.alpha * ink.edge_alpha);
    }
  }
  Letters(f, x, y, text, end, ink.top, ink.bottom, ink.alpha);
}

float Measure(const Face& f, const char* text, const char* end) {
  return f.font->CalcTextSizeA(f.size, FLT_MAX, 0, text, end).x * f.stretch;
}

void Note(const Face& f, const char* text, const char* end, float x, float y, float width, float shrunk) {
  if (!g_written) return;
  float t, b;
  CapitalsOf(f.font, f.size, &t, &b);
  g_written->push_back({std::string(text, end), ImVec2(x, y + t), ImVec2(x + width, y + b), shrunk, f.size});
}

// A line of changing width and colour with soft sides.
void Ribbon(const ImVec2* p, const float* width, const ImU32* colour, int n, float soft) {
  constexpr int kMost = 64;
  ImVec2 at[kMost * 4];
  ImU32 col[kMost * 4];
  n = std::min(n, kMost);
  for (int i = 0; i < n; ++i) {
    const ImVec2 a = p[std::max(0, i - 1)], b = p[std::min(n - 1, i + 1)];
    const float dx = b.x - a.x, dy = b.y - a.y, len = std::max(1e-4f, std::sqrt(dx * dx + dy * dy));
    const ImVec2 out(-dy / len, dx / len);
    const float w = width[i] * 0.5f, o[4] = {-w - soft, -w, w, w + soft};
    for (int k = 0; k < 4; ++k) {
      at[i * 4 + k] = ImVec2(p[i].x + out.x * o[k], p[i].y + out.y * o[k]);
      col[i * 4 + k] = k == 0 || k == 3 ? colour[i] & ~IM_COL32_A_MASK : colour[i];
    }
  }
  Mesh(at, col, n, 4);
}

}  // namespace

ImU32 Rgb(uint32_t rgb, float alpha) {
  const float a = std::clamp(alpha * g_canvas.alpha, 0.f, 1.f);
  return IM_COL32((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255, static_cast<int>(a * 255 + 0.5f));
}

// ---- letters ----------------------------------------------------------------------------------------------------------------
Face LabelFace(float at1080) {
  // Without a slanted font the plain one is slanted here.
  return {g_canvas.label, std::round(Px(at1080)), 1.1f, g_canvas.label == g_canvas.text ? 0.2f : 0};
}
Face TextFace(float at1080) { return {g_canvas.text, std::round(Px(at1080)), 1, 0}; }

float Width(const Face& f, const std::string& text) { return Measure(f, text.data(), text.data() + text.size()); }

float Text(const Face& face, float x, float y, const std::string& text, const Ink& ink, float align, float room) {
  if (text.empty()) return 0;
  Face f = face;
  float width = Width(f, text);
  while (width > room && f.size > 6) f.size -= 1, width = Width(f, text);
  float t, b;
  CapitalsOf(f.font, f.size, &t, &b);
  const float left = x - width * align, top = std::floor(y - (t + b) * 0.5f + 0.5f);
  Note(f, text.data(), text.data() + text.size(), left, top, width, f.size / face.size);
  Line(f, left, top, text.data(), text.data() + text.size(), ink);
  return width;
}

float LineHeight(const Face& f) { return std::round(f.size * 1.02f); }

float Paragraph(const Face& f, float x, float y, float width, const std::string& text, const Ink& ink, bool draw) {
  const char *p = text.data(), *end = p + text.size();
  const float step = LineHeight(f), top = y;
  while (p < end) {
    const char* stop = f.font->CalcWordWrapPosition(f.size, p, end, width / f.stretch);
    if (stop == p) stop = p + 1;  // not even one letter fits
    if (draw) {
      Note(f, p, stop, x, y, Measure(f, p, stop), 1);
      Line(f, x, y, p, stop, ink);
    }
    y += step;
    for (p = stop; p < end && (*p == ' ' || *p == '\n'); ++p) {
      if (*p == '\n') {
        ++p;
        break;
      }
    }
  }
  return y - top;
}

std::string Capitals(std::string text) {
  for (char& c : text) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
  return text;
}

// ---- shapes -----------------------------------------------------------------------------------------------------------------
void Mesh(const ImVec2* points, const ImU32* colours, int rows, int cols) {
  ImDrawList* dl = g_canvas.dl;
  const ImVec2 uv = ImGui::GetFontTexUvWhitePixel();
  dl->PrimReserve((rows - 1) * (cols - 1) * 6, rows * cols);
  const unsigned base = dl->_VtxCurrentIdx;
  for (int i = 0; i < rows * cols; ++i) dl->PrimWriteVtx(points[i], uv, colours[i]);
  for (int r = 0; r + 1 < rows; ++r)
    for (int c = 0; c + 1 < cols; ++c) {
      const unsigned a = base + r * cols + c, b = a + cols;
      for (const unsigned i : {a, a + 1, b + 1, a, b + 1, b}) dl->PrimWriteIdx(static_cast<ImDrawIdx>(i));
    }
}

void Fade(float x0, float y0, float x1, float y1, ImU32 left, ImU32 right) {
  if (x1 > x0 && y1 > y0) g_canvas.dl->AddRectFilledMultiColor(ImVec2(x0, y0), ImVec2(x1, y1), left, right, right, left);
}

void Glow(ImVec2 c, float rx, float ry, ImU32 colour) {
  constexpr int kAround = 24, kRings = 5;
  ImVec2 at[(kAround + 1) * kRings];
  ImU32 col[(kAround + 1) * kRings];
  const float alpha = static_cast<float>(colour >> IM_COL32_A_SHIFT);
  for (int i = 0; i <= kAround; ++i)
    for (int k = 0; k < kRings; ++k) {
      const float r = static_cast<float>(k) / (kRings - 1), a = i * 2 * kPi / kAround;
      at[i * kRings + k] = ImVec2(c.x + std::cos(a) * rx * r, c.y + std::sin(a) * ry * r);
      col[i * kRings + k] = (colour & ~IM_COL32_A_MASK) | static_cast<ImU32>(alpha * (1 - r) * (1 - r)) << IM_COL32_A_SHIFT;
    }
  Mesh(at, col, kAround + 1, kRings);
}

float Bow::At(float y) const {
  const float t = std::clamp((y - y0) / (y1 - y0), 0.f, 1.f) * 2 - 1;
  return x + depth * t * t;
}

void DrawBow(const Bow& bow) {
  constexpr int kRows = 41;
  const float body = Px(24), hair = std::max(1.f, Px(1.4f));
  ImVec2 at[kRows * 4], in[kRows], out[kRows], mid[kRows];
  ImU32 col[kRows * 4], white[kRows], line[kRows], soft[kRows];
  float thin[kRows], wide[kRows], hairs[kRows];
  for (int i = 0; i < kRows; ++i) {
    const float t = static_cast<float>(i) / (kRows - 1), y = bow.y0 + (bow.y1 - bow.y0) * t;
    const float fat = std::sin(t * kPi), x = bow.At(y), w = body * std::pow(fat, 0.8f);
    // Silver, darkest in the middle, as if it were a bent sheet.
    const ImVec2 row[4] = {{x - w, y}, {x - w * 0.62f, y}, {x - w * 0.25f, y}, {x, y}};
    const uint32_t shade[4] = {0xE4EDEE, 0x7E9698, 0xA9BCBD, 0xF4F8F8};
    const float a[4] = {0.80f, 0.55f, 0.55f, 0.85f};
    for (int k = 0; k < 4; ++k) at[i * 4 + k] = row[k], col[i * 4 + k] = Rgb(shade[k], a[k] * std::min(1.f, fat * 3));
    in[i] = ImVec2(x, y), out[i] = ImVec2(x - w, y), mid[i] = ImVec2(x - w * 0.45f, y);
    const float end = std::min(1.f, fat * 4);
    white[i] = Rgb(kWhite, 0.95f * end), line[i] = Rgb(0x3C5A5E, 0.5f * end), soft[i] = Rgb(kWhite, 0.16f * end);
    thin[i] = std::max(1.f, Px(2.2f) * fat), wide[i] = 0, hairs[i] = hair * 0.6f;
  }
  Ribbon(in, wide, soft, kRows, Px(16));
  Mesh(at, col, kRows, 4);
  Ribbon(mid, hairs, line, kRows, Px(3));
  Ribbon(out, hairs, white, kRows, 1);
  Ribbon(in, thin, white, kRows, 1);
}

void DrawBead(const Bow& bow, float y) {
  const float x = bow.At(y);
  Glow(ImVec2(x, y), Px(40), Px(34), Rgb(kCream, 0.55f));
  Glow(ImVec2(x, y), Px(17), Px(17), Rgb(kWhite, 1));
  Glow(ImVec2(x, y), Px(10), Px(10), Rgb(kWhite, 1));
}

void DrawRow(float x0, float y0, float x1, float y1, float strength) {
  y0 = std::round(y0), y1 = std::round(y1);
  const float cut = x0 + (x1 - x0) * 0.62f, hair = std::max(1.f, std::round(Px(1)));
  const auto band = [&](float a, float b, uint32_t rgb, float alpha) {
    alpha *= strength;
    Fade(x0, a, cut, b, Rgb(rgb, alpha), Rgb(rgb, alpha * 0.8f));
    Fade(cut, a, x1, b, Rgb(rgb, alpha * 0.8f), Rgb(rgb, 0));
  };
  band(y0, y1, kTeal, 0.62f);
  const float step = std::max(2.f, std::round(Px(3)));
  for (float y = y0 + step; y < y1 - hair; y += step) band(y, y + hair, kTealDark, 0.34f);
  band(y0, y0 + hair, kWhite, 0.62f);
  band(y1 - hair, y1, 0xBFD6D6, 0.34f);
}

void DrawFocus(float x0, float y0, float x1, float y1, float strength) {
  y0 = std::round(y0), y1 = std::round(y1);
  const float mid = x0 + (x1 - x0) * 0.55f, middle = (y0 + y1) * 0.5f;
  // Bright towards the middle of the row, soft at its top and bottom.
  const float ys[4] = {y0, y0 + (middle - y0) * 0.6f, y1 - (y1 - middle) * 0.6f, y1}, a[4] = {0.55f, 1, 1, 0.55f};
  const float xs[3] = {x0, mid, x1}, b[3] = {1, 0.82f, 0};
  ImVec2 at[12];
  ImU32 col[12];
  for (int i = 0; i < 4; ++i)
    for (int k = 0; k < 3; ++k) at[i * 3 + k] = ImVec2(xs[k], ys[i]), col[i * 3 + k] = Rgb(kCream, a[i] * b[k] * strength);
  Mesh(at, col, 4, 3);
  const float hair = std::max(1.f, std::round(Px(1)));
  for (const float y : {y0, y1 - hair}) {
    Fade(x0, y, mid, y + hair, Rgb(kWhite, strength), Rgb(kWhite, strength * 0.9f));
    Fade(mid, y, x1, y + hair, Rgb(kWhite, strength * 0.9f), Rgb(kWhite, 0));
  }
}

void DrawTitle(float x, float y, float x1, const std::string& name, const std::string& crumb) {
  // The brush stroke: turns of an ellipse, wide in the middle of each and running out at its ends.
  const ImVec2 c(x + Px(70), y - Px(33));
  const float rx = Px(74), ry = Px(37), tilt = -0.30f;
  struct Stroke {
    float r0, r1, a0, a1, width;
    uint32_t rgb;
    float alpha;
  };
  static constexpr Stroke kStrokes[] = {
      {1.04f, 1.02f, 2.10f, 7.55f, 17, 0xFFFFFF, 0.90f}, {1.02f, 1.00f, 2.15f, 7.50f, 13, 0x6F9FA3, 1},
      {0.94f, 0.98f, 2.45f, 6.20f, 8, 0x41767C, 0.9f},   {0.78f, 0.70f, 3.10f, 7.10f, 11, 0x9CC0C2, 0.75f},
      {0.72f, 0.62f, 3.40f, 6.60f, 5, 0x5B8E93, 0.85f},  {0.52f, 0.46f, 3.70f, 7.40f, 8, 0xD5E6E6, 0.55f},
      {1.02f, 1.03f, 3.20f, 5.20f, 1.6f, 0xFFFFFF, 0.8f}, {0.86f, 0.80f, 3.50f, 6.40f, 1.4f, 0xFFFFFF, 0.6f},
  };
  constexpr int kPoints = 40;
  for (const Stroke& s : kStrokes) {
    ImVec2 at[kPoints];
    float width[kPoints];
    ImU32 col[kPoints];
    for (int i = 0; i < kPoints; ++i) {
      const float t = static_cast<float>(i) / (kPoints - 1), a = s.a0 + (s.a1 - s.a0) * t, r = s.r0 + (s.r1 - s.r0) * t;
      const float px = std::cos(a) * rx * r, py = std::sin(a) * ry * r;
      at[i] = ImVec2(c.x + px * std::cos(tilt) - py * std::sin(tilt), c.y + px * std::sin(tilt) + py * std::cos(tilt));
      const float fat = std::sin(t * kPi);
      width[i] = Px(s.width) * std::pow(fat, 0.7f), col[i] = Rgb(s.rgb, s.alpha * std::min(1.f, fat * 3));
    }
    Ribbon(at, width, col, kPoints, std::max(1.f, Px(1.2f)));
  }
  // The line under the heading.
  ImVec2 at[kPoints];
  float width[kPoints], wide[kPoints];
  ImU32 white[kPoints], glow[kPoints];
  for (int i = 0; i < kPoints; ++i) {
    const float t = static_cast<float>(i) / (kPoints - 1);
    at[i] = ImVec2(x + (x1 - x) * t, y);
    width[i] = Px(3.4f - 1.6f * t), wide[i] = 0;
    const float a = std::min(1.f, t * 8) * std::min(1.f, (1 - t) * 5);
    white[i] = Rgb(kWhite, a), glow[i] = Rgb(0xBFE4E6, a * 0.35f);
  }
  Ribbon(at, wide, glow, kPoints, Px(9));
  Ribbon(at, width, white, kPoints, 1);

  // The name in little capitals: the first letter large, all on one line.
  const float crumb_width = Text({g_canvas.label, std::round(Px(19)), 1.06f}, x1 - Px(20), y - Px(16), Capitals(crumb),
                                 {0x3A3138, 0x151217, 1, kWhite, std::max(1.f, std::round(Px(1.6f))), 0.95f}, 1);
  const std::string upper = Capitals(name);
  const float left = x + Px(42), room = x1 - Px(20) - crumb_width - Px(14) - left;
  Face big = {g_canvas.title, std::round(Px(60)), 1.0f, 0.05f}, little = big;
  float first = 0, rest = 0;
  for (;; big.size -= 1) {
    little.size = std::round(big.size * 0.80f);
    first = Width(big, upper.substr(0, 1)), rest = Width(little, upper.substr(1));
    if (first + rest <= room || big.size < 20) break;
  }
  float t, b, ts, bs;
  CapitalsOf(big.font, big.size, &t, &b), CapitalsOf(little.font, little.size, &ts, &bs);
  const float base = y - Px(9), edge = std::max(1.f, std::round(Px(2.4f)));
  // The colours run over the height of the large letter in both.
  const Ink ink = {0x2B2326, 0x4E5296, 1, kWhite, edge, 0.95f};
  Glow(ImVec2(left + (first + rest) * 0.5f, base - Px(18)), (first + rest) * 0.62f, Px(44), Rgb(kWhite, 0.30f));
  if (g_written) g_written->push_back({upper, ImVec2(left, base - (b - t)), ImVec2(left + first + rest, base), 1, little.size});
  Line(big, left, base - b, upper.data(), upper.data() + 1, ink);
  Line(little, left + first, base - bs, upper.data() + 1, upper.data() + upper.size(), {0x33292F, 0x4E5296, 1, kWhite, edge, 0.95f});
}

void DrawPaper(float x0, float y0, float x1, float y1) {
  y0 = std::round(y0), y1 = std::round(y1);
  const float hair = std::max(1.f, std::round(Px(1))), in = Px(26);
  const auto across = [&](float a, float b, uint32_t rgb, float alpha) {
    Fade(x0, a, x0 + in, b, Rgb(rgb, 0), Rgb(rgb, alpha));
    Fade(x0 + in, a, x1 - in, b, Rgb(rgb, alpha), Rgb(rgb, alpha));
    Fade(x1 - in, a, x1, b, Rgb(rgb, alpha), Rgb(rgb, 0));
  };
  across(y0, y1, kPaper, 0.95f);
  for (const float y : {y0, y1 - 5 * hair}) {
    across(y, y + 2 * hair, kPaperLine, 1);
    across(y + 2 * hair, y + 3 * hair, kWhite, 1);
    across(y + 4 * hair, y + 5 * hair, kPaperLine, 0.55f);
  }
}

void DrawBlocks(float x0, float y0, float x1, float y1, float part, bool blocked) {
  constexpr int kBlocks = 15;
  ImDrawList* dl = g_canvas.dl;
  const float step = (x1 - x0) / kBlocks, gap = std::max(1.f, std::round(Px(3))), edge = std::max(1.f, std::round(Px(1)));
  for (int i = 0; i < kBlocks; ++i) {
    const float h = (y1 - y0) * (0.22f + 0.78f * i / (kBlocks - 1)), a = std::round(x0 + step * i), b = std::round(x0 + step * (i + 1)) - gap;
    const float top = std::round(y1 - h), fill = std::clamp(part * kBlocks - i, 0.f, 1.f);
    dl->AddRectFilled(ImVec2(a - edge, top - edge), ImVec2(b + edge, y1 + edge), Rgb(0x0A1012, 0.9f));
    dl->AddRectFilledMultiColor(ImVec2(a, top), ImVec2(b, y1), Rgb(0x6A7476, 0.9f), Rgb(0x6A7476, 0.9f), Rgb(0x414A4C, 0.9f), Rgb(0x414A4C, 0.9f));
    if (fill > 0) {
      const float to = fill < 1 ? a + std::max(1.f, (b - a) * fill) : b;
      const ImU32 up = blocked ? Rgb(0xA8B0B0) : Rgb(0xFFD488), down = blocked ? Rgb(0x7C8686) : Rgb(0xF08A1E);
      dl->AddRectFilledMultiColor(ImVec2(a, top), ImVec2(to, y1), up, up, down, down);
    }
  }
}

void DrawArrow(ImVec2 c, float size, bool right, ImU32 colour) {
  const float w = (right ? 1 : -1) * size * 0.42f, h = size * 0.5f;
  const ImVec2 tip(c.x + w, c.y), up(c.x - w, c.y - h), down(c.x - w, c.y + h);
  // The same way round for both, or the soft edges of one of them would be lost.
  right ? g_canvas.dl->AddTriangleFilled(tip, down, up, colour) : g_canvas.dl->AddTriangleFilled(tip, up, down, colour);
}

// ---- buttons ----------------------------------------------------------------------------------------------------------------
float DrawButton(Button button, float x, float y, float height, bool draw) {
  using gfx::prompts::Active;
  const Active style = gfx::prompts::ActiveStyle();
  const bool keys = style == Active::Keyboard, ps = style == Active::PlayStation, nintendo = style == Active::Nintendo;
  ImDrawList* dl = g_canvas.dl;
  const float h = std::round(height), r = h * 0.47f, line = std::max(1.5f, h * 0.075f);
  const Face face = {g_canvas.text, std::round(h * 0.72f)};
  const ImVec2 c(x + h * 0.5f, y);

  const auto cap = [&](const char* name) {
    const float w = std::max(h, std::round(Width(face, name) + h * 0.55f));
    if (draw) {
      dl->AddRectFilled(ImVec2(x, y - r), ImVec2(x + w, y + r), Rgb(0x1B2A30, 0.95f), h * 0.24f);
      dl->AddRect(ImVec2(x, y - r), ImVec2(x + w, y + r), Rgb(kSilver), h * 0.24f, line * 0.7f);
      Text(face, x + w * 0.5f, y, name, Plain(kWhite), 0.5f);
    }
    return w;
  };
  switch (button) {
    case Button::kPageLeft: return cap(keys ? "PgUp" : ps ? "L1" : nintendo ? "L" : "LB");
    case Button::kPageRight: return cap(keys ? "PgDn" : ps ? "R1" : nintendo ? "R" : "RB");
    case Button::kUpDown:
    case Button::kLeftRight: {
      if (!draw) return h;
      // The game's cross: the two directions that are meant have an arrow.
      const float arm = r, half = r * 0.40f;
      const bool up = button == Button::kUpDown;
      for (const float grow : {line * 0.8f, 0.f}) {
        const ImU32 col = grow > 0 ? Rgb(kWhite) : Rgb(0x3E4E66);
        const float w = half + grow, a = arm - line * 0.8f + grow;
        dl->AddRectFilled(ImVec2(c.x - w, c.y - a), ImVec2(c.x + w, c.y + a), col);
        dl->AddRectFilled(ImVec2(c.x - a, c.y - w), ImVec2(c.x + a, c.y + w), col);
      }
      const float d = arm * 0.62f, s = half * 0.8f;
      for (const float k : {-1.f, 1.f}) {
        const ImVec2 tip = up ? ImVec2(c.x, c.y + k * (d + s * 0.5f)) : ImVec2(c.x + k * (d + s * 0.5f), c.y);
        const ImVec2 p = up ? ImVec2(c.x - s, c.y + k * (d - s * 0.6f)) : ImVec2(c.x + k * (d - s * 0.6f), c.y - s);
        const ImVec2 q = up ? ImVec2(c.x + s, c.y + k * (d - s * 0.6f)) : ImVec2(c.x + k * (d - s * 0.6f), c.y + s);
        dl->AddTriangleFilled(tip, p, q, Rgb(kWhite));
      }
      return h;
    }
    default: break;
  }
  const int which = button == Button::kConfirm ? 0 : button == Button::kBack ? 1 : 2;  // south, east, west
  if (keys) {
    static const char* const kKeys[] = {"Enter", "Esc", "Del"};
    return cap(kKeys[which]);
  }
  if (!draw) return h;
  static constexpr uint32_t kPs[] = {0x7FB2EC, 0xF06A6A, 0xE58CC8}, kXbox[] = {0x7ED63A, 0xF2564A, 0x4AA3F5};
  const uint32_t colour = ps ? kPs[which] : nintendo ? 0xE8E8E8 : kXbox[which];
  dl->AddCircleFilled(c, r, Rgb(0x1B2A30, 0.95f));
  dl->AddCircle(c, r - line * 0.5f, Rgb(colour), 0, line);
  if (ps) {
    const float k = r * 0.42f;
    if (which == 0) {
      dl->AddLine(ImVec2(c.x - k, c.y - k), ImVec2(c.x + k, c.y + k), Rgb(colour), line);
      dl->AddLine(ImVec2(c.x - k, c.y + k), ImVec2(c.x + k, c.y - k), Rgb(colour), line);
    } else if (which == 1) {
      dl->AddCircle(c, r * 0.48f, Rgb(colour), 0, line);
    } else {
      dl->AddRect(ImVec2(c.x - k, c.y - k), ImVec2(c.x + k, c.y + k), Rgb(colour), 0, line);
    }
  } else {
    static const char* const kLetters[2][3] = {{"A", "B", "X"}, {"B", "A", "Y"}};  // by place: Nintendo's south is B
    Text(face, c.x, c.y, kLetters[nintendo][which], Plain(colour), 0.5f);
  }
  return h;
}

}  // namespace dw6::menu::draw
