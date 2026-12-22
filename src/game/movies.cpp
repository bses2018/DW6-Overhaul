// Movie overrides: <game>\mods\movie\movieNNN.wmv replaces movie\movieNNN.wmv.
//
// FUN_006231d0 formats L"%s\\movie\\movie%03d.wmv" into a 0x104-wchar stack
// buffer and passes it to the player's open routine FUN_00622a30 (__stdcall:
// player, path, float). That routine builds a DirectShow graph around the WM
// ASF Reader, so a replacement must still be ASF (WMV3/VC-1 + WMA). The Xbox
// 360 disc carries the same 192 movies at 1280x720 and 2-5x the bitrate with
// 5.1 audio; tools/x360/extract_movies.py copies them into mods\movie.
//
// The call at 0x0062329B is redirected through a thunk that rewrites the path
// in place before jumping to the original routine.
#include <windows.h>

#include <cwchar>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "gfx/movie_filter.h"

namespace dw6::game {
namespace {

constexpr uintptr_t kOpenCall = 0x0062329B;     // call FUN_00622a30
constexpr uintptr_t kOpenMovie = 0x00622A30;
constexpr size_t kPathChars = 0x104;

void __stdcall RedirectMoviePath(wchar_t* path) {
  if (!path) return;
  const wchar_t* name = std::wcsrchr(path, L'\\');
  if (!name) return;
  const std::wstring candidate = config::GameDir() + L"mods\\movie" + name;
  const DWORD attr = GetFileAttributesW(candidate.c_str());
  if (attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_DIRECTORY)) return;
  if (candidate.size() >= kPathChars) {
    LOG("movie: override path too long, ignored: %ls", candidate.c_str());
    return;
  }
  wcscpy_s(path, kPathChars, candidate.c_str());
  LOG("movie: playing override %ls", path);
}

// Stack on entry: [esp] return, [esp+4] player, [esp+8] path, [esp+12] float.
__declspec(naked) void Thunk_OpenMovie() {
  __asm {
    pushad
    push dword ptr [esp + 32 + 8]
    call RedirectMoviePath
    popad
    mov eax, kOpenMovie
    jmp eax
  }
}

}  // namespace

void InstallMovieOverrides() {
  gfx::movie_filter::Install();  // FSR 1 upscaling of the movie quad (independent of the path redirect)
  static const uint8_t sig[] = {0xE8};  // call rel32 to FUN_00622a30
  const auto rel = static_cast<int32_t>(kOpenMovie - (kOpenCall + 5));
  if (!hooks::Matches(kOpenCall, sig, 1) ||
      *reinterpret_cast<const int32_t*>(kOpenCall + 1) != rel) {
    LOG("movie: call site mismatch, overrides disabled");
    return;
  }
  const auto new_rel = static_cast<int32_t>(reinterpret_cast<uintptr_t>(&Thunk_OpenMovie) - (kOpenCall + 5));
  if (hooks::WriteValue(kOpenCall + 1, new_rel))
    LOG("movie: mods\\movie overrides enabled");
}

}  // namespace dw6::game
