#pragma once
#include <d3d9.h>

// The energy flames of the evolved outfit ([Quality] evolved_aura 2 and 3; docs/re/evolved_glow.md).
namespace dw6::gfx::aura_glow {

void OnPresent(IDirect3DDevice9* dev);  // frame boundary; installs the hooks the first time the setting has the flames
void OnBeforeReset();                   // releases what is in video memory

// Render thread: the player (0 or 1) whose body the game is drawing at this moment, 2 for a player's horse, else -1.
extern int g_player;
void RepeatDraw(IDirect3DDevice9* dev, D3DPRIMITIVETYPE type, INT base, UINT min_index, UINT num_vertices, UINT start,
                UINT count);
inline void OnDrawIndexed(IDirect3DDevice9* dev, D3DPRIMITIVETYPE type, INT base, UINT min_index, UINT num_vertices,
                          UINT start, UINT count) {
  if (g_player >= 0) RepeatDraw(dev, type, base, min_index, num_vertices, start, count);
}

}  // namespace dw6::gfx::aura_glow
