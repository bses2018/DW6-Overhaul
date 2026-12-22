#pragma once

// Live FMV upscaling with AMD FSR 1 (movie_filter, movie_sharpness).
// See docs/re/movies.md.
namespace dw6::gfx::movie_filter {

void Install();        // redirects the movie quad's call into the sprite batcher (game build only)
void OnBeforeReset();  // releases D3DPOOL_DEFAULT resources
bool Hooked();         // the movie quad call is redirected (FSR and the aspect-ratio fit apply)

}  // namespace dw6::gfx::movie_filter
