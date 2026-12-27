// "Restart the game" (src/core/restart.cpp) with this program in place of the game: it starts itself again, and the second
// copy must go on only after the first has ended, and never wait again. Exit code 0 when all is well.
//
//   restart_test
#include <windows.h>

#include <cstdio>
#include <string>

#include "core/config.h"
#include "core/log.h"
#include "core/restart.h"
#include "game/game.h"

namespace dw6 {
const std::wstring& config::GameDir() {
  static const std::wstring dir = [] {
    wchar_t path[MAX_PATH] = {};
    GetModuleFileNameW(nullptr, path, MAX_PATH);
    std::wstring p = path;
    return p.substr(0, p.rfind(L'\\') + 1);
  }();
  return dir;
}
bool game::IsSupportedBuild() { return false; }
void log::Write(const char*, ...) {}
}  // namespace dw6

int main() {
  const std::wstring note = dw6::config::GameDir() + L"restart_test.txt";
  const bool second = GetEnvironmentVariableW(L"DW6OV_WAIT_FOR", nullptr, 0) != 0;
  const ULONGLONG from = GetTickCount64();
  dw6::restart::WaitForOther();
  const ULONGLONG waited = GetTickCount64() - from;
  if (second) {
    wchar_t dir[MAX_PATH] = {};
    GetCurrentDirectoryW(MAX_PATH, dir);
    const bool folder = _wcsicmp((std::wstring(dir) + L"\\").c_str(), dw6::config::GameDir().c_str()) == 0;
    const bool clean = GetEnvironmentVariableW(L"DW6OV_WAIT_FOR", nullptr, 0) == 0;
    const bool normal = GetPriorityClass(GetCurrentProcess()) == NORMAL_PRIORITY_CLASS;
    if (FILE* f = _wfopen(note.c_str(), L"w")) {
      std::fprintf(f, "%s waited %llu ms, folder %d, clean %d, normal %d\n", waited >= 900 && waited < 5000 && folder && clean && normal ? "good" : "BAD", waited, folder, clean, normal);
      std::fclose(f);
    }
    return 0;
  }
  if (waited > 200) return std::puts("FAIL  a normal start waits"), 1;
  if (std::FILE* f = _wfopen(note.c_str(), L"r")) {  // the second call reads what the copy of the first one wrote
    char line[200] = {};
    std::fgets(line, sizeof(line), f);
    std::fclose(f);
    DeleteFileW(note.c_str());
    std::printf("%s", line);
    return std::string(line).starts_with("good") ? 0 : 1;
  }
  SetPriorityClass(GetCurrentProcess(), IDLE_PRIORITY_CLASS);
  if (!dw6::restart::Start()) return std::puts("FAIL  not started"), 1;
  if (GetEnvironmentVariableW(L"DW6OV_WAIT_FOR", nullptr, 0)) return std::puts("FAIL  the mark stays in this copy"), 1;
  Sleep(1500);
  std::puts("the copy waits; run this once more for its result");
  return 0;
}
