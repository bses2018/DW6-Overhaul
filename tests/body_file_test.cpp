// Offline check of a body file (G1M) with the game's own loader, FUN_00665f00: does it accept the file, and does the
// file fit into the memory block whose size the game works out from the counts in chunk FM1G?
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE tests\body_file_test.cpp
//      /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED                                                    (x86)
//   body_file_test.exe <DW6_WIN.exe> <body.g1m> [<body.g1m> ...]
//
// Maps the exe's sections at 0x400000.  Stand-ins: the reader, the memory heap and the list of shader names.  The
// vertex and index buffers go to plain memory, a way the loader has itself; Direct3D and the drawing are not tested.
#include "game_exe.h"

static int g_fail = 0;

static bool Load(const char* path) {
  void* model = LoadBody(path);
  if (!model) return false;
  bool good = GuardsWhole();
  // The block of the model fills from both ends: tables from the front, skeletons from the back.  The front ends with
  // the last mesh group entry.
  const uint8_t* groups = At<const uint8_t*>(model, 0x30);
  const uint32_t count = At<uint32_t>(groups, 0);
  uintptr_t front = 0, back = UINTPTR_MAX;
  for (uint32_t g = 0; g < count; ++g) {
    const uint8_t* group = At<const uint8_t*>(groups, 0x14 + 4 * g);
    const uint32_t entries = At<uint32_t>(group, 8) + At<uint32_t>(group, 12);
    for (uint32_t e = 0; e < entries; ++e) {
      const uint8_t* entry = At<const uint8_t*>(group, 0x24 + 4 * e);
      const uintptr_t end = reinterpret_cast<uintptr_t>(entry) + 0x14 + 4 * At<uint32_t>(entry, 0x10);
      if (end > front) front = end;
    }
    for (int k = 0; k < 2; ++k) back = std::min(back, At<uintptr_t>(group, 4 * k));
    std::printf("  group %u: level %u, %u entries, %u palette matrices, skeleton base joints %u\n", g,
                g % (count / 2), entries, At<uint32_t>(group, 0x10), At<uint16_t>(At<const uint8_t*>(group, 0), 10));
  }
  good &= front <= back;
  std::printf("%s: %s, block %u bytes, %d free between the two ends, %zu other blocks\n", path, good ? "loaded" : "FAIL",
              g_blocks[0].size, static_cast<int>(back - front), g_blocks.size() - 1);
  return good;
}

int main(int argc, char** argv) {
  if (argc < 3) return 2;
  if (std::strcmp(argv[argc - 1], "child") != 0) return RunChild();
  setvbuf(stdout, nullptr, _IONBF, 0);
  if (!MapExe(argv[1])) return 2;
  for (int i = 2; i < argc - 1; ++i) g_fail += !Load(argv[i]);
  std::printf("%s\n", g_fail ? "FAILED" : "all files loaded");
  return g_fail != 0;
}
