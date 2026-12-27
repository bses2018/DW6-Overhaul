// SPDX-License-Identifier: GPL-2.0-or-later
#include "ps2_card.h"

#include <cstring>

namespace ps2_card {
namespace {

constexpr size_t kEnglishSize = 0x293E0, kJapaneseSize = 0x29348;
constexpr uint32_t kVersion = 0x08081500;  // the last four bytes, in both
constexpr size_t kRecordsAt = 0x1320, kRecord = 0xB0, kNumberAt = 0x88;
constexpr size_t kMost = 300u << 20;  // no card is larger

uint32_t Get(const char* p) {
  uint32_t v;
  std::memcpy(&v, p, sizeof v);
  return v;
}
bool HasOfficers(const char* p, size_t size) {  // each of the 41 records carries its number
  if (size < kRecordsAt + 41 * kRecord) return false;
  for (uint32_t i = 0; i < 41; ++i)
    if (Get(p + kRecordsAt + i * kRecord + kNumberAt) != i) return false;
  return true;
}

// The file system of a memory card: clusters, a table of which follows which (twice indirect), directories of 512-byte entries.
struct Card {
  const std::string& f;
  uint32_t page = 0, per_cluster = 0, clusters = 0, first = 0, root = 0, step = 0;
  bool good = false;

  explicit Card(const std::string& file) : f(file) {
    if (f.size() < 0x200 || f.compare(0, 28, "Sony PS2 Memory Card Format ")) return;
    page = Get(f.data() + 0x28) & 0xFFFF, per_cluster = Get(f.data() + 0x28) >> 16;
    clusters = Get(f.data() + 0x30), first = Get(f.data() + 0x34), root = Get(f.data() + 0x3C);
    if (page != 512 || per_cluster < 1 || per_cluster > 16 || clusters < 1 || clusters > (1u << 20) || first >= clusters) return;
    const uint64_t pages = uint64_t(clusters) * per_cluster;
    step = f.size() >= pages * (page + page / 32) ? page + page / 32 : page;  // with the check bytes of each page, or without
    good = f.size() >= pages * step;
  }
  size_t Size() const { return size_t(page) * per_cluster; }
  bool Read(uint32_t cluster, std::string* out) const {
    if (cluster >= clusters) return false;
    for (uint32_t i = 0; i < per_cluster; ++i) out->append(f, (size_t(cluster) * per_cluster + i) * step, page);
    return true;
  }
  uint32_t Word(uint32_t cluster, uint32_t i) const {
    std::string s;
    return Read(cluster, &s) ? Get(s.data() + i * 4) : ~0u;
  }
  uint32_t Next(uint32_t n) const {
    const uint32_t k = uint32_t(Size() / 4), table = n / k, list = table / k;
    if (list >= 32) return ~0u;
    const uint32_t a = Word(Get(f.data() + 0x50 + list * 4), table % k);
    return a >= clusters ? ~0u : Word(a, n % k);
  }
  // `size` bytes from this cluster on. A chain that goes in a circle ends with the size.
  bool Chain(uint32_t n, size_t size, std::string* out) const {
    out->clear();
    if (size > (8u << 20)) return false;
    while (out->size() < size) {
      if (n >= clusters - first || !Read(first + n, out)) return false;
      if (out->size() >= size) break;
      const uint32_t next = Next(n);
      if (next == ~0u || !(next & 0x80000000)) return false;
      n = next & 0x7FFFFFFF;
    }
    out->resize(size);
    return true;
  }
};

struct Item {
  bool folder = false;
  uint32_t length = 0, cluster = 0;
  std::string name, when;
};
std::vector<Item> List(const Card& card, uint32_t cluster, uint32_t count) {
  std::vector<Item> out;
  std::string s;
  if (count > 4096 || !card.Chain(cluster, size_t(count) * 512, &s)) return out;
  for (uint32_t i = 0; i < count; ++i) {
    const char* e = s.data() + size_t(i) * 512;
    const uint32_t mode = Get(e) & 0xFFFF;
    if (!(mode & 0x8000)) continue;  // deleted
    Item item{(mode & 0x20) != 0, Get(e + 4), Get(e + 0x10), {}, {}};
    for (int k = 0; k < 32 && e[0x40 + k]; ++k) item.name += e[0x40 + k];
    if (item.name == "." || item.name == "..") continue;
    const auto* t = reinterpret_cast<const uint8_t*>(e + 0x18);  // changed: -, s, min, h, day, month, year
    char text[32];
    const int year = t[6] | t[7] << 8;
    if (year >= 2000 && year < 2100 && t[5] >= 1 && t[5] <= 12 && t[4] >= 1 && t[4] <= 31) std::snprintf(text, sizeof text, "%04d-%02d-%02d", year, t[5], t[4]), item.when = text;
    out.push_back(item);
  }
  return out;
}

Result FromCard(const Card& card) {
  Result r;
  if (!card.good) return r.problem = "This memory card is damaged, or not formatted: nothing could be read from it.", r;
  std::string s;
  bool other = false;
  if (!card.Chain(card.root, 512, &s)) return r.problem = "This memory card is damaged: its list of saves could not be read.", r;
  for (const Item& folder : List(card, card.root, Get(s.data() + 4))) {
    if (!folder.folder) continue;
    for (const Item& file : List(card, folder.cluster, folder.length)) {
      if (file.folder || file.length < kRecordsAt + 41 * kRecord || file.length > (1u << 20) || !card.Chain(file.cluster, file.length, &s)) continue;
      const Version v = VersionOf(s.data(), s.size());
      other |= v == Version::kOther;
      if (v == Version::kEnglish || v == Version::kJapanese) r.saves.push_back({v == Version::kJapanese, file.when, s});
    }
  }
  if (r.saves.empty())
    r.problem = other ? "This memory card has a save of Dynasty Warriors 6, but of a version the launcher does not know. It knows the American and the Japanese one."
                      : "There is no save of Dynasty Warriors 6 on this memory card.";
  return r;
}

}  // namespace

Version VersionOf(const char* bytes, size_t size) {
  if (!HasOfficers(bytes, size)) return Version::kNone;
  if ((size != kEnglishSize && size != kJapaneseSize) || Get(bytes + size - 4) != kVersion) return Version::kOther;
  return size == kJapaneseSize ? Version::kJapanese : Version::kEnglish;
}

Result Search(const std::string& f) {
  if (!f.compare(0, 28, "Sony PS2 Memory Card Format ")) return FromCard(Card(f));
  Result r;
  if (!f.compare(0, 12, "Ps2PowerSave") || !f.compare(0, 4, std::string("CFU\0", 4)))
    return r.problem = "This file is packed (.max or .cbs). Put it on a memory card with a program such as mymc or PCSX2 first, then choose the memory card here.", r;
  // Other files hold the save in one piece (.psu, .psv, .sps, or the save alone), so it is enough to look for it.
  bool other = false;
  for (size_t at = 0; at + kRecordsAt + 41 * kRecord <= f.size(); at += 4) {
    if (Get(f.data() + at + kRecordsAt + kNumberAt + kRecord) != 1 || !HasOfficers(f.data() + at, f.size() - at)) continue;
    Version v = Version::kOther;
    size_t size = 0;
    for (const size_t s : {kEnglishSize, kJapaneseSize})
      if (v == Version::kOther && at + s <= f.size()) v = VersionOf(f.data() + at, size = s);
    if (v == Version::kOther) {
      other = true;
      continue;
    }
    r.saves.push_back({v == Version::kJapanese, {}, f.substr(at, size)});
    at += size - 4;
  }
  if (r.saves.empty())
    r.problem = other ? "This is a save of Dynasty Warriors 6, but it is damaged or of a version the launcher does not know. It knows the American and the Japanese one."
                      : "No save of Dynasty Warriors 6 for the PlayStation 2 was found in this file.";
  return r;
}

Result Open(const fs::path& path) {
  Result r;
  std::error_code ec;
  const uintmax_t size = fs::file_size(path, ec);
  std::string f;
  if (ec || size > kMost) return r.problem = "This file is no memory card and no save.", r;
  if (!ReadFile(path, f)) return r.problem = "The file could not be read. If PCSX2 is running, close it first.", r;
  return Search(f);
}

}  // namespace ps2_card
