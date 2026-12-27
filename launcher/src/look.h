// SPDX-License-Identifier: GPL-2.0-or-later
// The look: the shapes and letters of Dynasty Warriors 6's menu screens, drawn with lines and gradients. No picture of the
// game is in this program. Bow, row, focus, title, paper and blocks were adapted from the overhaul's own in-game menu
// (src/gfx/menu_draw.cpp of this repository, MIT licence); the banner, the seals and the covers are new here.
#pragma once
#include <cstdint>
#include <string>

#include "imgui.h"

namespace look {

constexpr uint32_t kWhite = 0xFFFFFF, kInk = 0x0C1B20, kDeep = 0x0F262C, kTeal = 0x4C8685, kTealDark = 0x12383C, kSilver = 0xC9D8DA;
constexpr uint32_t kGold = 0xFFC23A, kFire = 0xE8331C, kChosen = 0xFFB52E, kChosenGlow = 0xC8560A, kCream = 0xFFF4C4;
constexpr uint32_t kGrey = 0x93A0A2, kSoft = 0xBFD0D2, kPaper = 0xF1EFE8, kPaperLine = 0x8E9A98, kIndigo = 0x33366B, kPaperText = 0x2A2A33;
constexpr uint32_t kPaperAlert = 0xA83212, kAlert = 0xFFC977, kGood = 0x8FD694, kPaperGood = 0x2B7A3A;

struct Canvas {
  ImDrawList* dl = nullptr;
  float scale = 1, alpha = 1;
  ImFont *title = nullptr, *label = nullptr, *text = nullptr, *seal = nullptr;
};
extern Canvas canvas;

inline float Px(float size) { return size * canvas.scale; }
ImU32 Rgb(uint32_t rgb, float alpha = 1);

struct Face {
  ImFont* font;
  float size, stretch = 1, slant = 0;
};
Face Title(float size);
Face Label(float size);  // the wide slanted capitals of the rows
Face Body(float size);

struct Ink {
  uint32_t top, bottom;
  float alpha = 1;
  uint32_t edge = 0;
  float edge_width = 0, edge_alpha = 1, shadow = 0;
};
inline Ink Plain(uint32_t rgb, float alpha = 1) { return {rgb, rgb, alpha}; }

float Width(const Face& face, const std::string& text);
// One line; y is the middle of the capitals. Wider than `room`, it is drawn smaller. Returns the width drawn.
float Text(const Face& face, float x, float y, const std::string& text, const Ink& ink, float align = 0, float room = 1e9f);
// Text in lines between x and x + width, from the top y. Returns the height; draw = false only measures.
float Paragraph(const Face& face, float x, float y, float width, const std::string& text, const Ink& ink, bool draw = true);
std::string Capitals(std::string text);

void Fade(float x0, float y0, float x1, float y1, ImU32 left, ImU32 right);
void Glow(ImVec2 centre, float rx, float ry, ImU32 colour);

struct Bow {
  float x, y0, y1, depth;
  float At(float y) const;
};
void DrawBow(const Bow& bow);
void DrawBead(const Bow& bow, float y);
void DrawRow(float x0, float y0, float x1, float y1, float strength);
void DrawFocus(float x0, float y0, float x1, float y1, float strength);
void DrawPaper(float x0, float y0, float x1, float y1);
void DrawBlocks(float x0, float y0, float x1, float y1, float part, bool blocked);
void DrawArrow(ImVec2 centre, float size, bool right, ImU32 colour);
// Two sizes of capitals on one line, dark violet to indigo with a white edge. y: the foot of the letters.
float DrawHeading(float x, float y, float size, const std::string& name, float room);
void DrawBrush(ImVec2 centre, float size);
// The banner over the whole width: hills in the mist, the brush stroke, the game's name and how to open the menu.
void DrawBanner(float x0, float y0, float x1, float y1, const std::string& name, const std::string& crumb, const std::string& line);
// A seal: a square standing on its corner, as the kingdoms have on the character select screen.
void DrawSeal(ImVec2 centre, float size, uint32_t colour, const std::string& letters, bool chinese, float strength);
void DrawTick(ImVec2 centre, float size, int kind, bool paper);  // 0 good, 1 attention, 2 missing
void DrawBackground(float x0, float y0, float x1, float y1);

}  // namespace look
