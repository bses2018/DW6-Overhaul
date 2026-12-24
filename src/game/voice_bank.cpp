// Larger voice bank: lifts the exe's voice id bound (docs/re/voices.md).
//
// sound/voice/voiceidx.bin holds {offset, size} per voice id; the id is the
// index. The PC bank has 4016 clips and the exe hard-codes that count in four
// compares. PS2-only lines are ported as ids 4017+ (PS2 id + 340, built by
// tools/audio/voice_port.py) into a loose replacement bank under
// mods\sound\voice\. When that loose index is installed, the compares are moved
// to its count; otherwise nothing is patched and ids >= 4016 stay silent.
//
// [Audio] voice_language=1 selects the Japanese bank in mods\sound\voice_jp\
// (voice_port.py jpbank: JP PC clips 0-4015 + the English tail), which
// loose_files.cpp then serves for the same two entries. The bound follows the
// index actually served.
//
// The same setting selects the Japanese battle shouts and grunts: the sound
// effect bank in mods\sound\se_jp\ (tools/audio/se_port.py). It has the stock
// bank's 134 rows and is no larger, so nothing in the exe changes: the game
// reads each row by {offset, size} from the index (FUN_0059c7b0) into buffers of
// that size.

#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"

namespace dw6::game {
namespace {

constexpr uint32_t kPcVoices = 4016;
constexpr uint32_t kMaxVoices = 0x4000;  // sanity limit for the loose index

// imm32 operands holding the vanilla count (4016) or count - 1.
struct Bound {
  uintptr_t va;        // address of the imm32
  uint32_t expect;     // vanilla value
  int minus_one;       // 1: holds count - 1
  const char* what;
};

constexpr Bound kBounds[] = {
    {0x59F386, 0xFAF, 1, "FUN_0059f370 play: cmp eax,0xFAF / ja"},
    {0x59F2DA, 0xFAF, 1, "FUN_0059f2d0: cmp esi,0xFAF / ja"},
    {0x59F35B, 0xFB0, 0, "slot busy test: cmp ecx,0xFB0 / jge"},
    {0x59ECA9, 0xFB0, 0, "slot update: cmp ecx,0xFB0 / jge"},
};

// Folder (under the game folder) of the loose bank that is served.
const wchar_t* LooseVoiceDir() { return UseJapaneseVoices() ? L"mods\\sound\\voice_jp\\" : L"mods\\sound\\voice\\"; }

// A whole bank: index count in 1..kMaxVoices, second dword 0, every clip inside voice.bin.
bool ValidBank(const std::wstring& dir, uint32_t* count) {
  FILE* f = _wfopen((dir + L"voiceidx.bin").c_str(), L"rb");
  if (!f) return false;
  uint32_t head[2] = {};
  bool ok = fread(head, sizeof(uint32_t), 2, f) == 2 && head[1] == 0 && head[0] > 0 && head[0] <= kMaxVoices;
  std::vector<uint32_t> pairs(ok ? 2 * head[0] : 0);
  ok = ok && fread(pairs.data(), sizeof(uint32_t), pairs.size(), f) == pairs.size();
  fclose(f);
  if (!ok) return false;
  WIN32_FILE_ATTRIBUTE_DATA bin = {};
  if (!GetFileAttributesExW((dir + L"voice.bin").c_str(), GetFileExInfoStandard, &bin) || bin.nFileSizeHigh) return false;
  for (uint32_t i = 0; i < head[0]; ++i)
    if (static_cast<uint64_t>(pairs[2 * i]) + pairs[2 * i + 1] > bin.nFileSizeLow) return false;
  *count = head[0];
  return true;
}

constexpr uint32_t kSeRows = 134;           // 67 pairs of _HBW header + _DBW data
constexpr uint32_t kSeBankMax = 72286144;    // the stock se.bin: a larger file could only be served past the BIN end

// A whole sound effect bank: 134 rows in file order, inside a se.bin no larger than the stock one, with the right magic
// on every row and the row's own size in it.
bool ValidSeBank(const std::wstring& dir, const char** why) {
  uint32_t head[2] = {}, rows[2 * kSeRows] = {};
  *why = "seidx.bin is missing";
  FILE* f = _wfopen((dir + L"seidx.bin").c_str(), L"rb");
  if (!f) return false;
  const bool ok = fread(head, sizeof(uint32_t), 2, f) == 2 && head[0] == kSeRows && head[1] == 0 &&
                  fread(rows, sizeof(uint32_t), 2 * kSeRows, f) == 2 * kSeRows;
  fclose(f);
  *why = "seidx.bin is not an index of 134 rows";
  if (!ok) return false;
  *why = "se.bin is missing";
  f = _wfopen((dir + L"se.bin").c_str(), L"rb");
  if (!f) return false;
  _fseeki64(f, 0, SEEK_END);
  const int64_t size = _ftelli64(f);
  *why = size > kSeBankMax ? "se.bin is larger than the stock bank" : nullptr;
  uint64_t end = 0;
  for (uint32_t i = 0; i < kSeRows && !*why; ++i) {
    const uint32_t off = rows[2 * i], len = rows[2 * i + 1];
    uint32_t row[3] = {};  // "_HBW0000" / "_DBW0000", size
    if (off < end || len < sizeof(row) || static_cast<uint64_t>(off) + len > static_cast<uint64_t>(size) ||
        _fseeki64(f, off, SEEK_SET) != 0 || fread(row, 1, sizeof(row), f) != sizeof(row) ||
        memcmp(row, i % 2 ? "_DBW0000" : "_HBW0000", 8) != 0 || row[2] != len)
      *why = "seidx.bin and se.bin do not match";
    end = static_cast<uint64_t>(off) + len;
  }
  fclose(f);
  return !*why;
}

// First dword of the served loose voiceidx.bin, or 0 when absent or unreadable.
uint32_t LooseVoiceCount() {
  const std::wstring path = config::GameDir() + LooseVoiceDir() + L"voiceidx.bin";
  FILE* f = _wfopen(path.c_str(), L"rb");
  if (!f) return 0;
  uint32_t head[2] = {};
  const size_t got = fread(head, sizeof(uint32_t), 2, f);
  fseek(f, 0, SEEK_END);
  const long size = ftell(f);
  fclose(f);
  if (got != 2 || head[1] != 0) return 0;
  // count, 0, then {offset, size} per clip (padded to 16 bytes).
  if (size < 0 || static_cast<unsigned long>(size) < 8ul + 8ul * head[0]) return 0;
  return head[0];
}

}  // namespace

bool UseJapaneseVoices() {
  static bool jp = false;
  static std::once_flag once;
  std::call_once(once, [] {
    if (config::Get().voice_language != 1) {
      LOG("voices: voice_language=%u - English voices", config::Get().voice_language);
      return;
    }
    uint32_t n = 0;
    if (!ValidBank(config::GameDir() + L"mods\\sound\\voice_jp\\", &n)) {
      LOG("voices: voice_language=1 but mods\\sound\\voice_jp\\ (voiceidx.bin + voice.bin) is missing or invalid - "
          "English voices");
      return;
    }
    if (n < kPcVoices) {
      LOG("voices: mods\\sound\\voice_jp\\voiceidx.bin has %u clips (< %u) - English voices", n, kPcVoices);
      return;
    }
    jp = true;
    LOG("voices: voice_language=1 - Japanese bank mods\\sound\\voice_jp\\ (%u clips)", n);
  });
  return jp;
}

bool UseJapaneseSoundBank() {
  static bool jp = false;
  static std::once_flag once;
  std::call_once(once, [] {
    if (config::Get().voice_language != 1) return;
    const char* why = nullptr;
    jp = ValidSeBank(config::GameDir() + L"mods\\sound\\se_jp\\", &why);
    if (jp)
      LOG("voices: voice_language=1 - Japanese battle shouts from mods\\sound\\se_jp\\");
    else
      LOG("voices: voice_language=1 but mods\\sound\\se_jp\\: %s - English battle shouts", why);
  });
  return jp;
}

void InstallVoiceBank() {
  const uint32_t n = LooseVoiceCount();
  LOG("voices: bank in use: %ls (%s, loose count %u)", n ? LooseVoiceDir() : L"LINKDATA stock",
      UseJapaneseVoices() ? "Japanese" : "English", n);
  if (n <= kPcVoices) {
    LOG("voices: no larger loose voice bank - exe bound left at %u", kPcVoices);
    return;
  }
  if (n > kMaxVoices) {
    LOG("voices: loose voiceidx.bin claims %u clips (> %u) - ignored", n, kMaxVoices);
    return;
  }
  for (const Bound& b : kBounds) {
    if (*reinterpret_cast<const uint32_t*>(b.va) != b.expect) {
      LOG("voices: operand at 0x%08X is not 0x%X - bound left as is", static_cast<unsigned>(b.va), b.expect);
      return;
    }
  }
  bool ok = true;
  for (const Bound& b : kBounds) ok &= hooks::WriteValue(b.va, static_cast<uint32_t>(b.minus_one ? n - 1 : n));
  LOG("voices: voice id bound %u -> %u (loose bank)%s", kPcVoices, n, ok ? "" : " - a write FAILED");
}

}  // namespace dw6::game
