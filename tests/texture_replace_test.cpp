// Host test for src/gfx/texture_replace_core.h: CRC (against zlib values), key
// format/parse (against upscale.py's key_of), level sizes, the DDS subset
// dw6tex writes, and aliases.txt parsing.
//   cmake --build build/x86 --config Release --target texture_replace_test
//   build\x86\Release\texture_replace_test.exe                 (exit code 0 = pass)
// Optional real-data checks (files are only read):
//   texture_replace_test.exe --dds <file.dds>...      parse dw6tex output, name must be its key's fmt/size, level 0 not all zero
//   texture_replace_test.exe --level0 <key>.bin...    raw G1T level-0 bytes: CRC must equal the key's crc
//   texture_replace_test.exe --aliases aliases.txt    importer output: every line must parse
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "gfx/texture_replace_core.h"

using namespace dw6::gfx::texrep;

namespace {

int g_failures = 0;
#define CHECK(c, ...)                      \
  do {                                     \
    if (!(c)) {                            \
      std::printf("FAIL %s: ", #c);        \
      std::printf(__VA_ARGS__);            \
      std::printf("\n");                   \
      ++g_failures;                        \
    }                                      \
  } while (0)

// Same bytes as DdsHeader() in tools/upscale/dw6tex.cpp.
std::vector<uint8_t> DdsHeader(Fmt f, uint32_t w, uint32_t h, uint32_t mips, bool abgr = false) {
  std::vector<uint8_t> d(128, 0);
  auto put = [&](size_t off, uint32_t v) { std::memcpy(&d[off], &v, 4); };
  std::memcpy(d.data(), "DDS ", 4);
  put(4, 124);
  const bool bc = IsBlock(f);
  put(8, 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | (bc ? 0x80000u : 0x8u));
  put(12, h);
  put(16, w);
  put(20, bc ? static_cast<uint32_t>(LevelSize(f, w, h)) : w * 4);
  put(28, mips);
  put(76, 32);
  if (bc) {
    put(80, 0x4);
    std::memcpy(&d[84], f == Fmt::Dxt1 ? "DXT1" : f == Fmt::Dxt3 ? "DXT3" : "DXT5", 4);
  } else {
    put(80, 0x41);
    put(88, 32);
    put(92, 0x00FF0000);
    put(96, 0x0000FF00);
    put(100, 0x000000FF);
    put(104, 0xFF000000);
    if (abgr) {
      put(92, 0x000000FF);
      put(100, 0x00FF0000);
    }
  }
  put(108, 0x1000 | (mips > 1 ? 0x400008u : 0u));
  return d;
}

bool ReadFile(const char* path, std::vector<uint8_t>& out) {
  FILE* f = std::fopen(path, "rb");
  if (!f) return false;
  std::fseek(f, 0, SEEK_END);
  const long n = std::ftell(f);
  std::fseek(f, 0, SEEK_SET);
  out.resize(n > 0 ? static_cast<size_t>(n) : 0);
  const bool ok = n > 0 && std::fread(out.data(), 1, out.size(), f) == out.size();
  std::fclose(f);
  return ok;
}

std::string Stem(const char* path) {
  std::string s(path);
  const size_t slash = s.find_last_of("\\/");
  if (slash != std::string::npos) s.erase(0, slash + 1);
  const size_t dot = s.rfind('.');
  if (dot != std::string::npos) s.erase(dot);
  return s;
}

void TestCrc() {
  const char* digits = "123456789";
  CHECK(Crc32(0, reinterpret_cast<const uint8_t*>(digits), 9) == 0xCBF43926u, "check value");
  CHECK(Crc32(0, nullptr, 0) == 0, "empty");
  std::vector<uint8_t> b(1000 + 8);
  for (size_t i = 0; i < 1000; ++i) b[i] = static_cast<uint8_t>(i * 7 + 3);
  // python: zlib.crc32(bytes(((i*7+3)&0xFF) for i in range(1000)))
  CHECK(Crc32(0, b.data(), 1000) == 0x17bc2a46u, "zlib parity %08x", Crc32(0, b.data(), 1000));
  // Any split and any alignment gives the same running CRC.
  for (size_t shift = 1; shift < 8; ++shift) {
    std::vector<uint8_t> c(1000 + shift);
    std::memcpy(c.data() + shift, b.data(), 1000);
    CHECK(Crc32(0, c.data() + shift, 1000) == 0x17bc2a46u, "misaligned by %zu", shift);
  }
  for (size_t cut : {1u, 3u, 8u, 500u, 999u})
    CHECK(Crc32(Crc32(0, b.data(), cut), b.data() + cut, 1000 - cut) == 0x17bc2a46u, "split at %zu", cut);
  // Row-wise with pitch padding = packed (a 40-byte row, 25 rows, pitch 64).
  std::vector<uint8_t> padded(64 * 25, 0xEE);
  for (int r = 0; r < 25; ++r) std::memcpy(&padded[r * 64], &b[r * 40], 40);
  CHECK(CrcRows(padded.data(), 64, 25, 40) == 0x17bc2a46u, "pitch 64");
  CHECK(CrcRows(b.data(), 40, 25, 40) == 0x17bc2a46u, "pitch == row");
}

void TestSizes() {
  // upscale.py level_size
  CHECK(LevelSize(Fmt::Dxt1, 1, 1) == 8, "dxt1 1x1");
  CHECK(LevelSize(Fmt::Dxt5, 2, 2) == 16, "dxt5 2x2");
  CHECK(LevelSize(Fmt::Dxt1, 5, 3) == 16, "dxt1 5x3");
  CHECK(LevelSize(Fmt::Dxt3, 512, 256) == 128 * 64 * 16, "dxt3 512x256");
  CHECK(LevelSize(Fmt::Rgba8, 3, 2) == 24, "rgba8 3x2");
  CHECK(Rows(Fmt::Dxt5, 256) == 64 && RowBytes(Fmt::Dxt5, 256) == 1024, "dxt5 rows");
  CHECK(Rows(Fmt::Rgba8, 256) == 256 && RowBytes(Fmt::Rgba8, 256) == 1024, "rgba rows");
}

void TestKeys() {
  // upscale.py: '%08x_%s_%dx%d' % (crc, fmt, w, h)
  const uint64_t k = PackKey(0x0a1b2c3d, Fmt::Dxt5, 512, 256);
  CHECK(FormatKey(k) == "0a1b2c3d_dxt5_512x256", "%s", FormatKey(k).c_str());
  CHECK(FormatKey(PackKey(0xffffffff, Fmt::Rgba8, 8, 2048)) == "ffffffff_rgba8_8x2048", "rgba8");
  uint64_t p = 0;
  CHECK(ParseKey("0a1b2c3d_dxt5_512x256", &p) && p == k, "parse");
  CHECK(ParseKey("0A1B2C3D_DXT5_512X256", &p) && p == k, "parse upper");
  for (Fmt f : {Fmt::Dxt1, Fmt::Dxt3, Fmt::Dxt5, Fmt::Rgba8}) {
    const uint64_t q = PackKey(0x12345678, f, 1024, 16);
    CHECK(ParseKey(FormatKey(q), &p) && p == q, "round trip %s", FmtName(f));
    CHECK(KeySize(q) == PackSize(f, 1024, 16), "size class");
  }
  CHECK(PackSize(Fmt::Dxt1, 256, 256) != PackSize(Fmt::Dxt5, 256, 256), "fmt in size class");
  CHECK(PackSize(Fmt::Dxt1, 256, 512) != PackSize(Fmt::Dxt1, 512, 256), "w/h order");
  const char* bad[] = {"",
                       "0a1b2c3d_dxt5_512x",
                       "0a1b2c3d_dxt5_x256",
                       "0a1b2c3_dxt5_512x256",
                       "0a1b2c3g_dxt5_512x256",
                       "0a1b2c3d_bgra8_512x256",
                       "0a1b2c3d_dxt5_512x256.dds",
                       "0a1b2c3d_dxt5_512x256_2",
                       "0a1b2c3d_dxt5_0x256",
                       "0a1b2c3d_dxt5_40000x256",
                       "0a1b2c3d-dxt5-512x256",
                       "aliases"};
  for (const char* s : bad) CHECK(!ParseKey(s, &p), "accepted '%s'", s);
}

void TestDds() {
  const uint32_t w = 512, h = 256, mips = 10;
  size_t chain = 0;
  for (uint32_t i = 0, lw = w, lh = h; i < mips; ++i, lw = lw > 1 ? lw / 2 : 1, lh = lh > 1 ? lh / 2 : 1)
    chain += LevelSize(Fmt::Dxt5, lw, lh);
  std::vector<uint8_t> f = DdsHeader(Fmt::Dxt5, w, h, mips);
  f.resize(128 + chain, 0x5A);
  DdsInfo info;
  const char* why = nullptr;
  CHECK(ParseDds(f.data(), f.size(), &info, &why), "dxt5 chain: %s", why ? why : "");
  CHECK(info.fmt == Fmt::Dxt5 && info.w == w && info.h == h && info.mips == mips, "dxt5 fields");
  CHECK(info.data_size == chain && info.level_offset[0] == 128 && info.level_offset[1] == 128 + 128 * 64 * 16,
        "offsets");
  CHECK(info.level_offset[9] == 128 + chain - 16, "last level (1x1 block)");
  CHECK(!ParseDds(f.data(), f.size() - 1, &info, &why), "truncated chain accepted");
  CHECK(!ParseDds(f.data(), 100, &info, &why), "short header accepted");

  std::vector<uint8_t> one = DdsHeader(Fmt::Dxt1, 64, 64, 1);
  one.resize(128 + LevelSize(Fmt::Dxt1, 64, 64));
  CHECK(ParseDds(one.data(), one.size(), &info, &why) && info.fmt == Fmt::Dxt1 && info.mips == 1, "dxt1 single");
  std::memset(&one[28], 0, 4);  // mip count 0 means 1
  CHECK(ParseDds(one.data(), one.size(), &info, &why) && info.mips == 1, "mip count 0");

  std::vector<uint8_t> argb = DdsHeader(Fmt::Rgba8, 256, 256, 9);
  size_t c2 = 0;
  for (uint32_t s = 256; s >= 1; s /= 2) c2 += LevelSize(Fmt::Rgba8, s, s);
  argb.resize(128 + c2);
  CHECK(ParseDds(argb.data(), argb.size(), &info, &why) && info.fmt == Fmt::Rgba8 && info.mips == 9, "a8r8g8b8");
  std::vector<uint8_t> abgr = DdsHeader(Fmt::Rgba8, 256, 256, 9, true);
  abgr.resize(128 + c2);
  CHECK(!ParseDds(abgr.data(), abgr.size(), &info, &why), "a8b8g8r8 accepted");

  std::vector<uint8_t> dx10 = DdsHeader(Fmt::Dxt5, 4, 4, 1);
  std::memcpy(&dx10[84], "DX10", 4);
  dx10.resize(128 + 20 + 16);
  CHECK(!ParseDds(dx10.data(), dx10.size(), &info, &why), "DX10 accepted");

  // Too many mips are clamped to the full chain.
  std::vector<uint8_t> many = DdsHeader(Fmt::Dxt5, 4, 4, 9);
  many.resize(128 + 3 * 16);
  CHECK(ParseDds(many.data(), many.size(), &info, &why) && info.mips == 3, "mip clamp %u", info.mips);
}

void TestBlank() {
  std::printf("blank level 0\n");
  std::vector<uint8_t> z(4096 + 3, 0);
  CHECK(AllZero(z.data(), 0), "empty");
  CHECK(AllZero(z.data(), z.size()), "zeros");
  CHECK(AllZero(z.data() + 1, z.size() - 1), "zeros, misaligned");
  for (size_t at : {size_t{0}, size_t{7}, size_t{8}, size_t{2048}, z.size() - 1}) {
    std::vector<uint8_t> v = z;
    v[at] = 0x40;
    CHECK(!AllZero(v.data(), v.size()), "byte %zu set", at);
  }
  // A blank DXT5 replacement, as the failed ui_menu import wrote it: header + zero chain.
  std::vector<uint8_t> f = DdsHeader(Fmt::Dxt5, 64, 32, 1);
  f.resize(128 + LevelSize(Fmt::Dxt5, 64, 32), 0);
  DdsInfo info;
  const char* why = nullptr;
  CHECK(ParseDds(f.data(), f.size(), &info, &why), "blank dxt5 parses");
  CHECK(AllZero(f.data() + info.level_offset[0], LevelSize(info.fmt, info.w, info.h)), "blank dxt5 detected");
  f[128 + 5] = 1;  // one alpha index bit
  CHECK(!AllZero(f.data() + info.level_offset[0], LevelSize(info.fmt, info.w, info.h)), "non-blank dxt5");
  // Only level 0 counts: a chain whose lower mips are zero but level 0 is not is fine.
  std::vector<uint8_t> g = DdsHeader(Fmt::Dxt1, 16, 16, 3);
  g.resize(128 + LevelSize(Fmt::Dxt1, 16, 16) + LevelSize(Fmt::Dxt1, 8, 8) + LevelSize(Fmt::Dxt1, 4, 4), 0);
  g[128] = 0xFF;
  CHECK(ParseDds(g.data(), g.size(), &info, &why) && info.mips == 3, "dxt1 chain parses");
  CHECK(!AllZero(g.data() + info.level_offset[0], LevelSize(info.fmt, info.w, info.h)), "level 0 only");
}

void TestAliases() {
  const char* text =
      "11111111_dxt5_256x128\t0a1b2c3d_dxt5_512x256\r\n"
      "\n"
      "# comment\n"
      "22222222_dxt5_128x64\t0a1b2c3d_dxt5_512x256\n"
      "broken line\n"
      "33333333_dxt1_8x8 0a1b2c3d_dxt5_512x256\n"
      "44444444_rgba8_64x64\t55555555_rgba8_128x128";
  std::vector<std::pair<uint64_t, uint64_t>> got;
  const int bad = ParseAliases(text, [&](uint64_t a, uint64_t b) { got.emplace_back(a, b); });
  CHECK(bad == 2, "malformed %d", bad);
  CHECK(got.size() == 3, "count %zu", got.size());
  if (got.size() == 3) {
    CHECK(FormatKey(got[0].first) == "11111111_dxt5_256x128", "a0");
    CHECK(FormatKey(got[0].second) == "0a1b2c3d_dxt5_512x256", "b0 (CRLF)");
    CHECK(FormatKey(got[2].second) == "55555555_rgba8_128x128", "b2 (no final newline)");
  }
}

int CheckDdsFiles(int argc, char** argv, int i) {
  for (; i < argc; ++i) {
    std::vector<uint8_t> f;
    DdsInfo info;
    const char* why = nullptr;
    uint64_t key = 0;
    const bool named = ParseKey(Stem(argv[i]), &key);
    const bool read = ReadFile(argv[i], f);
    const bool ok = read && ParseDds(f.data(), f.size(), &info, &why);
    // The hook's blank check (Load): such a file is ignored in game.
    const bool blank = ok && AllZero(f.data() + info.level_offset[0], LevelSize(info.fmt, info.w, info.h));
    std::printf("%s: %s %s %ux%u mips %u, %zu bytes of %zu%s\n", argv[i], ok ? "ok" : (why ? why : "unreadable"),
                ok ? FmtName(info.fmt) : "", info.w, info.h, info.mips, info.data_size, f.size(),
                blank ? ", BLANK level 0" : "");
    CHECK(ok, "%s", argv[i]);
    CHECK(!blank, "%s: level 0 is all zero bytes (failed upscale)", argv[i]);
    if (ok && named) CHECK(KeyFmt(key) == info.fmt, "%s: name format differs from the DDS", argv[i]);
  }
  return 0;
}

int CheckLevel0(int argc, char** argv, int i) {
  for (; i < argc; ++i) {
    std::vector<uint8_t> f;
    uint64_t key = 0;
    if (!ParseKey(Stem(argv[i]), &key) || !ReadFile(argv[i], f)) {
      CHECK(false, "%s: not <key>.bin or unreadable", argv[i]);
      continue;
    }
    const uint32_t lo = static_cast<uint32_t>(key);
    const Fmt fmt = KeyFmt(key);
    const uint32_t w = (lo >> 15) & kMaxDim, h = lo & kMaxDim;
    CHECK(f.size() == LevelSize(fmt, w, h), "%s: %zu bytes, level size %zu", argv[i], f.size(), LevelSize(fmt, w, h));
    // As the hook sees it: rows through a padded pitch.
    const uint32_t rows = Rows(fmt, h), rb = RowBytes(fmt, w);
    std::vector<uint8_t> padded(static_cast<size_t>(rows) * (rb + 32));
    for (uint32_t r = 0; r < rows && f.size() >= LevelSize(fmt, w, h); ++r)
      std::memcpy(&padded[r * (rb + 32)], &f[r * rb], rb);
    const uint32_t crc = CrcRows(padded.data(), static_cast<int>(rb + 32), rows, rb);
    std::printf("%s: crc %08x, key %s\n", argv[i], crc, FormatKey(key).c_str());
    CHECK(crc == static_cast<uint32_t>(key >> 32), "%s: crc mismatch", argv[i]);
  }
  return 0;
}

int CheckAliases(int argc, char** argv, int i) {
  for (; i < argc; ++i) {
    std::vector<uint8_t> f;
    CHECK(ReadFile(argv[i], f), "%s unreadable", argv[i]);
    int n = 0;
    const int bad = ParseAliases(std::string_view(reinterpret_cast<const char*>(f.data()), f.size()),
                                 [&](uint64_t a, uint64_t b) {
                                   ++n;
                                   CHECK(KeyFmt(a) == KeyFmt(b), "alias %s changes format", FormatKey(a).c_str());
                                 });
    std::printf("%s: %d aliases, %d malformed\n", argv[i], n, bad);
    CHECK(bad == 0 && n > 0, "%s", argv[i]);
  }
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc > 1 && std::strcmp(argv[1], "--dds") == 0) {
    CheckDdsFiles(argc, argv, 2);
  } else if (argc > 1 && std::strcmp(argv[1], "--level0") == 0) {
    CheckLevel0(argc, argv, 2);
  } else if (argc > 1 && std::strcmp(argv[1], "--aliases") == 0) {
    CheckAliases(argc, argv, 2);
  } else {
    TestCrc();
    TestSizes();
    TestKeys();
    TestDds();
    TestBlank();
    TestAliases();
  }
  std::printf(g_failures ? "%d FAILED\n" : "all passed\n", g_failures);
  return g_failures ? 1 : 0;
}
