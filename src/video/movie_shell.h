#pragma once

#include <d3d9.h>

#include <cstdint>
#include <string>

#include "video/movie_player.h"

namespace dw6::video {

// The game's movie player object (0x60 bytes, built by FUN_00622850), as FUN_00622a30 leaves it.
struct GameMoviePlayer {
  int32_t state;       // +0x00: 0 over, 1 opened, 2 playing, 4 closed
  void* graph;         // +0x04: IGraphBuilder, asked only for IBasicAudio
  void* control;       // +0x08: IMediaControl
  void* seeking;       // +0x0C: IMediaSeeking
  void* event;         // +0x10: IMediaEvent
  void* filter;        // +0x14: the renderer's IBaseFilter, only released
  void* renderer;      // +0x18: the renderer object itself, read field by field
  float frame_rate;    // +0x1C: unit of the game's movie time (subtitles)
  int32_t rect[4];     // +0x20: x, y, width, height on screen; set by FUN_006231d0 afterwards
  float aspect;        // +0x30
  int32_t loop;        // +0x34
};
static_assert(sizeof(void*) != 4 || sizeof(GameMoviePlayer) == 0x38);

using GetDeviceFn = IDirect3DDevice9* (*)();

// Opens an MP4 and puts it into the game's player in place of the DirectShow graph. The game then plays, polls,
// skips and closes it through the same interfaces. False: `player` is untouched, use the stock routine.
bool OpenMp4(GameMoviePlayer* player, const wchar_t* path, float frame_rate, GetDeviceFn device, std::string* why,
             const OpenOptions& options = {});

// Before the movie quad is drawn, inside the scene. kStock: no MP4 is playing. kNothing: there is no picture to
// draw. kReady: the movie texture holds the current frame.
enum class QuadState { kStock, kNothing, kReady };
QuadState PrepareQuad(IDirect3DDevice9* dev);

void OnBeforeReset();

}  // namespace dw6::video
