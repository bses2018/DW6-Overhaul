#pragma once
#include <cstdarg>

namespace dw6::log {
void Init(const wchar_t* path);
void Write(const char* fmt, ...);  // never waits for the drive: a thread of its own writes the lines
// Writes the waiting lines now, on this thread. For a crash: the process may end right after.
// False when the writer thread still held the file after wait_ms.
bool Flush(unsigned wait_ms);
void Finish();  // the last lines when the process ends (DLL_PROCESS_DETACH)
}  // namespace dw6::log

#define LOG(...) ::dw6::log::Write(__VA_ARGS__)
