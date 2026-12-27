#pragma once
#include <string>

#include "dw6ov_api.h"

namespace dw6::config {

// Directory containing DW6_WIN.exe (with trailing backslash).
const std::wstring& GameDir();

// Load dw6overhaul.ini (creating it with defaults if missing).
void Load();
// Persist the current settings to dw6overhaul.ini.
void Save();

// Mutable live settings. Bump Changed() after editing so consumers notice.
DW6OV_Settings& Get();
void Changed();

// Apply one setting by INI key with clamping. Returns false for unknown keys.
bool Set(const char* key, double value);

// What the menu shows of a setting. Unknown keys: Find returns false, Value 0.
struct Limits {
  double def, lo, hi;
};
bool Find(const char* key, Limits* out);
double Value(const char* key);

}  // namespace dw6::config
