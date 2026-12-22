#include "core/log.h"

#include <windows.h>

#include <cstdio>
#include <cwchar>
#include <mutex>

#include "core/pacing.h"

namespace dw6::log {
namespace {
FILE* g_file = nullptr;
std::mutex g_mutex;
}  // namespace

// Keeps the last three sessions: path -> path.1 -> path.2 -> path.3, so a crash log
// survives the next launch.
static void Rotate(const wchar_t* path) {
  constexpr int kKeep = 3;
  wchar_t from[MAX_PATH], to[MAX_PATH];
  for (int i = kKeep; i >= 1; --i) {
    if (i == 1)
      std::swprintf(from, MAX_PATH, L"%s", path);
    else
      std::swprintf(from, MAX_PATH, L"%s.%d", path, i - 1);
    std::swprintf(to, MAX_PATH, L"%s.%d", path, i);
    MoveFileExW(from, to, MOVEFILE_REPLACE_EXISTING);
  }
}

void Init(const wchar_t* path) {
  std::lock_guard lock(g_mutex);
  if (g_file) return;
  Rotate(path);
  g_file = _wfsopen(path, L"w", _SH_DENYWR);
}

void Write(const char* fmt, ...) {
  const pacing::Scope timed(pacing::kLog);  // synchronous write + flush: timed for the frame-time log
  char buf[1024];
  SYSTEMTIME t;
  GetLocalTime(&t);
  int n = std::snprintf(buf, sizeof(buf), "[%02d:%02d:%02d.%03d] ", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
  va_list ap;
  va_start(ap, fmt);
  std::vsnprintf(buf + n, sizeof(buf) - n, fmt, ap);
  va_end(ap);
  std::lock_guard lock(g_mutex);
  if (g_file) {
    std::fputs(buf, g_file);
    std::fputc('\n', g_file);
    std::fflush(g_file);
  }
  OutputDebugStringA(buf);
  OutputDebugStringA("\n");
}
}  // namespace dw6::log
