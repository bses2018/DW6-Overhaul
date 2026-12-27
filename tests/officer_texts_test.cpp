// The loading screen's description of every officer, through the game's own code at 0x5AB57A with the player's file.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DUNICODE /DNOMINMAX /I src /I include tests\officer_texts_test.cpp
//      src\game\officer_texts.cpp /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED                           (x86)
//   officer_texts_test.exe <DW6_WIN.exe> <loading_e.mes>
#include "game_exe.h"

#include "core/hooks.h"
#include "core/log.h"
#include "game/officer_texts.h"
#include "game/slot42_guests.h"

namespace dw6::log {
void Write(const char*, ...) {}
}  // namespace dw6::log
namespace dw6::hooks {
bool WriteMemory(void* to, const void* data, size_t size) { return std::memcpy(to, data, size) != nullptr; }
bool Matches(uintptr_t at, const uint8_t* expected, size_t size) { return !std::memcmp(reinterpret_cast<void*>(at), expected, size); }
}  // namespace dw6::hooks

static uint32_t g_page[8], g_file[16];

static const char* Text(int officer) {  // 0x5AB57A: edi = the page's record, ebx = the player, ecx = the file; 0x5AB593 = done
  g_page[1] = officer;
  const char* text;
  uint32_t depth;
  __asm {
    push ebx
    push edi
    mov depth, esp
    lea edi, g_page
    xor ebx, ebx
    lea ecx, g_file
    push offset back
    mov edx, 0x5AB57A
    jmp edx
  back:
    mov text, eax
    sub depth, esp
    pop edi
    pop ebx
  }
  return depth ? "the stack is off" : text;
}

int main(int argc, char** argv) {
  if (argc < 3) return 2;
  if (std::strcmp(argv[argc - 1], "child") != 0) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (!MapExe(argv[1])) return 2;
  std::ifstream f(argv[2], std::ios::binary);
  std::vector<char> file{std::istreambuf_iterator<char>(f), {}};
  if (file.size() < 400) return std::printf("no text file\n"), 2;
  const uint32_t count = At<uint32_t>(file.data(), 0);
  std::vector<const char*> texts;
  for (uint32_t i = 0; i < count; ++i) texts.push_back(file.data() + At<uint32_t>(file.data(), 4 + 4 * i));
  g_file[0x28 / 4] = count;
  g_file[0x2C / 4] = reinterpret_cast<uint32_t>(texts.data());

  int fail = 0;
  const auto check = [&](bool ok, int officer, const char* got) {
    if (!ok) ++fail, std::printf("FAIL: officer %d: %.60s\n", officer, got);
  };
  if (!dw6::game::InstallOfficerTexts()) return std::printf("FAIL: not installed\n"), 1;
  kExe[0x1AB593] = 0xC3;  // back to us, after the check of the bytes
  for (int o = 0; o < 41; ++o) check(Text(o) == texts[50 + o], o, Text(o));
  for (int g = 0; g < dw6::game::kGuests; ++g) {
    const int o = dw6::game::OfficerOf(g);
    const std::string name = std::string(dw6::game::kGuestTable[g].name) + "\n";
    const char* text = Text(o);
    check(text == dw6::game::OfficerText(o) && !std::strncmp(text, name.c_str(), name.size()), o, text);
    std::printf("%d: %zu characters, %s", o, std::strlen(text), name.c_str());
  }
  check(Text(41 + 40) == reinterpret_cast<const char*>(0x71E1FB) || count > 50 + 81, 81, "past the end");
  std::printf("%d failed\n", fail);
  return fail != 0;
}
