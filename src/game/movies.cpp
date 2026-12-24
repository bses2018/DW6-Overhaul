// Movie overrides: <game>\mods\movie\movieNNN.mp4 or .wmv replaces movie\movieNNN.wmv.
//
// FUN_006231d0 formats L"%s\\movie\\movie%03d.wmv" into a 0x104-wchar stack
// buffer and passes it to the player's open routine FUN_00622a30 (__stdcall:
// player, path, float; returns an HRESULT). The call at 0x0062329B is redirected here:
//  - an .mp4 is opened by our own Media Foundation player (src/video), which fills
//    the game's player object, so FUN_00622a30 does not run at all. If the file cannot
//    be played for any reason, the game goes on as if it were not there;
//  - a .wmv only replaces the path. FUN_00622a30 builds a DirectShow graph around the
//    WM ASF Reader, so that file must be ASF (WMV3/VC-1/WMV2 + WMA). The Xbox 360 disc
//    carries the same 192 movies at 1280x720 and 2-5x the bitrate with 5.1 audio;
//    tools/x360/extract_movies.py copies them into mods\movie.
#include <windows.h>
#include <d3d9.h>

#include <cwchar>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "gfx/movie_filter.h"
#include "video/movie_shell.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kOpenCall = 0x0062329B;  // call FUN_00622a30
constexpr uintptr_t kOpenMovie = 0x00622A30;
constexpr uintptr_t kSprites = 0x0075C650;  // -> sprite batcher
constexpr size_t kSpritesDevice = 0xF8;     // IDirect3DDevice9*
constexpr size_t kPathChars = 0x104;

using OpenMovieFn = HRESULT(__stdcall*)(void* player, const wchar_t* path, float frame_rate);

IDirect3DDevice9* GameDevice() {
  auto* sprites = *reinterpret_cast<uint8_t**>(kSprites);
  return sprites ? *reinterpret_cast<IDirect3DDevice9**>(sprites + kSpritesDevice) : nullptr;
}

bool FileExists(const std::wstring& path) {
  const DWORD attr = GetFileAttributesW(path.c_str());
  return attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_DIRECTORY);
}

// The caller keeps its state in ebx, esi and edi only and passes everything on the stack, so a plain
// __stdcall function stands in for FUN_00622a30.
HRESULT __stdcall Hook_OpenMovie(void* player, wchar_t* path, float frame_rate) {
  const wchar_t* name = path ? std::wcsrchr(path, L'\\') : nullptr;
  if (name && player) {
    const std::wstring wmv = config::GameDir() + L"mods\\movie" + name;
    const std::wstring mp4 = wmv.substr(0, wmv.rfind(L'.')) + L".mp4";
    if (FileExists(mp4)) {
      std::string why;
      if (video::OpenMp4(static_cast<video::GameMoviePlayer*>(player), mp4.c_str(), frame_rate, &GameDevice, &why))
        return S_OK;
      LOG("movie: cannot play %ls (%s), using the WMV", mp4.c_str(), why.c_str());
    }
    if (FileExists(wmv)) {
      if (wmv.size() < kPathChars) {
        wcscpy_s(path, kPathChars, wmv.c_str());
        LOG("movie: playing override %ls", path);
      } else {
        LOG("movie: override path too long, ignored: %ls", wmv.c_str());
      }
    }
  }
  return reinterpret_cast<OpenMovieFn>(kOpenMovie)(player, path, frame_rate);
}

}  // namespace

void InstallMovieOverrides() {
  gfx::movie_filter::Install();  // FSR 1 upscaling of the movie quad (independent of the overrides)
  static const uint8_t sig[] = {0xE8};  // call rel32 to FUN_00622a30
  const auto rel = static_cast<int32_t>(kOpenMovie - (kOpenCall + 5));
  if (!hooks::Matches(kOpenCall, sig, 1) ||
      *reinterpret_cast<const int32_t*>(kOpenCall + 1) != rel) {
    LOG("movie: call site mismatch, overrides disabled");
    return;
  }
  const auto new_rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&Hook_OpenMovie) - (kOpenCall + 5));
  if (hooks::WriteValue(kOpenCall + 1, new_rel))
    LOG("movie: mods\\movie overrides enabled (.mp4, .wmv)");
}

}  // namespace dw6::game
