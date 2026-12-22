#pragma once
// Pure logic of the texture-replacement hook (texture_replace.cpp), shared
// with the host test (tests/texture_replace_test.cpp). No D3D, no game memory.
//
// Keys match tools/upscale/upscale.py exactly:
//   "%08x_%s_%dx%d" % (zlib.crc32(level-0 bytes as stored in the G1T), fmt, w, h)
//   fmt = dxt1 | dxt3 | dxt5 | rgba8 (G1T 0x01 = D3DFMT_A8R8G8B8, bytes B,G,R,A)
// Files: mods\textures\<key>.dds, plus aliases.txt lines "<alias key>\t<key>"
// (mip-skip keys, texture_upscale.md 3.2).
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <string_view>

namespace dw6::gfx::texrep {

enum class Fmt : uint8_t { Dxt1 = 0, Dxt3 = 1, Dxt5 = 2, Rgba8 = 3, None = 0xFF };

inline const char* FmtName(Fmt f) {
  switch (f) {
    case Fmt::Dxt1: return "dxt1";
    case Fmt::Dxt3: return "dxt3";
    case Fmt::Dxt5: return "dxt5";
    case Fmt::Rgba8: return "rgba8";
    default: return "?";
  }
}

inline bool IsBlock(Fmt f) { return f == Fmt::Dxt1 || f == Fmt::Dxt3 || f == Fmt::Dxt5; }

// Bytes per packed row (a row of 4x4 blocks for DXT) and number of rows.
inline uint32_t RowBytes(Fmt f, uint32_t w) {
  if (!IsBlock(f)) return w * 4;
  const uint32_t bw = w + 3 < 4 ? 1 : (w + 3) / 4;
  return bw * (f == Fmt::Dxt1 ? 8u : 16u);
}
inline uint32_t Rows(Fmt f, uint32_t h) {
  if (!IsBlock(f)) return h;
  return h + 3 < 4 ? 1 : (h + 3) / 4;
}
inline size_t LevelSize(Fmt f, uint32_t w, uint32_t h) {
  return static_cast<size_t>(RowBytes(f, w)) * Rows(f, h);
}

// True when all n bytes are zero. That is what the importer writes when the
// upscaler failed: Real-ESRGAN's black PNGs (Vulkan device lost) encode to
// zero DXT blocks or zero A8R8G8B8 texels, opaque black (DXT1) or transparent
// black (DXT3/5, A8R8G8B8). Returns at the first non-zero word of a good file.
inline bool AllZero(const uint8_t* p, size_t n) {
  size_t i = 0;
  for (; i + 8 <= n; i += 8) {
    uint64_t v;
    std::memcpy(&v, p + i, 8);
    if (v != 0) return false;
  }
  for (; i < n; ++i)
    if (p[i] != 0) return false;
  return true;
}

// ---- keys -----------------------------------------------------------------------
// 64-bit packed key: crc << 32 | fmt << 30 | w << 15 | h (w, h < 32768).
constexpr uint32_t kMaxDim = 0x7FFF;

inline uint32_t PackSize(Fmt f, uint32_t w, uint32_t h) {
  return (static_cast<uint32_t>(f) & 3u) << 30 | (w & kMaxDim) << 15 | (h & kMaxDim);
}
inline uint64_t PackKey(uint32_t crc, Fmt f, uint32_t w, uint32_t h) {
  return static_cast<uint64_t>(crc) << 32 | PackSize(f, w, h);
}
inline uint32_t KeySize(uint64_t key) { return static_cast<uint32_t>(key); }
inline Fmt KeyFmt(uint64_t key) { return static_cast<Fmt>(static_cast<uint32_t>(key) >> 30); }

inline std::string FormatKey(uint64_t key) {
  static const char* const kNames[4] = {"dxt1", "dxt3", "dxt5", "rgba8"};
  const uint32_t lo = static_cast<uint32_t>(key);
  char buf[64];
  std::snprintf(buf, sizeof(buf), "%08x_%s_%ux%u", static_cast<unsigned>(key >> 32), kNames[lo >> 30],
                (lo >> 15) & kMaxDim, lo & kMaxDim);
  return buf;
}

// Parses "<8 hex>_<fmt>_<w>x<h>" (the whole string; case-insensitive).
inline bool ParseKey(std::string_view s, uint64_t* out) {
  if (s.size() < 8 + 1 + 4 + 1 + 3) return false;
  uint32_t crc = 0;
  for (size_t i = 0; i < 8; ++i) {
    const char c = s[i];
    uint32_t v;
    if (c >= '0' && c <= '9') v = static_cast<uint32_t>(c - '0');
    else if (c >= 'a' && c <= 'f') v = static_cast<uint32_t>(c - 'a' + 10);
    else if (c >= 'A' && c <= 'F') v = static_cast<uint32_t>(c - 'A' + 10);
    else return false;
    crc = crc << 4 | v;
  }
  if (s[8] != '_') return false;
  s.remove_prefix(9);
  Fmt f = Fmt::None;
  static const char* const kNames[4] = {"dxt1", "dxt3", "dxt5", "rgba8"};
  for (int i = 0; i < 4; ++i) {
    const size_t n = std::strlen(kNames[i]);
    if (s.size() > n && s[n] == '_') {
      bool eq = true;
      for (size_t k = 0; k < n; ++k) {
        char c = s[k];
        if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
        if (c != kNames[i][k]) eq = false;
      }
      if (eq) {
        f = static_cast<Fmt>(i);
        s.remove_prefix(n + 1);
        break;
      }
    }
  }
  if (f == Fmt::None) return false;
  auto number = [&s](uint32_t* v) {
    size_t i = 0;
    uint32_t n = 0;
    while (i < s.size() && s[i] >= '0' && s[i] <= '9' && i < 6) n = n * 10 + static_cast<uint32_t>(s[i++] - '0');
    if (i == 0) return false;
    s.remove_prefix(i);
    *v = n;
    return true;
  };
  uint32_t w = 0, h = 0;
  if (!number(&w) || s.empty() || (s[0] != 'x' && s[0] != 'X')) return false;
  s.remove_prefix(1);
  if (!number(&h) || !s.empty()) return false;
  if (w == 0 || h == 0 || w > kMaxDim || h > kMaxDim) return false;
  *out = PackKey(crc, f, w, h);
  return true;
}

// ---- CRC32 (IEEE / zlib), slicing-by-8 ---------------------------------------------
struct CrcTables {
  uint32_t t[8][256];
  CrcTables() {
    for (uint32_t i = 0; i < 256; ++i) {
      uint32_t c = i;
      for (int k = 0; k < 8; ++k) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
      t[0][i] = c;
    }
    for (uint32_t i = 0; i < 256; ++i)
      for (int s = 1; s < 8; ++s) t[s][i] = (t[s - 1][i] >> 8) ^ t[0][t[s - 1][i] & 0xFF];
  }
};

inline const CrcTables& Tables() {
  static const CrcTables tables;  // thread-safe static init (C++11)
  return tables;
}

// Running CRC: start with 0, feed chunks, the result equals zlib.crc32 over the concatenation.
inline uint32_t Crc32(uint32_t crc, const uint8_t* p, size_t n) {
  const auto& T = Tables().t;
  uint32_t c = ~crc;
  while (n && (reinterpret_cast<uintptr_t>(p) & 3)) {
    c = T[0][(c ^ *p++) & 0xFF] ^ (c >> 8);
    --n;
  }
  while (n >= 8) {
    uint32_t a, b;
    std::memcpy(&a, p, 4);
    std::memcpy(&b, p + 4, 4);
    a ^= c;
    c = T[7][a & 0xFF] ^ T[6][(a >> 8) & 0xFF] ^ T[5][(a >> 16) & 0xFF] ^ T[4][a >> 24] ^ T[3][b & 0xFF] ^
        T[2][(b >> 8) & 0xFF] ^ T[1][(b >> 16) & 0xFF] ^ T[0][b >> 24];
    p += 8;
    n -= 8;
  }
  while (n--) c = T[0][(c ^ *p++) & 0xFF] ^ (c >> 8);
  return ~c;
}

// CRC of a locked level: `rows` rows of `row_bytes` each, `pitch` bytes apart.
inline uint32_t CrcRows(const uint8_t* bits, int pitch, uint32_t rows, uint32_t row_bytes) {
  if (pitch == static_cast<int>(row_bytes)) return Crc32(0, bits, static_cast<size_t>(rows) * row_bytes);
  uint32_t c = 0;
  for (uint32_t r = 0; r < rows; ++r) c = Crc32(c, bits + static_cast<ptrdiff_t>(r) * pitch, row_bytes);
  return c;
}

// ---- DDS --------------------------------------------------------------------------
// The subset dw6tex writes (DdsHeader in tools/upscale/dw6tex.cpp): FourCC DXT1/3/5,
// or 32-bit RGB+alpha with masks R 0x00FF0000, G 0x0000FF00, B 0x000000FF, A 0xFF000000
// (D3DFMT_A8R8G8B8). No DX10 header, no cube maps or volumes.
struct DdsInfo {
  Fmt fmt = Fmt::None;
  uint32_t w = 0, h = 0, mips = 0;
  size_t data_offset = 0;
  size_t level_offset[16] = {};  // from the file start
  size_t data_size = 0;          // the whole mip chain
};

inline bool ParseDds(const uint8_t* p, size_t n, DdsInfo* out, const char** why) {
  auto fail = [why](const char* m) {
    if (why) *why = m;
    return false;
  };
  auto rd = [p](size_t off) {
    uint32_t v;
    std::memcpy(&v, p + off, 4);
    return v;
  };
  if (n < 128 || std::memcmp(p, "DDS ", 4) != 0 || rd(4) != 124) return fail("not a DDS file");
  const uint32_t h = rd(12), w = rd(16);
  uint32_t mips = (rd(8) & 0x20000) ? rd(28) : 1;
  if (mips == 0) mips = 1;
  if (w == 0 || h == 0 || w > 16384 || h > 16384) return fail("bad dimensions");
  if (rd(112) & 0x200) return fail("cube map");
  if (rd(112) & 0x200000) return fail("volume texture");
  const uint32_t pf_flags = rd(80);
  Fmt f = Fmt::None;
  if (pf_flags & 0x4) {
    const uint32_t cc = rd(84);
    if (cc == 0x31545844) f = Fmt::Dxt1;       // "DXT1"
    else if (cc == 0x33545844) f = Fmt::Dxt3;  // "DXT3"
    else if (cc == 0x35545844) f = Fmt::Dxt5;  // "DXT5"
    else return fail("unsupported FourCC (DXT1/3/5 only)");
  } else if ((pf_flags & 0x41) == 0x41 && rd(88) == 32 && rd(92) == 0x00FF0000 && rd(96) == 0x0000FF00 &&
             rd(100) == 0x000000FF && rd(104) == 0xFF000000) {
    f = Fmt::Rgba8;  // A8R8G8B8, bytes B,G,R,A (A8B8G8R8 is rejected: no swizzle here)
  } else {
    return fail("unsupported pixel format (A8R8G8B8 or DXT1/3/5 only)");
  }
  // A full chain to 1x1 has at most 15 levels for 16384.
  uint32_t full = 1;
  for (uint32_t m = w > h ? w : h; m > 1; m >>= 1) ++full;
  if (mips > full) mips = full;
  size_t off = 128, total = 0;
  uint32_t lw = w, lh = h;
  for (uint32_t i = 0; i < mips; ++i) {
    out->level_offset[i] = off + total;
    total += LevelSize(f, lw, lh);
    lw = lw > 1 ? lw / 2 : 1;
    lh = lh > 1 ? lh / 2 : 1;
  }
  if (n < off + total) return fail("file shorter than its mip chain");
  out->fmt = f;
  out->w = w;
  out->h = h;
  out->mips = mips;
  out->data_offset = off;
  out->data_size = total;
  return true;
}

// ---- aliases.txt ------------------------------------------------------------------
// Calls fn(alias_key, target_key) for every valid "<key>\t<key>" line. Tolerates CRLF,
// blank lines and lines starting with '#'. Returns the number of malformed lines.
template <typename Fn>
int ParseAliases(std::string_view text, Fn&& fn) {
  int bad = 0;
  while (!text.empty()) {
    size_t eol = text.find('\n');
    std::string_view line = text.substr(0, eol);
    text.remove_prefix(eol == std::string_view::npos ? text.size() : eol + 1);
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.remove_suffix(1);
    if (line.empty() || line[0] == '#') continue;
    const size_t tab = line.find('\t');
    uint64_t a = 0, b = 0;
    if (tab == std::string_view::npos || !ParseKey(line.substr(0, tab), &a) || !ParseKey(line.substr(tab + 1), &b)) {
      ++bad;
      continue;
    }
    fn(a, b);
  }
  return bad;
}

}  // namespace dw6::gfx::texrep
