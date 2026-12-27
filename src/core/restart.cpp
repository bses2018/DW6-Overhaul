#include "core/restart.h"

#include <string>

#include "core/config.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::restart {
namespace {
constexpr wchar_t kWaitFor[] = L"DW6OV_WAIT_FOR";  // the process to wait for
constexpr DWORD kPatience = 20000;                 // ms; the window is gone long before that
constexpr uintptr_t kStopWork = 0x00402AB0;        // void(): the game's background work is to end
}  // namespace

void WaitForOther() {
  wchar_t text[16] = {};
  if (!GetEnvironmentVariableW(kWaitFor, text, 16)) return;
  SetEnvironmentVariableW(kWaitFor, nullptr);
  if (HANDLE other = OpenProcess(SYNCHRONIZE, FALSE, wcstoul(text, nullptr, 10))) {
    WaitForSingleObject(other, kPatience);
    CloseHandle(other);
  }
}

bool Start() {
  wchar_t exe[MAX_PATH] = {};
  if (const DWORD n = GetModuleFileNameW(nullptr, exe, MAX_PATH); !n || n == MAX_PATH) return false;
  std::wstring line = GetCommandLineW();
  STARTUPINFOW si = {sizeof(si)};
  PROCESS_INFORMATION pi = {};
  SetEnvironmentVariableW(kWaitFor, std::to_wstring(GetCurrentProcessId()).c_str());
  const BOOL ok = CreateProcessW(exe, line.data(), nullptr, nullptr, FALSE, NORMAL_PRIORITY_CLASS, nullptr,
                                 config::GameDir().c_str(), &si, &pi);
  const DWORD error = GetLastError();
  SetEnvironmentVariableW(kWaitFor, nullptr);
  if (!ok) {
    LOG("restart: the game could not be started again (error %lu)", error);
    return false;
  }
  LOG("restart: process %lu waits for this one to end", pi.dwProcessId);
  AllowSetForegroundWindow(pi.dwProcessId);
  CloseHandle(pi.hThread);
  CloseHandle(pi.hProcess);
  return true;
}

void Quit(HWND window) {
  if (!game::IsSupportedBuild()) {
    PostMessageA(window, WM_CLOSE, 0, 0);  // the game may ask
    return;
  }
  reinterpret_cast<void (*)()>(kStopWork)();
  DestroyWindow(window);
}

}  // namespace dw6::restart
