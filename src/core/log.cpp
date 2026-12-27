// dw6overhaul.log. LOG() only puts the line into a queue; a thread of its own writes the file.
// A write on the drawing thread can stop the game: on 2026-12-25 one stood still for 11.3 s because the
// drive with the log did not answer (docs/engine_fixes.md 3.11). The crash logger calls Flush() and DllMain
// calls Finish(), so the last lines before a crash or the end of the game get into the file too.
#include "core/log.h"

#include <windows.h>

#include <cstdio>
#include <cstring>
#include <cwchar>
#include <mutex>
#include <string>

#include "core/pacing.h"

namespace dw6::log {
namespace {
constexpr size_t kMostWaiting = 4 * 1024 * 1024;  // a drive that never answers must not eat the game's memory
constexpr DWORD kSlowMs = 100;                    // a write that takes longer is named in the log

HANDLE g_file = INVALID_HANDLE_VALUE;
HANDLE g_work = nullptr;  // set when a line waits
std::mutex g_queue_mutex;  // guards g_queue and g_dropped, never held during a write
std::mutex g_file_mutex;   // one writer at a time; taken before g_queue_mutex
std::string g_queue;
unsigned g_dropped = 0;

void Line(const char* text) {  // g_queue_mutex is held
  if (g_queue.size() > kMostWaiting) {
    ++g_dropped;
    return;
  }
  g_queue += text;
  g_queue += "\r\n";
}

void Stamp(char* out, size_t size) {
  SYSTEMTIME t;
  GetLocalTime(&t);
  std::snprintf(out, size, "[%02d:%02d:%02d.%03d] ", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
}

// Writes what waits. g_file_mutex is held, so the lines stay in order.
void Drain() {
  std::string text;
  {
    std::lock_guard lock(g_queue_mutex);
    text.swap(g_queue);
    if (g_dropped) {
      char note[96];
      std::snprintf(note, sizeof(note), "log: %u lines left out, the drive did not answer\r\n", g_dropped);
      text += note;
      g_dropped = 0;
    }
  }
  if (text.empty()) return;
  const ULONGLONG start = GetTickCount64();
  DWORD written = 0;
  if (g_file != INVALID_HANDLE_VALUE)
    WriteFile(g_file, text.data(), static_cast<DWORD>(text.size()), &written, nullptr);
  const ULONGLONG file_ms = GetTickCount64() - start;
  if (IsDebuggerPresent()) OutputDebugStringA(text.c_str());
  const ULONGLONG all_ms = GetTickCount64() - start;
  if (all_ms >= kSlowMs) {
    char when[32], note[160];
    Stamp(when, sizeof(when));
    std::snprintf(note, sizeof(note), "%slog: the drive took %llu ms for %u bytes (the game did not wait)", when,
                  file_ms, static_cast<unsigned>(text.size()));
    std::lock_guard lock(g_queue_mutex);
    Line(note);
  }
}

DWORD WINAPI Writer(void*) {
  for (;;) {
    WaitForSingleObject(g_work, INFINITE);
    std::lock_guard lock(g_file_mutex);
    Drain();
  }
}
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
  if (g_file != INVALID_HANDLE_VALUE) return;
  Rotate(path);
  g_file = CreateFileW(path, GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
  g_work = CreateEventW(nullptr, FALSE, FALSE, nullptr);
  // Called from DllMain: the thread starts to run when DllMain is done, the lines wait until then.
  if (HANDLE thread = CreateThread(nullptr, 0, Writer, nullptr, 0, nullptr)) CloseHandle(thread);
}

void Write(const char* fmt, ...) {
  const pacing::Scope timed(pacing::kLog);  // what a line costs the game, for the frame-time log
  char buf[1024];
  Stamp(buf, sizeof(buf));
  const size_t n = std::strlen(buf);
  va_list ap;
  va_start(ap, fmt);
  std::vsnprintf(buf + n, sizeof(buf) - n, fmt, ap);
  va_end(ap);
  {
    std::lock_guard lock(g_queue_mutex);
    Line(buf);
  }
  if (g_work) SetEvent(g_work);
}

bool Flush(unsigned wait_ms) {
  const ULONGLONG until = GetTickCount64() + wait_ms;
  while (!g_file_mutex.try_lock()) {  // the writer is in a write: it may be the drive that does not answer
    if (GetTickCount64() >= until) return false;
    Sleep(1);
  }
  Drain();
  g_file_mutex.unlock();
  return true;
}

void Finish() {
  // Every other thread is gone, perhaps in the middle of a line or a write: take no lock that could be theirs.
  if (!g_file_mutex.try_lock()) return;
  if (g_queue_mutex.try_lock()) {
    g_queue_mutex.unlock();
    Drain();
  }
  g_file_mutex.unlock();
}
}  // namespace dw6::log
