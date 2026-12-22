#pragma once
#include <cstdarg>

namespace dw6::log {
void Init(const wchar_t* path);
void Write(const char* fmt, ...);
}  // namespace dw6::log

#define LOG(...) ::dw6::log::Write(__VA_ARGS__)
