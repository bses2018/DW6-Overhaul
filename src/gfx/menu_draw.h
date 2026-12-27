#pragma once
// The look of the overhaul menu (docs/overhaul_menu.md): the shapes and letters of Dynasty Warriors 6's own menu screens,
// drawn with lines and gradients. No picture of the game is used. All sizes are in pixels of the back buffer; `Px` turns a
// size authored for 1080p into them.

#include <string>
#include <vector>

#include <imgui.h>

namespace dw6::menu::draw {

// ---- colours of the game's screens, as they are on the display ---------------------------------------------------------
constexpr uint32_t kWhite = 0xFFFFFF;
constexpr uint32_t kInk = 0x0C1B20;       // behind everything
constexpr uint32_t kTeal = 0x4C8685;      // rows
constexpr uint32_t kTealDark = 0x12383C;  // the line under a row, the fine lines in it
constexpr uint32_t kSilver = 0xC9D8DA;
constexpr uint32_t kGold = 0xFFC23A;      // the focused row, top to bottom
constexpr uint32_t kFire = 0xE8331C;
constexpr uint32_t kChosen = 0xFFB52E;    // the choice that is set, and its glow
constexpr uint32_t kChosenGlow = 0xC8560A;
constexpr uint32_t kCream = 0xFFF4C4;     // the glow over the focused row
constexpr uint32_t kGrey = 0x93A0A2;      // cannot be changed now
constexpr uint32_t kPaper = 0xF1EFE8;     // information panels
constexpr uint32_t kPaperLine = 0x8E9A98;
constexpr uint32_t kIndigo = 0x33366B;    // their headings
constexpr uint32_t kPaperText = 0x2A2A33;
constexpr uint32_t kPaperAlert = 0xA83212;
constexpr uint32_t kAlert = 0xFFC977;     // the same on the dark rows

struct Canvas {
  ImDrawList* dl = nullptr;
  float scale = 1, alpha = 1;
  ImFont *title = nullptr, *label = nullptr, *text = nullptr;
};
extern Canvas g_canvas;

inline float Px(float at1080) { return at1080 * g_canvas.scale; }
ImU32 Rgb(uint32_t rgb, float alpha = 1);

// ---- letters ---------------------------------------------------------------------------------------------------------------
struct Face {
  ImFont* font;
  float size;
  float stretch = 1, slant = 0;
};
Face LabelFace(float at1080);  // the wide slanted capitals of the rows
Face TextFace(float at1080);

struct Ink {
  uint32_t top, bottom;
  float alpha = 1;
  uint32_t edge = 0;  // a line around the letters
  float edge_width = 0, edge_alpha = 1;
  float shadow = 0;  // of a dark shadow to the lower right
};
inline Ink Plain(uint32_t rgb, float alpha = 1) { return {rgb, rgb, alpha}; }

float Width(const Face& face, const std::string& text);
// One line; `y` is the middle of the capitals. Wider than `room`, it is drawn smaller. Returns the width drawn.
float Text(const Face& face, float x, float y, const std::string& text, const Ink& ink, float align = 0, float room = 1e9f);
// Text broken into lines between x and x + width, from the top `y`. Returns the height; draw = false only measures.
float Paragraph(const Face& face, float x, float y, float width, const std::string& text, const Ink& ink, bool draw = true);
float LineHeight(const Face& face);
std::string Capitals(std::string text);

// What has been written, for tests/menu_test.cpp. Null in the game.
struct Written {
  std::string text;
  ImVec2 a, b;
  float shrunk;  // 1: as large as it was meant
  float size;    // of the letters, in pixels
};
extern std::vector<Written>* g_written;

// ---- shapes -----------------------------------------------------------------------------------------------------------------
// A mesh of rows x cols points, row by row, with a colour in each.
void Mesh(const ImVec2* points, const ImU32* colours, int rows, int cols);
void Fade(float x0, float y0, float x1, float y1, ImU32 left, ImU32 right);  // a rectangle, left to right
void Glow(ImVec2 centre, float rx, float ry, ImU32 colour);                  // strongest in the middle

// The silver bow on the left that the rows start from. It reaches from y0 to y1; x is where it is furthest left.
struct Bow {
  float x, y0, y1, depth;
  float At(float y) const;  // its inner edge
};
void DrawBow(const Bow& bow);
void DrawBead(const Bow& bow, float y);  // the light on it at the focused row

// A row: a teal band with fine lines, from the bow to x1, where it fades out.
void DrawRow(float x0, float y0, float x1, float y1, float strength);
void DrawFocus(float x0, float y0, float x1, float y1, float strength);
// The heading of a screen on its teal brush stroke, with the line that runs to x1. y: the line.
void DrawTitle(float x, float y, float x1, const std::string& name, const std::string& crumb);
// A bright panel for information, with the game's double lines above and below.
void DrawPaper(float x0, float y0, float x1, float y1);
// 15 rising blocks, `part` (0 to 1) of them lit.
void DrawBlocks(float x0, float y0, float x1, float y1, float part, bool blocked);
void DrawArrow(ImVec2 centre, float size, bool right, ImU32 colour);

// ---- buttons ----------------------------------------------------------------------------------------------------------------
enum class Button { kUpDown, kLeftRight, kConfirm, kBack, kReset, kPageLeft, kPageRight };
// In the icons of the controller or keyboard in use; x is the left, y the middle. Returns the width.
float DrawButton(Button button, float x, float y, float height, bool draw = true);

}  // namespace dw6::menu::draw
