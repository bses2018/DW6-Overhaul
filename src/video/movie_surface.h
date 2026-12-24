#pragma once

#include <d3d9.h>

#include "video/movie_player.h"

namespace dw6::video {

// The Direct3D 9 side of an MP4 movie: the frame's planes are uploaded to dynamic textures and converted by a
// shader into one RGB texture, stored bottom-up as the game's own renderer stores its frames (the game draws
// it with v flipped). Render thread only.
class MovieSurface {
 public:
  ~MovieSurface() { Release(); }
  bool Create(IDirect3DDevice9* dev, const MovieInfo& info);  // black until the first Update
  bool Update(IDirect3DDevice9* dev, const MovieFrame& frame);  // inside a scene; the device state is kept
  void Release();                                             // also before a device Reset
  IDirect3DTexture9* texture() const { return rgb_; }

 private:
  bool Upload(IDirect3DTexture9* texture, const uint8_t* src, int pitch, int rows);

  MovieInfo info_;
  IDirect3DTexture9* luma_ = nullptr;
  IDirect3DTexture9* chroma_ = nullptr;
  IDirect3DTexture9* rgb_ = nullptr;
  IDirect3DVertexShader9* vs_ = nullptr;
  IDirect3DPixelShader9* ps_ = nullptr;
  IDirect3DVertexDeclaration9* decl_ = nullptr;
  IDirect3DStateBlock9* state_ = nullptr;
};

}  // namespace dw6::video
