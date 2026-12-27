#pragma once
// Files of the player's own that replace nothing of the archive, or only for a while: a record of the archive's kind in
// this DLL, and a number that leads the loader's arithmetic to it. Used by slot42_content.cpp and movesets.cpp.
#include <windows.h>

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <string>

#include "game/game.h"

namespace dw6::game {

struct LinkEntry {
  uint32_t size, offset, zsize, chunk_table, loaded_size;
};
static_assert(sizeof(LinkEntry) == 0x14);

inline LinkEntry* ArchiveEntries() { return reinterpret_cast<LinkEntry*>(addr::LinkArchive + addr::LinkTableOffset); }

// The loader FUN_00402270 only tests "below 0x624", with a sign, and reads the record at number * 20 from the
// table. 20 * n reaches every address that is a multiple of 4 from there, modulo 2^32: n = distance / 4 * 5^-1 modulo
// 2^30. The top bit is free then, and makes the number negative. It is never -1: the second bit stays 0.
inline uint32_t EntryNumber(const LinkEntry* e) {
  const uint32_t distance = reinterpret_cast<uint32_t>(e) - (addr::LinkArchive + addr::LinkTableOffset);
  return (distance / 4 * 0x0CCCCCCDu & 0x3FFFFFFFu) | 0x80000000u;
}

inline bool FileExists(const std::wstring& path) { return GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES; }

// The game does not check what it loads. A file cut short or replaced by something else is recognised by the sizes in
// its own header; what the moves contain is not looked at, they get better with time.
inline bool WholeFile(const std::wstring& path) {
  std::ifstream in(path, std::ios::binary | std::ios::ate);
  const auto size = static_cast<uint64_t>(in ? static_cast<std::streamoff>(in.tellg()) : 0);
  uint32_t head[8];
  if (size < sizeof(head) || !in.seekg(0) || !in.read(reinterpret_cast<char*>(head), sizeof(head))) return false;
  const wchar_t* dot = std::wcsrchr(path.c_str(), L'.');
  const char* magic = !dot ? nullptr : !std::wcscmp(dot, L".g1m") ? "_M1G" : !std::wcscmp(dot, L".g1t") ? "GT1G" : nullptr;
  if (magic && std::memcmp(head, magic, 4)) return false;
  if (!std::memcmp(head, "_M1G", 4) || !std::memcmp(head, "GT1G", 4)) return head[2] == size;
  if (!std::memcmp(head, "LZP2", 4)) return head[3] + 16ull == size;
  uint64_t sum = sizeof(head);  // motion files: the number of parts and their sizes
  if (!head[0] || head[0] > 7) return false;
  for (uint32_t i = 1; i <= head[0]; ++i) sum += head[i];
  return sum == size;
}

// ---- weapon.bin: how a weapon is held, what it hits and what it is called (tools/newchars/weapon.py writes it)
enum : uint32_t {
  kWeaponLeft = 1,     // the same model in the left hand as well
  kWeaponTwoEnds = 2,  // held in the middle: a trail and half of the extra reach at each end, as Lu Bu's
  kWeaponFans = 4,     // the wide trail of Xiao Qiao's fans
  // only for the officers of the game (movesets.cpp):
  kWeaponBow = 8,      // the model is in the left hand, an arrow of the game in the right one
  kWeaponPair = 16,    // the model is in the left hand, weapon2.g1m, weapon_b2.g1m ... in the right one, with a box of its own
};
struct WeaponFile {
  char magic[4];  // "DW6W"
  uint32_t version, flags, style;
  float box[6];
  char names[4][32];  // Standard, Strength, Skill, mythic
  float second_box[6];  // only there with kWeaponPair
};
constexpr size_t kWeaponFileSize = offsetof(WeaponFile, second_box);
static_assert(kWeaponFileSize == 168);

// Not null: what is wrong with the file.
inline const char* ReadWeaponFile(const std::wstring& path, WeaponFile* f) {
  char more;
  std::ifstream in(path, std::ios::binary);
  *f = {};
  if (!in.read(reinterpret_cast<char*>(f), kWeaponFileSize)) return "has another size";
  if (std::memcmp(f->magic, "DW6W", 4) || f->version != 1) return "is no weapon file";
  if ((f->flags & kWeaponPair && !in.read(reinterpret_cast<char*>(f->second_box), sizeof f->second_box)) || in.read(&more, 1))
    return "has another size";
  constexpr uint32_t kHands = kWeaponLeft | kWeaponBow | kWeaponPair;
  if (f->flags & ~(kHands | kWeaponTwoEnds | kWeaponFans) || f->style < 1 || f->style > 5) return "is damaged";
  if ((f->flags & kHands) & ((f->flags & kHands) - 1)) return "is damaged";  // one of the three at most
  for (int i = 0; i < 12; ++i) {
    const float v = i < 6 ? f->box[i] : f->second_box[i - 6];
    if (!(v > -1000.0f && v < 1000.0f) || (i % 6 >= 3 && v < 0)) return "is damaged";
  }
  for (const auto& name : f->names)
    if (!name[0] || !std::memchr(name, 0, sizeof name)) return "is damaged";
  return nullptr;
}

}  // namespace dw6::game
