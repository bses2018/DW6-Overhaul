#pragma once
#include <d3d9.h>

// Controller button prompts. The PC build only ships keyboard key caps (Enter,
// Esc, arrows) in its UI atlas; this repaints those cells with pad glyphs
// (Xbox letters, PlayStation symbols or Nintendo letters) and back, following the
// device in use or the Button prompts setting.
namespace dw6::gfx::prompts {

void OnSetTexture(IDirect3DBaseTexture9* tex);  // render thread, before the real SetTexture
void OnPresent(HWND game_window);               // tracks keyboard use for automatic prompts

// The glyph set in use now (setting, or the last-used device when Automatic).
enum class Active : int { Keyboard = -1, Xbox = 1, PlayStation = 2, Nintendo = 3 };
Active ActiveStyle();

}  // namespace dw6::gfx::prompts
