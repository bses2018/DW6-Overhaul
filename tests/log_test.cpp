// Host test of src/core/log.cpp and crash.cpp: the game must not wait for the drive with the log, and no line
// may be missing after a crash or at the end of the process.
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DUNICODE /DNOMINMAX /I src /I include tests\log_test.cpp
//      src\core\log.cpp src\core\crash.cpp user32.lib
//   log_test.exe <empty work folder>
#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <fstream>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "core/crash.h"
#include "core/log.h"
#include "core/pacing.h"

namespace dw6::pacing {
bool Enter() { return false; }
void Leave(Cost, int64_t, bool) {}
int64_t Now() { return 0; }
}  // namespace dw6::pacing

static int g_failed = 0;
static void Check(bool ok, const char* what) {
  std::printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
  if (!ok) ++g_failed;
}

static std::string ReadAll(const std::wstring& path) {
  std::ifstream f(path.c_str(), std::ios::binary);
  std::stringstream s;
  s << f.rdbuf();
  return s.str();
}

static size_t Count(const std::string& text, const std::string& what) {
  size_t n = 0;
  for (size_t at = text.find(what); at != std::string::npos; at = text.find(what, at + what.size())) ++n;
  return n;
}

static double Ms() {
  LARGE_INTEGER c, f;
  QueryPerformanceCounter(&c);
  QueryPerformanceFrequency(&f);
  return 1000.0 * static_cast<double>(c.QuadPart) / static_cast<double>(f.QuadPart);
}

// The child processes: one mode each.
static int Child(const std::wstring& mode, const std::wstring& path) {
  dw6::log::Init(path.c_str());
  if (mode == L"crash") {
    dw6::crash::Install();
    for (int i = 0; i < 500; ++i) LOG("before the crash %d.", i);
    SetErrorMode(SEM_NOGPFAULTERRORBOX | SEM_FAILCRITICALERRORS);
    *reinterpret_cast<volatile int*>(static_cast<uintptr_t>(0x98)) = 1;
  }
  if (mode == L"end") {
    for (int i = 0; i < 500; ++i) LOG("before the end %d.", i);
    dw6::log::Finish();  // as DllMain does
    TerminateProcess(GetCurrentProcess(), 0);
  }
  return 9;
}

static DWORD RunChild(const wchar_t* mode, const std::wstring& path) {
  wchar_t exe[MAX_PATH];
  GetModuleFileNameW(nullptr, exe, MAX_PATH);
  std::wstring line = L"\"" + std::wstring(exe) + L"\" --" + mode + L" \"" + path + L"\"";
  STARTUPINFOW si = {sizeof(si)};
  PROCESS_INFORMATION pi = {};
  if (!CreateProcessW(exe, line.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) return 0xFFFFFFFF;
  WaitForSingleObject(pi.hProcess, 20000);
  DWORD code = 0;
  GetExitCodeProcess(pi.hProcess, &code);
  CloseHandle(pi.hThread);
  CloseHandle(pi.hProcess);
  return code;
}

int wmain(int argc, wchar_t** argv) {
  if (argc == 3 && argv[1][0] == L'-') return Child(argv[1] + 2, argv[2]);
  if (argc != 2) return std::puts("log_test.exe <empty work folder>"), 2;
  const std::wstring dir = argv[1];

  const DWORD crashed = RunChild(L"crash", dir + L"\\crash.log");
  std::string text = ReadAll(dir + L"\\crash.log");
  Check(crashed == EXCEPTION_ACCESS_VIOLATION, "the crash still ends the process as before");
  Check(Count(text, "before the crash ") == 500, "crash: all lines before it are in the file");
  Check(Count(text, "crash: C0000005 at ") == 1 && Count(text, "(write 00000098)") == 1, "crash: the address is in the file");
  Check(Count(text, "crash: eax=") == 1 && Count(text, "crash:   [esp+") > 0, "crash: registers and stack are in the file");

  RunChild(L"end", dir + L"\\end.log");
  text = ReadAll(dir + L"\\end.log");
  Check(Count(text, "before the end ") == 500, "end of the process: all lines are in the file");
  Check(Count(text, "\r\n") == Count(text, "\n") && !text.empty(), "line ends as before (CR LF)");

  // A drive that does not answer: a pipe nobody reads. A write into it stands still as soon as it is full.
  const wchar_t* name = L"\\\\.\\pipe\\dw6_log_test";
  // Init renames the last log first, and that opens and closes one of the pipe's ends; so there are several.
  HANDLE ends[8], pipe = nullptr;
  for (HANDLE& end : ends)
    end = CreateNamedPipeW(name, PIPE_ACCESS_INBOUND, PIPE_TYPE_BYTE | PIPE_WAIT, 8, 512, 512, 0, nullptr);
  dw6::log::Init(name);
  LOG("first line");
  for (int i = 0; i < 100 && !pipe; ++i, Sleep(10))
    for (HANDLE end : ends) {
      DWORD waiting = 0;
      if (PeekNamedPipe(end, nullptr, 0, nullptr, &waiting, nullptr) && waiting) pipe = end;
    }
  Check(pipe != nullptr, "the test's drive has the log");
  if (!pipe) TerminateProcess(GetCurrentProcess(), 1);
  double worst = 0;
  std::atomic<int> lines{0};
  std::vector<std::thread> threads;
  std::mutex worst_mutex;
  for (int t = 0; t < 4; ++t)
    threads.emplace_back([&, t] {
      for (int i = 0; i < 2000; ++i) {
        const double start = Ms();
        LOG("thread %d line %05d.", t, i);
        const double took = Ms() - start;
        std::lock_guard lock(worst_mutex);
        worst = std::max(worst, took);
        ++lines;
      }
    });
  for (std::thread& t : threads) t.join();
  Sleep(1500);
  std::printf("      slowest line %.2f ms\n", worst);
  Check(lines == 8000 && worst < 100, "the drive stands still: 8,000 lines from four threads, none waited for it");
  double start = Ms();
  Check(!dw6::log::Flush(200) && Ms() - start < 400, "the drive stands still: a crash waits only its limit");
  start = Ms();
  dw6::log::Finish();
  Check(Ms() - start < 100, "the drive stands still: the end of the process does not wait");

  // The drive answers again.
  std::string got;
  std::thread reader([&] {
    char buf[4096];
    DWORD n = 0;
    while (Count(got, "the game did not wait") == 0 && ReadFile(pipe, buf, sizeof(buf), &n, nullptr) && n) {
      got.append(buf, n);
      if (Count(got, "line 01999.") == 4) LOG("one more line");  // the note goes with the next line
    }
  });
  reader.join();
  Check(Count(got, " line ") == 8000, "the drive answers again: every line arrives");
  bool order = true;
  for (int t = 0; t < 4; ++t) {
    size_t at = 0;
    for (int i = 0; i < 2000 && order; ++i) {
      char want[64];
      std::snprintf(want, sizeof(want), "thread %d line %05d.\r\n", t, i);
      at = got.find(want, at);
      order = at != std::string::npos;
    }
  }
  Check(order, "each thread's lines are in order and whole");
  Check(Count(got, "log: the drive took ") >= 1, "the log names the slow write");
  std::printf(g_failed ? "%d FAILED\n" : "all checks passed\n", g_failed);
  std::fflush(stdout);
  TerminateProcess(GetCurrentProcess(), g_failed ? 1 : 0);
}
