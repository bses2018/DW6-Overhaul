// SPDX-License-Identifier: GPL-2.0-or-later
#include "look.h"

#include <algorithm>
#include <cctype>
#include <cfloat>
#include <cmath>

namespace look {

Canvas canvas;

namespace {

constexpr float kPi = 3.14159265f;

uint32_t Mix(uint32_t a, uint32_t b, float t) {
  uint32_t out = 0;
  for (int shift = 0; shift < 24; shift += 8) {
    const float p = float((a >> shift) & 255), q = float((b >> shift) & 255);
    out |= uint32_t(std::lround(p + (q - p) * t)) << shift;
  }
  return out;
}

void CapitalsOf(ImFont* font, float size, float* top, float* bottom) {
  const ImFontGlyph* h = font->GetFontBaked(size)->FindGlyph('H');
  *top = h->Y0, *bottom = h->Y1;
}

void Letters(const Face& f, float x, float y, const char* text, const char* end, uint32_t top, uint32_t bottom, float alpha) {
  ImDrawList* dl = canvas.dl;
  float t, b;
  CapitalsOf(f.font, f.size, &t, &b);
  const int first = dl->VtxBuffer.Size;
  dl->AddText(f.font, f.size, ImVec2(x, y), Rgb(top, alpha), text, end);
  x = std::floor(x), y = std::floor(y);
  if (f.stretch == 1 && f.slant == 0 && top == bottom) return;
  constexpr int kSteps = 16;
  ImU32 ramp[kSteps + 1];
  for (int i = 0; i <= kSteps; ++i) ramp[i] = Rgb(Mix(top, bottom, float(i) / kSteps), alpha);
  for (int i = first; i < dl->VtxBuffer.Size; ++i) {
    ImDrawVert& v = dl->VtxBuffer[i];
    v.pos.x = x + (v.pos.x - x) * f.stretch + (y + b - v.pos.y) * f.slant;
    v.col = ramp[std::clamp(int((v.pos.y - y - t) / (b - t) * kSteps + 0.5f), 0, kSteps)];
  }
}

void Line(const Face& f, float x, float y, const char* text, const char* end, const Ink& ink) {
  if (ink.shadow > 0) {
    const float d = std::max(1.f, f.size * 0.07f);
    Letters(f, x + d, y + d, text, end, 0x101A1C, 0x101A1C, ink.alpha * ink.shadow);
  }
  if (ink.edge_width > 0)
    for (int i = 0; i < 8; ++i) {
      const float dx = std::round(std::cos(i * kPi / 4) * ink.edge_width), dy = std::round(std::sin(i * kPi / 4) * ink.edge_width);
      Letters(f, std::floor(x) + dx, std::floor(y) + dy, text, end, ink.edge, ink.edge, ink.alpha * ink.edge_alpha);
    }
  Letters(f, x, y, text, end, ink.top, ink.bottom, ink.alpha);
}

float Measure(const Face& f, const char* text, const char* end) {
  return f.font->CalcTextSizeA(f.size, FLT_MAX, 0, text, end).x * f.stretch;
}

void Mesh(const ImVec2* points, const ImU32* colours, int rows, int cols) {
  ImDrawList* dl = canvas.dl;
  const ImVec2 uv = ImGui::GetFontTexUvWhitePixel();
  dl->PrimReserve((rows - 1) * (cols - 1) * 6, rows * cols);
  const unsigned base = dl->_VtxCurrentIdx;
  for (int i = 0; i < rows * cols; ++i) dl->PrimWriteVtx(points[i], uv, colours[i]);
  for (int r = 0; r + 1 < rows; ++r)
    for (int c = 0; c + 1 < cols; ++c) {
      const unsigned a = base + r * cols + c, b = a + cols;
      for (const unsigned i : {a, a + 1, b + 1, a, b + 1, b}) dl->PrimWriteIdx(ImDrawIdx(i));
    }
}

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

// A line of hills that fades into the mist below it.
void Hills(float x0, float x1, float base, float height, float seed, uint32_t rgb, float alpha, float foot) {
  constexpr int kCols = 90;
  ImVec2 at[kCols * 3];
  ImU32 col[kCols * 3];
  for (int i = 0; i < kCols; ++i) {
    const float t = float(i) / (kCols - 1), x = x0 + (x1 - x0) * t, u = t * 9 + seed;
    float h = 0.42f + 0.26f * std::sin(u * 1.3f) + 0.17f * std::sin(u * 2.9f + 1) + 0.09f * std::sin(u * 7.1f + seed) + 0.05f * std::sin(u * 17 + 2);
    h = std::max(0.03f, h) * height;
    at[i] = ImVec2(x, base - h - 1), at[kCols + i] = ImVec2(x, base - h), at[2 * kCols + i] = ImVec2(x, base + foot);
    col[i] = Rgb(rgb, 0), col[kCols + i] = Rgb(rgb, alpha), col[2 * kCols + i] = Rgb(rgb, 0);
  }
  Mesh(at, col, 3, kCols);
}

}  // namespace

ImU32 Rgb(uint32_t rgb, float alpha) {
  const float a = std::clamp(alpha * canvas.alpha, 0.f, 1.f);
  return IM_COL32((rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255, int(a * 255 + 0.5f));
}

Face Title(float size) { return {canvas.title, std::round(Px(size)), 1, 0.05f}; }
Face Label(float size) { return {canvas.label, std::round(Px(size)), 1.1f, canvas.label == canvas.text ? 0.2f : 0}; }
Face Body(float size) { return {canvas.text, std::round(Px(size)), 1, 0}; }

float Width(const Face& f, const std::string& text) { return Measure(f, text.data(), text.data() + text.size()); }

float Text(const Face& face, float x, float y, const std::string& text, const Ink& ink, float align, float room) {
  if (text.empty()) return 0;
  Face f = face;
  float width = Width(f, text);
  while (width > room && f.size > 6) f.size -= 1, width = Width(f, text);
  float t, b;
  CapitalsOf(f.font, f.size, &t, &b);
  Line(f, x - width * align, std::floor(y - (t + b) * 0.5f + 0.5f), text.data(), text.data() + text.size(), ink);
  return width;
}

float Paragraph(const Face& f, float x, float y, float width, const std::string& text, const Ink& ink, bool draw) {
  const char *p = text.data(), *end = p + text.size();
  const float step = std::round(f.size * 1.3f), top = y;
  while (p < end) {
    const char* stop = f.font->CalcWordWrapPosition(f.size, p, end, width / f.stretch);
    if (stop == p) stop = p + 1;
    if (draw) Line(f, x, y, p, stop, ink);
    y += step;
    for (p = stop; p < end && (*p == ' ' || *p == '\n'); ++p)
      if (*p == '\n') {
        ++p;
        break;
      }
  }
  return y - top;
}

std::string Capitals(std::string text) {
  for (char& c : text) c = char(std::toupper(static_cast<unsigned char>(c)));
  return text;
}

void Fade(float x0, float y0, float x1, float y1, ImU32 left, ImU32 right) {
  if (x1 > x0 && y1 > y0) canvas.dl->AddRectFilledMultiColor(ImVec2(x0, y0), ImVec2(x1, y1), left, right, right, left);
}

void Glow(ImVec2 c, float rx, float ry, ImU32 colour) {
  constexpr int kAround = 24, kRings = 5;
  ImVec2 at[(kAround + 1) * kRings];
  ImU32 col[(kAround + 1) * kRings];
  const float alpha = float(colour >> IM_COL32_A_SHIFT);
  for (int i = 0; i <= kAround; ++i)
    for (int k = 0; k < kRings; ++k) {
      const float r = float(k) / (kRings - 1), a = i * 2 * kPi / kAround;
      at[i * kRings + k] = ImVec2(c.x + std::cos(a) * rx * r, c.y + std::sin(a) * ry * r);
      col[i * kRings + k] = (colour & ~IM_COL32_A_MASK) | ImU32(alpha * (1 - r) * (1 - r)) << IM_COL32_A_SHIFT;
    }
  Mesh(at, col, kAround + 1, kRings);
}

float Bow::At(float y) const {
  const float t = std::clamp((y - y0) / (y1 - y0), 0.f, 1.f) * 2 - 1;
  return x + depth * t * t;
}

void DrawBow(const Bow& bow) {
  constexpr int kRows = 41;
  const float body = Px(22), hair = std::max(1.f, Px(1.4f));
  ImVec2 at[kRows * 4], in[kRows], out[kRows], mid[kRows];
  ImU32 col[kRows * 4], white[kRows], line[kRows], soft[kRows];
  float thin[kRows], wide[kRows], hairs[kRows];
  for (int i = 0; i < kRows; ++i) {
    const float t = float(i) / (kRows - 1), y = bow.y0 + (bow.y1 - bow.y0) * t;
    const float fat = std::max(0.f, std::sin(t * kPi)), x = bow.At(y), w = body * std::pow(fat, 0.8f);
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
  Glow(ImVec2(x, y), Px(36), Px(30), Rgb(kCream, 0.55f));
  Glow(ImVec2(x, y), Px(15), Px(15), Rgb(kWhite, 1));
  Glow(ImVec2(x, y), Px(9), Px(9), Rgb(kWhite, 1));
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
  ImDrawList* dl = canvas.dl;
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
  right ? canvas.dl->AddTriangleFilled(tip, down, up, colour) : canvas.dl->AddTriangleFilled(tip, up, down, colour);
}

void DrawBrush(ImVec2 c, float size) {
  const float rx = size * 2, ry = size, tilt = -0.30f, k = size / 37;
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
  constexpr int kPoints = 56;
  for (const Stroke& s : kStrokes) {
    ImVec2 at[kPoints];
    float width[kPoints];
    ImU32 col[kPoints];
    for (int i = 0; i < kPoints; ++i) {
      const float t = float(i) / (kPoints - 1), a = s.a0 + (s.a1 - s.a0) * t, r = s.r0 + (s.r1 - s.r0) * t;
      const float px = std::cos(a) * rx * r, py = std::sin(a) * ry * r;
      at[i] = ImVec2(c.x + px * std::cos(tilt) - py * std::sin(tilt), c.y + px * std::sin(tilt) + py * std::cos(tilt));
      const float fat = std::max(0.f, std::sin(t * kPi));
      width[i] = s.width * k * std::pow(fat, 0.7f), col[i] = Rgb(s.rgb, s.alpha * std::min(1.f, fat * 3));
    }
    Ribbon(at, width, col, kPoints, std::max(1.f, 1.2f * k));
  }
}

float DrawHeading(float x, float y, float size, const std::string& name, float room) {
  // Every word starts with a large letter; the rest are small capitals.
  const std::string upper = Capitals(name);
  Face big = Title(size), little = big;
  const auto run = [&](bool draw) {
    float at = x, t, b, ts, bs;
    CapitalsOf(big.font, big.size, &t, &b), CapitalsOf(little.font, little.size, &ts, &bs);
    const float edge = std::max(1.f, std::round(big.size * 0.04f));
    // The edges of all letters lie under all letters.
    for (const int pass : {0, 1}) {
      at = x;
      for (size_t i = 0; i < upper.size();) {
        const bool large = i == 0 || upper[i - 1] == ' ' || std::isdigit(static_cast<unsigned char>(upper[i]));
        size_t to = i + 1;
        while (!large && to < upper.size() && upper[to - 1] != ' ' && !std::isdigit(static_cast<unsigned char>(upper[to]))) ++to;
        const Face& f = large ? big : little;
        const char *p = upper.data() + i, *q = upper.data() + to;
        if (draw) {
          if (pass == 0) Line(f, at, y - (large ? b : bs), p, q, {kWhite, kWhite, 1, kWhite, edge, 0.95f});
          else Line(f, at, y - (large ? b : bs), p, q, {0x2B2326, 0x4E5296, 1});
        }
        at += Measure(f, p, q);
        i = to;
      }
      if (!draw) break;
    }
    return at - x;
  };
  for (;; big.size -= 1) {
    little.size = std::round(big.size * 0.80f);
    if (run(false) <= room || big.size < 16) break;
  }
  return run(true);
}

void DrawBanner(float x0, float y0, float x1, float y1, const std::string& name, const std::string& crumb, const std::string& line) {
  ImDrawList* dl = canvas.dl;
  const float h = y1 - y0, w = x1 - x0;
  dl->PushClipRect(ImVec2(x0, y0), ImVec2(x1, y1), true);
  // Sky in the morning mist: dark on the left, where the bow stands, light towards the right.
  dl->AddRectFilledMultiColor(ImVec2(x0, y0), ImVec2(x1, y1), Rgb(0x1C4248), Rgb(0x6C9A9A), Rgb(0xB9CFC9), Rgb(0x3D7072));
  Glow(ImVec2(x0 + w * 0.74f, y0 + h * 0.34f), w * 0.30f, h * 1.1f, Rgb(0xFFF1CC, 0.75f));
  Glow(ImVec2(x0 + w * 0.74f, y0 + h * 0.34f), h * 0.42f, h * 0.42f, Rgb(0xFFFBEA, 0.85f));
  Hills(x0, x1, y0 + h * 0.74f, h * 0.62f, 1.7f, 0x7FA9A8, 0.75f, h * 0.20f);
  Hills(x0, x1, y0 + h * 0.88f, h * 0.55f, 4.4f, 0x4C8182, 0.80f, h * 0.18f);
  Hills(x0, x1, y0 + h * 1.02f, h * 0.44f, 8.3f, 0x285A60, 0.90f, h * 0.12f);
  // Bands of mist, thin and long.
  for (int i = 0; i < 5; ++i) {
    const float cx = x0 + w * (0.12f + 0.21f * i), cy = y0 + h * (0.55f + 0.09f * ((i * 3) % 4));
    Glow(ImVec2(cx, cy), w * 0.20f, h * 0.10f, Rgb(kWhite, 0.30f));
  }
  // The fine lines of the game's bands run over the lower part, where the words are.
  const float band = y0 + h * 0.66f, hair = std::max(1.f, std::round(Px(1)));
  dl->AddRectFilledMultiColor(ImVec2(x0, band), ImVec2(x1, y1), Rgb(0x123A40, 0.88f), Rgb(0x123A40, 0.25f), Rgb(0x0C262B, 0.55f), Rgb(0x0C262B, 0.95f));
  for (float y = band + Px(3); y < y1; y += std::max(2.f, std::round(Px(3)))) Fade(x0, y, x1, y + hair, Rgb(0x0A2024, 0.42f), Rgb(0x0A2024, 0.10f));
  // Three seals on the right, the kingdoms' colours, half in the mist.
  const float s = h * 0.27f;
  DrawSeal(ImVec2(x1 - h * 1.62f, y0 + h * 0.40f), s, 0x2C4F9E, "\xE9\xAD\x8F", true, 0.80f);
  DrawSeal(ImVec2(x1 - h * 1.05f, y0 + h * 0.40f), s, 0xA8322A, "\xE5\x90\xB3", true, 0.80f);
  DrawSeal(ImVec2(x1 - h * 0.48f, y0 + h * 0.40f), s, 0x2C7A48, "\xE8\x9C\x80", true, 0.80f);

  // Heading, line and words, as on every screen of the game.
  const float size = h * 0.245f, left = x0 + Px(26);
  DrawBrush(ImVec2(left + size * 1.9f, y0 + h * 0.38f), size);
  Glow(ImVec2(left + w * 0.24f, band - h * 0.18f), w * 0.26f, h * 0.30f, Rgb(kWhite, 0.32f));
  DrawHeading(left + size * 1.1f, band - Px(9), h * 0.40f / canvas.scale, name, w * 0.60f);
  constexpr int kPoints = 40;
  ImVec2 at[kPoints];
  float width[kPoints], wide[kPoints];
  ImU32 white[kPoints], glow[kPoints];
  for (int i = 0; i < kPoints; ++i) {
    const float t = float(i) / (kPoints - 1);
    at[i] = ImVec2(left + (x1 - left) * t, band);
    width[i] = Px(3.6f - 1.6f * t), wide[i] = 0;
    const float a = std::min(1.f, t * 8) * std::min(1.f, (1 - t) * 6);
    white[i] = Rgb(kWhite, a), glow[i] = Rgb(0xBFE4E6, a * 0.35f);
  }
  Ribbon(at, wide, glow, kPoints, Px(9));
  Ribbon(at, width, white, kPoints, 1);
  const float low = (band + y1) * 0.5f + Px(1);
  const float crumb_width = Text(Label(22), left + size * 1.1f, low, Capitals(crumb), {kGold, kFire, 1, kWhite, std::max(1.f, std::round(Px(1.4f))), 0.95f});
  Text(Body(15.5f), left + size * 1.1f + crumb_width + Px(26), low, line, {0xE9F2F1, 0xE9F2F1, 1, 0, 0, 1, 0.9f}, 0, w * 0.6f);
  dl->PopClipRect();
}

void DrawSeal(ImVec2 c, float r, uint32_t colour, const std::string& letters, bool chinese, float strength) {
  ImDrawList* dl = canvas.dl;
  const auto diamond = [&](float k, ImU32 col, float line) {
    const ImVec2 p[4] = {{c.x, c.y - k}, {c.x + k, c.y}, {c.x, c.y + k}, {c.x - k, c.y}};
    line > 0 ? dl->AddPolyline(p, 4, col, line, ImDrawFlags_Closed) : dl->AddConvexPolyFilled(p, 4, col);
  };
  diamond(r * 1.06f, Rgb(kWhite, 0.85f * strength), 0);
  diamond(r * 0.97f, Rgb(colour, strength), 0);
  diamond(r * 0.80f, Rgb(kWhite, 0.90f * strength), std::max(1.f, r * 0.055f));
  if (letters.empty()) return;
  ImFont* font = chinese ? canvas.seal : canvas.title;
  if (!font || (chinese && !font->IsGlyphInFont(0x9B4F))) return;
  Face f = {font, std::round(r * (chinese ? 0.86f : letters.size() > 1 ? 0.62f : 0.86f)), 1, chinese ? 0 : 0.05f};
  if (chinese) {
    const ImVec2 size = f.font->CalcTextSizeA(f.size, FLT_MAX, 0, letters.c_str());
    dl->AddText(f.font, f.size, ImVec2(c.x - size.x * 0.5f, c.y - size.y * 0.5f), Rgb(kWhite, strength), letters.c_str());
  } else {
    Text(f, c.x, c.y, letters, Plain(kWhite, strength), 0.5f);
  }
}

void DrawTick(ImVec2 c, float r, int kind, bool paper) {
  ImDrawList* dl = canvas.dl;
  const uint32_t rgb = kind == 0 ? (paper ? kPaperGood : kGood) : kind == 1 ? (paper ? 0xB06A00 : kAlert) : paper ? 0x7C8686 : kGrey;
  const float line = std::max(1.5f, r * 0.24f);
  dl->AddCircleFilled(c, r, Rgb(rgb, 0.22f), 20);
  dl->AddCircle(c, r, Rgb(rgb, 0.85f), 20, std::max(1.f, r * 0.10f));
  if (kind == 0) {
    const ImVec2 p[3] = {{c.x - r * 0.45f, c.y + r * 0.02f}, {c.x - r * 0.10f, c.y + r * 0.40f}, {c.x + r * 0.50f, c.y - r * 0.38f}};
    dl->AddPolyline(p, 3, Rgb(rgb), line);
  } else if (kind == 1) {
    dl->AddLine(ImVec2(c.x, c.y - r * 0.50f), ImVec2(c.x, c.y + r * 0.12f), Rgb(rgb), line);
    dl->AddCircleFilled(ImVec2(c.x, c.y + r * 0.46f), line * 0.6f, Rgb(rgb));
  } else {
    dl->AddLine(ImVec2(c.x - r * 0.42f, c.y), ImVec2(c.x + r * 0.42f, c.y), Rgb(rgb), line);
  }
}

void DrawBackground(float x0, float y0, float x1, float y1) {
  canvas.dl->AddRectFilledMultiColor(ImVec2(x0, y0), ImVec2(x1, y1), Rgb(0x14343A), Rgb(0x1B4147), Rgb(0x0F282E), Rgb(0x0A1A1F));
  // One large, faint brush stroke, as the paper of the game's screens has.
  const float keep = canvas.alpha;
  canvas.alpha = 0.055f;
  DrawBrush(ImVec2(x1 - (x1 - x0) * 0.22f, y1 - (y1 - y0) * 0.26f), (y1 - y0) * 0.36f);
  canvas.alpha = keep;
}

}  // namespace look
