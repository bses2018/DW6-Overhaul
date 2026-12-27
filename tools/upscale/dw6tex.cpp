// dw6tex: per-pixel work of the DW6 texture-upscale pipeline (tools/upscale/upscale.py drives it).
//
// Python keeps the containers (G1T, LZP2, the manifest); everything that touches pixels is here:
// BC1/BC2/BC3 (DXT1/3/5) decode and encode, PNG read/write (Windows Imaging Component), alpha split,
// bleed and merge, resampling, mip generation, DDS/raw output, CRC32 keys and round-trip statistics.
//
//   dw6tex decode    <file> <offset> <fmt> <w> <h> [--rgb a.png] [--alpha b.png] [--rgba c.png] [--bleed]
//                    [--pad N]
//   dw6tex split     <in.png> [same outputs as decode]
//   dw6tex convert   --rgb in.png [--alpha a.png | --alpha-from-rgb] [--crop x,y,w,h] --size WxH
//                    [--canvas WxH --at x,y] [--filter lanczos3|mitchell|catrom|box]
//                    [--alpha-mode opaque|punch|binary|smooth|spec] [--mips N] [--fmt F]
//                    [--png out.png] [--raw out.bin] [--dds out.dds]
//   dw6tex roundtrip <file> <offset> <fmt> <w> <h> <mips> [--alpha-mode M]
//   dw6tex check     <dds> <stock file> <offset> <fmt> <w> <h> [--min-rgb DB] [--min-a DB]
//                    replacement level 0, box-filtered to the stock size, against the stock level 0
//   dw6tex crc       <file> <offset> <length>
//   dw6tex batch     <jobs.txt>          one command per line (arguments separated by tabs)
//
// fmt: dxt1 | dxt3 | dxt5 | rgba8 (G1T 0x01, bytes R,G,B,A) | bgra8 (DDS A8R8G8B8).
// --mips N: number of levels (0 = down to 1x1). Mips are 2x2 box averages of the previous level, on
// premultiplied colour for coverage alpha (punch, binary, smooth) and on straight colour otherwise.
// Alpha modes: opaque (alpha forced to 255; DXT1 never uses the 3-colour mode), punch (DXT1 1-bit
// alpha: threshold 128, transparent texels use index 3 of a 3-colour block), binary (0/255 after
// resampling), smooth (coverage, kept), spec (a data channel such as the weapon specular mask:
// straight filtering, never premultiplied).
// CRC32 is the IEEE/zlib polynomial, so Python's zlib.crc32 gives the same keys.

#include <windows.h>
#include <wincodec.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

namespace {

// ------------------------------------------------------------------------------------------- image

struct Image {
  int w = 0, h = 0;
  std::vector<uint8_t> px;  // RGBA8, row-major
  uint8_t* at(int x, int y) { return &px[(static_cast<size_t>(y) * w + x) * 4]; }
  const uint8_t* at(int x, int y) const { return &px[(static_cast<size_t>(y) * w + x) * 4]; }
  void alloc(int nw, int nh) {
    w = nw;
    h = nh;
    px.assign(static_cast<size_t>(nw) * nh * 4, 0);
  }
};

[[noreturn]] void Fail(const char* fmt, const char* arg = "") {
  std::fprintf(stderr, "dw6tex: ");
  std::fprintf(stderr, fmt, arg);
  std::fprintf(stderr, "\n");
  throw 1;
}

uint8_t Clamp8(float v) { return static_cast<uint8_t>(v <= 0.f ? 0 : v >= 255.f ? 255 : static_cast<int>(v + 0.5f)); }

// ------------------------------------------------------------------------------------------- WIC PNG

IWICImagingFactory* Wic() {
  static IWICImagingFactory* f = nullptr;
  if (!f) {
    if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED))) Fail("CoInitializeEx failed");
    if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&f))))
      Fail("cannot create the WIC factory");
  }
  return f;
}

std::wstring Widen(const std::string& s) {
  int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
  std::wstring w(static_cast<size_t>(n), L'\0');
  MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, w.data(), n);
  w.resize(static_cast<size_t>(n > 0 ? n - 1 : 0));
  return w;
}

template <typename T>
struct Com {
  T* p = nullptr;
  ~Com() {
    if (p) p->Release();
  }
  T** operator&() { return &p; }
  T* operator->() const { return p; }
  operator T*() const { return p; }
};

Image LoadPng(const std::string& path) {
  IWICImagingFactory* f = Wic();
  Com<IWICBitmapDecoder> dec;
  Com<IWICBitmapFrameDecode> frame;
  Com<IWICFormatConverter> conv;
  const std::wstring wpath = Widen(path);
  if (FAILED(f->CreateDecoderFromFilename(wpath.c_str(), nullptr, GENERIC_READ, WICDecodeMetadataCacheOnDemand,
                                          &dec)))
    Fail("cannot read %s", path.c_str());
  if (FAILED(dec->GetFrame(0, &frame))) Fail("no image in %s", path.c_str());
  if (FAILED(f->CreateFormatConverter(&conv)) ||
      FAILED(conv->Initialize(frame, GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone, nullptr, 0.0,
                              WICBitmapPaletteTypeCustom)))
    Fail("cannot convert %s to RGBA", path.c_str());
  UINT w = 0, h = 0;
  conv->GetSize(&w, &h);
  Image img;
  img.alloc(static_cast<int>(w), static_cast<int>(h));
  if (FAILED(conv->CopyPixels(nullptr, w * 4, static_cast<UINT>(img.px.size()), img.px.data())))
    Fail("cannot decode %s", path.c_str());
  return img;
}

// channels: 4 = RGBA, 3 = RGB (alpha dropped), 1 = grey from the alpha channel written as RGB (so an
// RGB-only upscaler can process it).
void SavePng(const std::string& path, const Image& img, int channels) {
  IWICImagingFactory* f = Wic();
  Com<IWICStream> stream;
  Com<IWICBitmapEncoder> enc;
  Com<IWICBitmapFrameEncode> frame;
  const std::wstring wpath = Widen(path);
  if (FAILED(f->CreateStream(&stream)) || FAILED(stream->InitializeFromFilename(wpath.c_str(), GENERIC_WRITE)))
    Fail("cannot write %s", path.c_str());
  if (FAILED(f->CreateEncoder(GUID_ContainerFormatPng, nullptr, &enc)) ||
      FAILED(enc->Initialize(stream, WICBitmapEncoderNoCache)) || FAILED(enc->CreateNewFrame(&frame, nullptr)) ||
      FAILED(frame->Initialize(nullptr)))
    Fail("PNG encoder setup failed for %s", path.c_str());
  const UINT w = static_cast<UINT>(img.w), h = static_cast<UINT>(img.h);
  frame->SetSize(w, h);
  WICPixelFormatGUID fmt = channels == 4 ? GUID_WICPixelFormat32bppBGRA : GUID_WICPixelFormat24bppBGR;
  frame->SetPixelFormat(&fmt);
  const UINT bpp = IsEqualGUID(fmt, GUID_WICPixelFormat32bppBGRA) ? 4 : 3;
  if (bpp != 4 && channels == 4) Fail("PNG encoder refused 32bpp for %s", path.c_str());
  std::vector<uint8_t> row(static_cast<size_t>(w) * bpp);
  for (UINT y = 0; y < h; ++y) {
    for (UINT x = 0; x < w; ++x) {
      const uint8_t* s = img.at(static_cast<int>(x), static_cast<int>(y));
      uint8_t* d = &row[static_cast<size_t>(x) * bpp];
      if (channels == 1) {
        d[0] = d[1] = d[2] = s[3];
      } else {
        d[0] = s[2];
        d[1] = s[1];
        d[2] = s[0];
      }
      if (bpp == 4) d[3] = s[3];
    }
    if (FAILED(frame->WritePixels(1, bpp * w, static_cast<UINT>(row.size()), row.data())))
      Fail("cannot write pixels to %s", path.c_str());
  }
  if (FAILED(frame->Commit()) || FAILED(enc->Commit())) Fail("cannot finish %s", path.c_str());
}

// ------------------------------------------------------------------------------------------- files

std::vector<uint8_t> ReadRange(const std::string& path, uint64_t offset, size_t length) {
  FILE* fp = std::fopen(path.c_str(), "rb");
  if (!fp) Fail("cannot open %s", path.c_str());
  _fseeki64(fp, static_cast<long long>(offset), SEEK_SET);
  std::vector<uint8_t> d(length);
  const size_t got = std::fread(d.data(), 1, length, fp);
  std::fclose(fp);
  if (got != length) Fail("short read from %s", path.c_str());
  return d;
}

void WriteFile(const std::string& path, const std::vector<uint8_t>& d) {
  FILE* fp = std::fopen(path.c_str(), "wb");
  if (!fp) Fail("cannot create %s", path.c_str());
  std::fwrite(d.data(), 1, d.size(), fp);
  std::fclose(fp);
}

uint32_t Crc32(const uint8_t* p, size_t n, uint32_t crc = 0) {
  static uint32_t table[256];
  static bool init = false;
  if (!init) {
    for (uint32_t i = 0; i < 256; ++i) {
      uint32_t c = i;
      for (int k = 0; k < 8; ++k) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
      table[i] = c;
    }
    init = true;
  }
  crc = ~crc;
  for (size_t i = 0; i < n; ++i) crc = table[(crc ^ p[i]) & 0xFF] ^ (crc >> 8);
  return ~crc;
}

// ------------------------------------------------------------------------------------------- formats

enum class Fmt { DXT1, DXT3, DXT5, RGBA8, BGRA8 };

Fmt ParseFmt(const std::string& s) {
  if (s == "dxt1") return Fmt::DXT1;
  if (s == "dxt3") return Fmt::DXT3;
  if (s == "dxt5") return Fmt::DXT5;
  if (s == "rgba8") return Fmt::RGBA8;
  if (s == "bgra8") return Fmt::BGRA8;
  Fail("unknown format %s", s.c_str());
}

size_t LevelSize(Fmt f, int w, int h) {
  const size_t bw = static_cast<size_t>(std::max(1, (w + 3) / 4)), bh = static_cast<size_t>(std::max(1, (h + 3) / 4));
  switch (f) {
    case Fmt::DXT1: return bw * bh * 8;
    case Fmt::DXT3:
    case Fmt::DXT5: return bw * bh * 16;
    default: return static_cast<size_t>(w) * h * 4;
  }
}

void Unpack565(uint16_t v, int c[3]) {
  const int r = (v >> 11) & 31, g = (v >> 5) & 63, b = v & 31;
  c[0] = (r << 3) | (r >> 2);
  c[1] = (g << 2) | (g >> 4);
  c[2] = (b << 3) | (b >> 2);
}

uint16_t Pack565(const float c[3]) {
  auto q = [](float v, int maxv) {
    const int i = static_cast<int>(std::floor(std::clamp(v, 0.f, 255.f) * maxv / 255.f + 0.5f));
    return std::clamp(i, 0, maxv);
  };
  return static_cast<uint16_t>((q(c[0], 31) << 11) | (q(c[1], 63) << 5) | q(c[2], 31));
}

// Palette of a colour block as the reference decoder builds it (integer, like tools/g1t/g1t_dump.py).
void ColorPalette(uint16_t c0, uint16_t c1, bool four, int pal[4][4]) {
  int p0[3], p1[3];
  Unpack565(c0, p0);
  Unpack565(c1, p1);
  for (int k = 0; k < 3; ++k) {
    pal[0][k] = p0[k];
    pal[1][k] = p1[k];
    if (four) {
      pal[2][k] = (2 * p0[k] + p1[k]) / 3;
      pal[3][k] = (p0[k] + 2 * p1[k]) / 3;
    } else {
      pal[2][k] = (p0[k] + p1[k]) / 2;
      pal[3][k] = 0;
    }
  }
  pal[0][3] = pal[1][3] = pal[2][3] = 255;
  pal[3][3] = four ? 255 : 0;
}

void DecodeColor(const uint8_t* b, uint8_t out[16][4], bool dxt1) {
  const uint16_t c0 = static_cast<uint16_t>(b[0] | b[1] << 8), c1 = static_cast<uint16_t>(b[2] | b[3] << 8);
  const uint32_t bits = static_cast<uint32_t>(b[4] | b[5] << 8 | b[6] << 16) | static_cast<uint32_t>(b[7]) << 24;
  int pal[4][4];
  ColorPalette(c0, c1, !dxt1 || c0 > c1, pal);
  for (int i = 0; i < 16; ++i) {
    const int* p = pal[(bits >> (2 * i)) & 3];
    for (int k = 0; k < 4; ++k) out[i][k] = static_cast<uint8_t>(p[k]);
  }
}

void AlphaPalette(int a0, int a1, int pal[8]) {
  pal[0] = a0;
  pal[1] = a1;
  if (a0 > a1) {
    for (int i = 1; i < 7; ++i) pal[1 + i] = ((7 - i) * a0 + i * a1) / 7;
  } else {
    for (int i = 1; i < 5; ++i) pal[1 + i] = ((5 - i) * a0 + i * a1) / 5;
    pal[6] = 0;
    pal[7] = 255;
  }
}

void DecodeAlpha5(const uint8_t* b, uint8_t out[16][4]) {
  int pal[8];
  AlphaPalette(b[0], b[1], pal);
  uint64_t bits = 0;
  for (int i = 0; i < 6; ++i) bits |= static_cast<uint64_t>(b[2 + i]) << (8 * i);
  for (int i = 0; i < 16; ++i) out[i][3] = static_cast<uint8_t>(pal[(bits >> (3 * i)) & 7]);
}

Image DecodeLevel(Fmt f, int w, int h, const uint8_t* d) {
  Image img;
  img.alloc(w, h);
  if (f == Fmt::RGBA8 || f == Fmt::BGRA8) {
    for (size_t i = 0; i < static_cast<size_t>(w) * h; ++i) {
      const uint8_t* s = d + i * 4;
      uint8_t* o = &img.px[i * 4];
      if (f == Fmt::RGBA8) {
        std::memcpy(o, s, 4);
      } else {
        o[0] = s[2];
        o[1] = s[1];
        o[2] = s[0];
        o[3] = s[3];
      }
    }
    return img;
  }
  const size_t bs = f == Fmt::DXT1 ? 8 : 16;
  size_t pos = 0;
  for (int by = 0; by < std::max(1, (h + 3) / 4); ++by) {
    for (int bx = 0; bx < std::max(1, (w + 3) / 4); ++bx, pos += bs) {
      uint8_t blk[16][4];
      const uint8_t* b = d + pos;
      if (f == Fmt::DXT1) {
        DecodeColor(b, blk, true);
      } else {
        DecodeColor(b + 8, blk, false);
        if (f == Fmt::DXT5) {
          DecodeAlpha5(b, blk);
        } else {
          for (int i = 0; i < 16; ++i) {
            const int nib = (b[i / 2] >> (4 * (i & 1))) & 15;
            blk[i][3] = static_cast<uint8_t>(nib * 17);
          }
        }
      }
      for (int i = 0; i < 16; ++i) {
        const int x = bx * 4 + (i & 3), y = by * 4 + i / 4;
        if (x < w && y < h) std::memcpy(img.at(x, y), blk[i], 4);
      }
    }
  }
  return img;
}

// ---- BC1 colour encoder: principal-axis range fit, then least-squares refinement of the endpoints
// from the chosen indices (keeps the better of each step). 4-colour mode for opaque blocks, 3-colour
// mode with index 3 = transparent when `transparent` marks texels (DXT1 punch-through only).

struct ColorFit {
  uint16_t c0, c1;
  uint32_t bits;
  float err;
};

ColorFit EvalEndpoints(const float px[16][3], const bool transparent[16], bool three, uint16_t c0, uint16_t c1) {
  if (!three && c0 < c1) std::swap(c0, c1);
  if (three && c0 > c1) std::swap(c0, c1);
  const bool four = !three && c0 > c1;
  int pal[4][4];
  ColorPalette(c0, c1, four || (!three && c0 == c1), pal);
  ColorFit r{c0, c1, 0, 0.f};
  const int nsel = four || (!three && c0 == c1) ? 4 : 3;
  for (int i = 0; i < 16; ++i) {
    if (transparent[i]) {
      r.bits |= 3u << (2 * i);
      continue;
    }
    float best = 1e30f;
    int bi = 0;
    for (int k = 0; k < nsel; ++k) {
      if (!four && !three && c0 == c1 && k > 0) break;  // solid block: index 0 only (valid in either mode)
      const float dr = px[i][0] - pal[k][0], dg = px[i][1] - pal[k][1], db = px[i][2] - pal[k][2];
      const float e = dr * dr + dg * dg + db * db;
      if (e < best) {
        best = e;
        bi = k;
      }
    }
    r.bits |= static_cast<uint32_t>(bi) << (2 * i);
    r.err += best;
  }
  return r;
}

void EncodeColor(const uint8_t in[16][4], bool punch, uint8_t out[8]) {
  float px[16][3];
  bool transparent[16];
  int n = 0;
  for (int i = 0; i < 16; ++i) {
    transparent[i] = punch && in[i][3] < 128;
    for (int k = 0; k < 3; ++k) px[i][k] = in[i][k];
    n += !transparent[i];
  }
  const bool three = n < 16;
  ColorFit best{0, 0, 0xFFFFFFFFu, 0.f};
  if (n > 0) {
    float mean[3] = {0, 0, 0};
    for (int i = 0; i < 16; ++i)
      if (!transparent[i])
        for (int k = 0; k < 3; ++k) mean[k] += px[i][k] / n;
    float cov[6] = {0, 0, 0, 0, 0, 0};
    for (int i = 0; i < 16; ++i) {
      if (transparent[i]) continue;
      const float r = px[i][0] - mean[0], g = px[i][1] - mean[1], b = px[i][2] - mean[2];
      cov[0] += r * r;
      cov[1] += r * g;
      cov[2] += r * b;
      cov[3] += g * g;
      cov[4] += g * b;
      cov[5] += b * b;
    }
    // power iteration, started from the covariance column of largest norm: a fixed (1,1,1) start is
    // orthogonal to axes such as red<->blue (terrain blend maps) and would collapse both endpoints
    float axis[3] = {0.577f, 0.577f, 0.577f};
    {
      const float col[3][3] = {{cov[0], cov[1], cov[2]}, {cov[1], cov[3], cov[4]}, {cov[2], cov[4], cov[5]}};
      float best_n = 1e-6f;
      for (const auto& c : col) {
        const float nrm = std::sqrt(c[0] * c[0] + c[1] * c[1] + c[2] * c[2]);
        if (nrm > best_n) {
          best_n = nrm;
          for (int k = 0; k < 3; ++k) axis[k] = c[k] / nrm;
        }
      }
    }
    for (int it = 0; it < 8; ++it) {
      const float x = cov[0] * axis[0] + cov[1] * axis[1] + cov[2] * axis[2];
      const float y = cov[1] * axis[0] + cov[3] * axis[1] + cov[4] * axis[2];
      const float z = cov[2] * axis[0] + cov[4] * axis[1] + cov[5] * axis[2];
      const float len = std::sqrt(x * x + y * y + z * z);
      if (len < 1e-6f) break;
      axis[0] = x / len;
      axis[1] = y / len;
      axis[2] = z / len;
    }
    float lo = 1e30f, hi = -1e30f;
    for (int i = 0; i < 16; ++i) {
      if (transparent[i]) continue;
      const float t = (px[i][0] - mean[0]) * axis[0] + (px[i][1] - mean[1]) * axis[1] + (px[i][2] - mean[2]) * axis[2];
      lo = std::min(lo, t);
      hi = std::max(hi, t);
    }
    float e0[3], e1[3];
    for (int k = 0; k < 3; ++k) {
      e0[k] = mean[k] + hi * axis[k];
      e1[k] = mean[k] + lo * axis[k];
    }
    best = EvalEndpoints(px, transparent, three, Pack565(e0), Pack565(e1));
    // inset variant (pulls the endpoints in by 1/16 of the range, as most fast encoders do)
    float i0[3], i1[3];
    for (int k = 0; k < 3; ++k) {
      const float inset = (e0[k] - e1[k]) / 16.f;
      i0[k] = e0[k] - inset;
      i1[k] = e1[k] + inset;
    }
    ColorFit c = EvalEndpoints(px, transparent, three, Pack565(i0), Pack565(i1));
    if (c.err < best.err) best = c;
    // least-squares refinement: x_i = a_i*E0 + b_i*E1 with weights from the chosen indices
    for (int it = 0; it < 3 && best.err > 0; ++it) {
      const bool four = !three && best.c0 > best.c1;
      float aa = 0, bb = 0, ab = 0, ax[3] = {0, 0, 0}, bx[3] = {0, 0, 0};
      for (int i = 0; i < 16; ++i) {
        if (transparent[i]) continue;
        const int idx = (best.bits >> (2 * i)) & 3;
        float a;
        if (four) {
          static const float w4[4] = {1.f, 0.f, 2.f / 3, 1.f / 3};
          a = w4[idx];
        } else {
          static const float w3[4] = {1.f, 0.f, 0.5f, 0.f};
          a = w3[idx];
        }
        const float b = 1.f - a;
        aa += a * a;
        bb += b * b;
        ab += a * b;
        for (int k = 0; k < 3; ++k) {
          ax[k] += a * px[i][k];
          bx[k] += b * px[i][k];
        }
      }
      const float det = aa * bb - ab * ab;
      if (std::fabs(det) < 1e-6f) break;
      float n0[3], n1[3];
      for (int k = 0; k < 3; ++k) {
        n0[k] = (bb * ax[k] - ab * bx[k]) / det;
        n1[k] = (aa * bx[k] - ab * ax[k]) / det;
      }
      // the refined endpoints belong to the palette slots 0 and 1 of the current block
      const ColorFit cand = EvalEndpoints(px, transparent, three, Pack565(n0), Pack565(n1));
      if (cand.err + 1e-3f < best.err)
        best = cand;
      else
        break;
    }
  } else {
    best = ColorFit{0, 0, 0xFFFFFFFFu, 0.f};  // c0 == c1: 3-colour mode, every texel index 3 (transparent)
  }
  out[0] = static_cast<uint8_t>(best.c0);
  out[1] = static_cast<uint8_t>(best.c0 >> 8);
  out[2] = static_cast<uint8_t>(best.c1);
  out[3] = static_cast<uint8_t>(best.c1 >> 8);
  for (int k = 0; k < 4; ++k) out[4 + k] = static_cast<uint8_t>(best.bits >> (8 * k));
}

// ---- BC3 alpha: tries the 8-value mode on [min, max] and the 6-value mode on the values strictly
// inside (0, 255) (0 and 255 are exact there), keeps the smaller error.
void EncodeAlpha5(const uint8_t in[16][4], uint8_t out[8]) {
  int mn = 255, mx = 0, imn = 255, imx = 0;
  for (int i = 0; i < 16; ++i) {
    const int a = in[i][3];
    mn = std::min(mn, a);
    mx = std::max(mx, a);
    if (a > 0 && a < 255) {
      imn = std::min(imn, a);
      imx = std::max(imx, a);
    }
  }
  auto fit = [&](int a0, int a1, uint64_t* bits) {
    int pal[8];
    AlphaPalette(a0, a1, pal);
    int err = 0;
    *bits = 0;
    for (int i = 0; i < 16; ++i) {
      int best = 1 << 30, bi = 0;
      for (int k = 0; k < 8; ++k) {
        const int d = std::abs(in[i][3] - pal[k]);
        if (d < best) {
          best = d;
          bi = k;
        }
      }
      err += best * best;
      *bits |= static_cast<uint64_t>(bi) << (3 * i);
    }
    return err;
  };
  uint64_t bits8 = 0, bits6 = 0;
  int a0 = mx, a1 = mn;
  if (a0 == a1) {  // constant: a0 == a1 is the 6-value mode, index 0 exact
    out[0] = out[1] = static_cast<uint8_t>(a0);
    std::memset(out + 2, 0, 6);
    return;
  }
  const int e8 = fit(a0, a1, &bits8);
  int e6 = 1 << 30;
  int b0 = imn, b1 = imx;
  if (imx >= imn) {  // (a single inner value gives a0 == a1, which is still the 6-value mode)
    e6 = fit(b0, b1, &bits6);
  } else {
    b0 = 0;
    b1 = 255;
    e6 = fit(b0, b1, &bits6);  // only 0 and 255 present
  }
  uint64_t bits = bits8;
  if (e6 < e8) {
    a0 = b0;
    a1 = b1;
    bits = bits6;
  }
  out[0] = static_cast<uint8_t>(a0);
  out[1] = static_cast<uint8_t>(a1);
  for (int k = 0; k < 6; ++k) out[2 + k] = static_cast<uint8_t>(bits >> (8 * k));
}

std::vector<uint8_t> EncodeLevel(Fmt f, const Image& img, bool punch) {
  std::vector<uint8_t> out;
  if (f == Fmt::RGBA8 || f == Fmt::BGRA8) {
    out.resize(img.px.size());
    for (size_t i = 0; i < img.px.size(); i += 4) {
      if (f == Fmt::RGBA8) {
        std::memcpy(&out[i], &img.px[i], 4);
      } else {
        out[i] = img.px[i + 2];
        out[i + 1] = img.px[i + 1];
        out[i + 2] = img.px[i];
        out[i + 3] = img.px[i + 3];
      }
    }
    return out;
  }
  out.reserve(LevelSize(f, img.w, img.h));
  const int bw = std::max(1, (img.w + 3) / 4), bh = std::max(1, (img.h + 3) / 4);
  for (int by = 0; by < bh; ++by) {
    for (int bx = 0; bx < bw; ++bx) {
      uint8_t blk[16][4];
      for (int i = 0; i < 16; ++i) {
        const int x = std::min(img.w - 1, bx * 4 + (i & 3)), y = std::min(img.h - 1, by * 4 + i / 4);
        std::memcpy(blk[i], img.at(x, y), 4);
      }
      uint8_t b[16];
      if (f == Fmt::DXT1) {
        EncodeColor(blk, punch, b);
        out.insert(out.end(), b, b + 8);
        continue;
      }
      if (f == Fmt::DXT5) {
        EncodeAlpha5(blk, b);
      } else {
        std::memset(b, 0, 8);
        for (int i = 0; i < 16; ++i) b[i / 2] |= static_cast<uint8_t>(((blk[i][3] * 15 + 127) / 255) << (4 * (i & 1)));
      }
      EncodeColor(blk, false, b + 8);
      out.insert(out.end(), b, b + 16);
    }
  }
  return out;
}

// ------------------------------------------------------------------------------------------- resampling

enum class Filter { Lanczos3, Mitchell, CatRom, Box };

Filter ParseFilter(const std::string& s) {
  if (s == "lanczos3") return Filter::Lanczos3;
  if (s == "mitchell") return Filter::Mitchell;
  if (s == "catrom" || s == "bicubic") return Filter::CatRom;
  if (s == "box") return Filter::Box;
  Fail("unknown filter %s", s.c_str());
}

double Kernel(Filter f, double x) {
  x = std::fabs(x);
  switch (f) {
    case Filter::Lanczos3: {
      if (x < 1e-9) return 1.0;
      if (x >= 3.0) return 0.0;
      const double pi = 3.14159265358979323846, p = pi * x;
      return 3.0 * std::sin(p) * std::sin(p / 3.0) / (p * p);
    }
    case Filter::Mitchell:
    case Filter::CatRom: {
      const double B = f == Filter::Mitchell ? 1.0 / 3 : 0.0, C = f == Filter::Mitchell ? 1.0 / 3 : 0.5;
      if (x < 1)
        return ((12 - 9 * B - 6 * C) * x * x * x + (-18 + 12 * B + 6 * C) * x * x + (6 - 2 * B)) / 6;
      if (x < 2)
        return ((-B - 6 * C) * x * x * x + (6 * B + 30 * C) * x * x + (-12 * B - 48 * C) * x + (8 * B + 24 * C)) / 6;
      return 0.0;
    }
    case Filter::Box: return x <= 0.5 ? 1.0 : 0.0;
  }
  return 0.0;
}

double Support(Filter f) { return f == Filter::Lanczos3 ? 3.0 : f == Filter::Box ? 0.5 : 2.0; }

struct Taps {
  int first;
  std::vector<float> w;
};

std::vector<Taps> Weights(int n_in, int n_out, Filter f) {
  const double scale = std::max(1.0, static_cast<double>(n_in) / n_out);  // widen when shrinking
  const double support = Support(f) * scale;
  std::vector<Taps> out(static_cast<size_t>(n_out));
  for (int o = 0; o < n_out; ++o) {
    const double c = (o + 0.5) * n_in / n_out - 0.5;
    const int lo = static_cast<int>(std::floor(c - support)) + 1, hi = static_cast<int>(std::floor(c + support));
    Taps& t = out[static_cast<size_t>(o)];
    t.first = lo;
    double sum = 0;
    std::vector<double> ws;
    for (int i = lo; i <= hi; ++i) {
      double k = Kernel(f, (i - c) / scale);
      if (f == Filter::Box && hi == lo) k = 1.0;
      ws.push_back(k);
      sum += k;
    }
    if (std::fabs(sum) < 1e-12) {
      ws.assign(ws.size(), 0.0);
      ws[ws.size() / 2] = 1.0;
      sum = 1.0;
    }
    for (double k : ws) t.w.push_back(static_cast<float>(k / sum));
  }
  return out;
}

// Resamples the crop rectangle of `in` to ow x oh. Streams source rows (memory: taps x ow x 16 bytes
// besides the two images), so an 8192^2 upscaler output fits a 32-bit process.
Image Resample(const Image& in, int cx, int cy, int cw, int ch, int ow, int oh, Filter f, bool premul) {
  const std::vector<Taps> wx = Weights(cw, ow, f), wy = Weights(ch, oh, f);
  std::vector<std::vector<float>> rows(static_cast<size_t>(ch));
  auto row = [&](int r) -> const std::vector<float>& {
    r = std::clamp(r, 0, ch - 1);
    std::vector<float>& dst = rows[static_cast<size_t>(r)];
    if (dst.empty()) {
      dst.assign(static_cast<size_t>(ow) * 4, 0.f);
      for (int o = 0; o < ow; ++o) {
        const Taps& t = wx[static_cast<size_t>(o)];
        float acc[4] = {0, 0, 0, 0};
        for (size_t k = 0; k < t.w.size(); ++k) {
          const int sx = std::clamp(t.first + static_cast<int>(k), 0, cw - 1);
          const uint8_t* p = in.at(cx + sx, cy + r);
          const float a = premul ? p[3] / 255.f : 1.f;
          acc[0] += t.w[k] * p[0] * a;
          acc[1] += t.w[k] * p[1] * a;
          acc[2] += t.w[k] * p[2] * a;
          acc[3] += t.w[k] * p[3];
        }
        std::memcpy(&dst[static_cast<size_t>(o) * 4], acc, sizeof acc);
      }
    }
    return dst;
  };
  Image out;
  out.alloc(ow, oh);
  std::vector<float> acc(static_cast<size_t>(ow) * 4);
  int freed = 0;
  for (int oy = 0; oy < oh; ++oy) {
    const Taps& t = wy[static_cast<size_t>(oy)];
    std::fill(acc.begin(), acc.end(), 0.f);
    for (size_t k = 0; k < t.w.size(); ++k) {
      const std::vector<float>& r = row(t.first + static_cast<int>(k));
      const float wk = t.w[k];
      for (size_t i = 0; i < acc.size(); ++i) acc[i] += wk * r[i];
    }
    for (int x = 0; x < ow; ++x) {
      const float* a = &acc[static_cast<size_t>(x) * 4];
      uint8_t* o = out.at(x, oy);
      const float alpha = std::clamp(a[3], 0.f, 255.f);
      if (premul) {
        const float inv = alpha > 0.5f ? 255.f / alpha : 0.f;
        for (int k = 0; k < 3; ++k) o[k] = Clamp8(a[k] * inv);
      } else {
        for (int k = 0; k < 3; ++k) o[k] = Clamp8(a[k]);
      }
      o[3] = Clamp8(alpha);
    }
    // release source rows that no later output row needs (tap windows only move forward)
    const int next = oy + 1 < oh ? std::clamp(wy[static_cast<size_t>(oy + 1)].first, 0, ch - 1) : ch;
    for (; freed < next; ++freed) std::vector<float>().swap(rows[static_cast<size_t>(freed)]);
  }
  return out;
}

// Fills the RGB of transparent texels (alpha < 8) from their neighbours, so that an RGB-only upscaler
// and the resampler see no black fringe. Iterative dilation, then the mean opaque colour.
void Bleed(Image& img) {
  const int w = img.w, h = img.h;
  std::vector<uint8_t> known(static_cast<size_t>(w) * h);
  double sum[3] = {0, 0, 0};
  size_t n = 0;
  for (int y = 0; y < h; ++y)
    for (int x = 0; x < w; ++x) {
      const uint8_t* p = img.at(x, y);
      known[static_cast<size_t>(y) * w + x] = p[3] >= 8;
      if (p[3] >= 8) {
        for (int k = 0; k < 3; ++k) sum[k] += p[k];
        ++n;
      }
    }
  if (n == 0 || n == static_cast<size_t>(w) * h) return;
  for (int pass = 0; pass < 16; ++pass) {
    std::vector<uint8_t> next = known;
    bool any = false;
    for (int y = 0; y < h; ++y)
      for (int x = 0; x < w; ++x) {
        if (known[static_cast<size_t>(y) * w + x]) continue;
        int acc[3] = {0, 0, 0}, c = 0;
        for (int dy = -1; dy <= 1; ++dy)
          for (int dx = -1; dx <= 1; ++dx) {
            const int sx = x + dx, sy = y + dy;
            if (sx < 0 || sy < 0 || sx >= w || sy >= h || !known[static_cast<size_t>(sy) * w + sx]) continue;
            const uint8_t* q = img.at(sx, sy);
            for (int k = 0; k < 3; ++k) acc[k] += q[k];
            ++c;
          }
        if (c) {
          uint8_t* p = img.at(x, y);
          for (int k = 0; k < 3; ++k) p[k] = static_cast<uint8_t>(acc[k] / c);
          next[static_cast<size_t>(y) * w + x] = 1;
          any = true;
        }
      }
    known.swap(next);
    if (!any) break;
  }
  for (int y = 0; y < h; ++y)
    for (int x = 0; x < w; ++x)
      if (!known[static_cast<size_t>(y) * w + x]) {
        uint8_t* p = img.at(x, y);
        for (int k = 0; k < 3; ++k) p[k] = static_cast<uint8_t>(sum[k] / n);
      }
}

enum class AlphaMode { Opaque, Punch, Binary, Smooth, Spec };

AlphaMode ParseAlphaMode(const std::string& s) {
  if (s == "opaque") return AlphaMode::Opaque;
  if (s == "punch") return AlphaMode::Punch;
  if (s == "binary") return AlphaMode::Binary;
  if (s == "smooth") return AlphaMode::Smooth;
  if (s == "spec") return AlphaMode::Spec;
  Fail("unknown alpha mode %s", s.c_str());
}

bool Coverage(AlphaMode m) { return m == AlphaMode::Punch || m == AlphaMode::Binary || m == AlphaMode::Smooth; }

void FixAlpha(Image& img, AlphaMode m) {
  for (size_t i = 3; i < img.px.size(); i += 4) {
    if (m == AlphaMode::Opaque) img.px[i] = 255;
    if (m == AlphaMode::Punch || m == AlphaMode::Binary) img.px[i] = img.px[i] >= 128 ? 255 : 0;
  }
}

Image HalfBox(const Image& in, bool premul) {
  Image out;
  out.alloc(std::max(1, in.w / 2), std::max(1, in.h / 2));
  for (int y = 0; y < out.h; ++y)
    for (int x = 0; x < out.w; ++x) {
      float acc[4] = {0, 0, 0, 0};
      int n = 0;
      for (int dy = 0; dy < 2; ++dy)
        for (int dx = 0; dx < 2; ++dx) {
          const int sx = std::min(in.w - 1, 2 * x + dx), sy = std::min(in.h - 1, 2 * y + dy);
          const uint8_t* p = in.at(sx, sy);
          const float a = premul ? p[3] / 255.f : 1.f;
          for (int k = 0; k < 3; ++k) acc[k] += p[k] * a;
          acc[3] += p[3];
          ++n;
        }
      uint8_t* o = out.at(x, y);
      const float alpha = acc[3] / n;
      const float div = premul ? (alpha > 0.5f ? alpha / 255.f * n : 0.f) : static_cast<float>(n);
      for (int k = 0; k < 3; ++k) o[k] = div > 0 ? Clamp8(acc[k] / div) : 0;
      o[3] = Clamp8(alpha);
    }
  return out;
}

int FullMips(int w, int h) {
  int n = 1;
  while (w > 1 || h > 1) {
    w = std::max(1, w / 2);
    h = std::max(1, h / 2);
    ++n;
  }
  return n;
}

// ------------------------------------------------------------------------------------------- DDS

std::vector<uint8_t> DdsHeader(Fmt f, int w, int h, int mips) {
  std::vector<uint8_t> d(128, 0);
  auto put = [&](size_t off, uint32_t v) { std::memcpy(&d[off], &v, 4); };
  std::memcpy(d.data(), "DDS ", 4);
  put(4, 124);
  const bool bc = f == Fmt::DXT1 || f == Fmt::DXT3 || f == Fmt::DXT5;
  put(8, 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | (bc ? 0x80000u : 0x8u));  // CAPS HEIGHT WIDTH PIXELFORMAT MIPMAPCOUNT
  put(12, static_cast<uint32_t>(h));
  put(16, static_cast<uint32_t>(w));
  put(20, bc ? static_cast<uint32_t>(LevelSize(f, w, h)) : static_cast<uint32_t>(w * 4));
  put(28, static_cast<uint32_t>(mips));
  put(76, 32);  // DDS_PIXELFORMAT
  if (bc) {
    put(80, 0x4);  // DDPF_FOURCC
    std::memcpy(&d[84], f == Fmt::DXT1 ? "DXT1" : f == Fmt::DXT3 ? "DXT3" : "DXT5", 4);
  } else {
    put(80, 0x41);  // DDPF_RGB | DDPF_ALPHAPIXELS: A8R8G8B8 (bytes B,G,R,A)
    put(88, 32);
    put(92, 0x00FF0000);
    put(96, 0x0000FF00);
    put(100, 0x000000FF);
    put(104, 0xFF000000);
    if (f == Fmt::RGBA8) {  // A8B8G8R8 (bytes R,G,B,A)
      put(92, 0x000000FF);
      put(100, 0x00FF0000);
    }
  }
  put(108, 0x1000 | (mips > 1 ? 0x400008u : 0u));  // TEXTURE (| COMPLEX | MIPMAP)
  return d;
}

// ------------------------------------------------------------------------------------------- stats

struct Psnr {
  double se_rgb = 0, se_a = 0;
  size_t n = 0;
  void add(const Image& a, const Image& b) {
    for (size_t i = 0; i < a.px.size(); i += 4) {
      for (int k = 0; k < 3; ++k) {
        const double d = static_cast<double>(a.px[i + k]) - b.px[i + k];
        se_rgb += d * d;
      }
      const double d = static_cast<double>(a.px[i + 3]) - b.px[i + 3];
      se_a += d * d;
    }
    n += a.px.size() / 4;
  }
  static double db(double se, size_t count) {
    if (count == 0) return 0;
    const double mse = se / count;
    return mse <= 0 ? 99.0 : 10.0 * std::log10(255.0 * 255.0 / mse);
  }
  double rgb() const { return db(se_rgb, n * 3); }
  double alpha() const { return db(se_a, n); }
};

// ------------------------------------------------------------------------------------------- commands

struct Args {
  std::vector<std::string> pos;
  std::vector<std::pair<std::string, std::string>> opt;
  std::vector<std::string> flags;
  std::string get(const char* k, const char* def = "") const {
    for (auto& [a, b] : opt)
      if (a == k) return b;
    return def;
  }
  bool has(const char* k) const {
    for (auto& f : flags)
      if (f == k) return true;
    for (auto& [a, b] : opt)
      if (a == k) return true;
    return false;
  }
};

Args Parse(const std::vector<std::string>& v) {
  static const char* kFlags[] = {"--bleed", "--alpha-from-rgb"};
  Args a;
  for (size_t i = 0; i < v.size(); ++i) {
    if (v[i].rfind("--", 0) == 0) {
      bool flag = false;
      for (const char* f : kFlags) flag |= v[i] == f;
      if (flag || i + 1 >= v.size()) {
        a.flags.push_back(v[i]);
      } else {
        a.opt.emplace_back(v[i], v[i + 1]);
        ++i;
      }
    } else {
      a.pos.push_back(v[i]);
    }
  }
  return a;
}

void Pair(const std::string& s, char sep, int* a, int* b) {
  if (std::sscanf(s.c_str(), sep == 'x' ? "%dx%d" : "%d,%d", a, b) != 2) Fail("bad pair %s", s.c_str());
}

void ClassifyAlpha(const Image& img) {
  int mn = 255, mx = 0;
  size_t mid = 0;
  double mean[3] = {0, 0, 0};
  for (size_t i = 0; i < img.px.size(); i += 4) {
    mn = std::min<int>(mn, img.px[i + 3]);
    mx = std::max<int>(mx, img.px[i + 3]);
    mid += img.px[i + 3] != 0 && img.px[i + 3] != 255;
    for (int k = 0; k < 3; ++k) mean[k] += img.px[i + k];
  }
  const double n = static_cast<double>(img.px.size() / 4);
  const char* kind = mn == 255 ? "opaque" : mid == 0 ? "binary" : "smooth";
  std::printf("alpha %s min %d max %d partial %zu mean_rgb %.0f %.0f %.0f\n", kind, mn, mx, mid, mean[0] / n,
              mean[1] / n, mean[2] / n);
}

// Wrap-around border of p texels on every side (for tiling textures: the upscaler then sees the
// neighbouring tile and leaves no seam; convert --crop removes the border again, scaled).
Image PadWrap(const Image& in, int p) {
  if (p <= 0) return in;
  Image out;
  out.alloc(in.w + 2 * p, in.h + 2 * p);
  for (int y = 0; y < out.h; ++y)
    for (int x = 0; x < out.w; ++x) {
      const int sx = ((x - p) % in.w + in.w) % in.w, sy = ((y - p) % in.h + in.h) % in.h;
      std::memcpy(out.at(x, y), in.at(sx, sy), 4);
    }
  return out;
}

// Writes the upscaler inputs of one RGBA image: --rgba (as is), --alpha (grey), --rgb (with --bleed:
// transparent texels filled from their neighbours). --pad N adds a wrap-around border first.
void WriteSplit(const Args& a, Image img) {
  ClassifyAlpha(img);
  img = PadWrap(img, std::atoi(a.get("--pad", "0").c_str()));
  if (a.has("--rgba")) SavePng(a.get("--rgba"), img, 4);
  if (a.has("--alpha")) SavePng(a.get("--alpha"), img, 1);
  if (a.has("--bleed")) Bleed(img);
  if (a.has("--rgb")) SavePng(a.get("--rgb"), img, 3);
}

int CmdSplit(const Args& a) {
  if (a.pos.empty()) Fail("split <in.png> [--rgb r.png] [--alpha a.png] [--rgba c.png] [--bleed] [--pad N]");
  WriteSplit(a, LoadPng(a.pos[0]));
  return 0;
}

int CmdDecode(const Args& a) {
  if (a.pos.size() < 5) Fail("decode <file> <offset> <fmt> <w> <h> ...");
  const Fmt f = ParseFmt(a.pos[2]);
  const int w = std::atoi(a.pos[3].c_str()), h = std::atoi(a.pos[4].c_str());
  const std::vector<uint8_t> d = ReadRange(a.pos[0], std::strtoull(a.pos[1].c_str(), nullptr, 0), LevelSize(f, w, h));
  WriteSplit(a, DecodeLevel(f, w, h, d.data()));
  return 0;
}

int CmdConvert(const Args& a) {
  if (!a.has("--rgb")) Fail("convert needs --rgb");
  Image img = LoadPng(a.get("--rgb"));
  const AlphaMode mode = ParseAlphaMode(a.get("--alpha-mode", "opaque"));
  const Filter filt = ParseFilter(a.get("--filter", "lanczos3"));
  if (a.has("--alpha")) {
    Image al = LoadPng(a.get("--alpha"));
    if (al.w != img.w || al.h != img.h) al = Resample(al, 0, 0, al.w, al.h, img.w, img.h, filt, false);
    for (size_t i = 0; i < img.px.size(); i += 4) img.px[i + 3] = al.px[i];  // grey: R carries the value
  } else if (!a.has("--alpha-from-rgb")) {
    for (size_t i = 3; i < img.px.size(); i += 4) img.px[i] = 255;
  }
  int cx = 0, cy = 0, cw = img.w, ch = img.h;
  if (a.has("--crop")) {
    if (std::sscanf(a.get("--crop").c_str(), "%d,%d,%d,%d", &cx, &cy, &cw, &ch) != 4) Fail("bad --crop");
    if (cx < 0 || cy < 0 || cw <= 0 || ch <= 0 || cx + cw > img.w || cy + ch > img.h) Fail("--crop outside image");
  }
  int ow = cw, oh = ch;
  if (a.has("--size")) Pair(a.get("--size"), 'x', &ow, &oh);
  Image out = (ow == cw && oh == ch && cx == 0 && cy == 0 && cw == img.w && ch == img.h)
                  ? img
                  : Resample(img, cx, cy, cw, ch, ow, oh, filt, Coverage(mode));
  if (a.has("--canvas")) {
    int W = 0, H = 0, X = 0, Y = 0;
    Pair(a.get("--canvas"), 'x', &W, &H);
    Pair(a.get("--at", "0,0"), ',', &X, &Y);
    Image canvas;
    canvas.alloc(W, H);
    for (int y = 0; y < out.h; ++y)
      for (int x = 0; x < out.w; ++x) {
        const int tx = x + X, ty = y + Y;
        if (tx >= 0 && ty >= 0 && tx < W && ty < H) std::memcpy(canvas.at(tx, ty), out.at(x, y), 4);
      }
    out = std::move(canvas);
  }
  FixAlpha(out, mode);
  if (a.has("--png")) SavePng(a.get("--png"), out, 4);
  if (!a.has("--raw") && !a.has("--dds")) return 0;
  const Fmt f = ParseFmt(a.get("--fmt", "dxt5"));
  int mips = std::atoi(a.get("--mips", "1").c_str());
  if (mips <= 0) mips = FullMips(out.w, out.h);
  std::vector<uint8_t> data;
  Image level = out;
  for (int m = 0; m < mips; ++m) {
    if (m) {
      level = HalfBox(level, Coverage(mode));
      FixAlpha(level, mode);
    }
    const std::vector<uint8_t> enc = EncodeLevel(f, level, mode == AlphaMode::Punch);
    data.insert(data.end(), enc.begin(), enc.end());
  }
  if (a.has("--raw")) WriteFile(a.get("--raw"), data);
  if (a.has("--dds")) {
    std::vector<uint8_t> dds = DdsHeader(f, out.w, out.h, mips);
    dds.insert(dds.end(), data.begin(), data.end());
    WriteFile(a.get("--dds"), dds);
  }
  std::printf("built %dx%d %d mip(s) %zu bytes\n", out.w, out.h, mips, data.size());
  return 0;
}

// Identity check: decode a stock texture, re-encode it with this encoder, compare. Reports PSNR of the
// re-encode against the stock decode (level 0), the share of blocks that came out byte-identical, the
// DXT1 1-bit mask agreement, and the PSNR of regenerated mips against the stock mips.
int CmdRoundtrip(const Args& a) {
  if (a.pos.size() < 6) Fail("roundtrip <file> <offset> <fmt> <w> <h> <mips>");
  const Fmt f = ParseFmt(a.pos[2]);
  const int w = std::atoi(a.pos[3].c_str()), h = std::atoi(a.pos[4].c_str()), mips = std::atoi(a.pos[5].c_str());
  size_t total = 0;
  for (int m = 0, lw = w, lh = h; m < mips; ++m, lw = std::max(1, lw / 2), lh = std::max(1, lh / 2))
    total += LevelSize(f, lw, lh);
  const std::vector<uint8_t> d = ReadRange(a.pos[0], std::strtoull(a.pos[1].c_str(), nullptr, 0), total);
  const Image stock = DecodeLevel(f, w, h, d.data());
  bool punch = false;
  for (size_t i = 3; f == Fmt::DXT1 && i < stock.px.size(); i += 4) punch |= stock.px[i] < 128;
  AlphaMode mode = punch ? AlphaMode::Punch : f == Fmt::DXT1 ? AlphaMode::Opaque : AlphaMode::Spec;
  if (a.has("--alpha-mode")) mode = ParseAlphaMode(a.get("--alpha-mode"));
  const std::vector<uint8_t> enc = EncodeLevel(f, stock, mode == AlphaMode::Punch);
  const Image again = DecodeLevel(f, w, h, enc.data());
  Psnr p;
  p.add(stock, again);
  size_t same = 0, blocks = 0, mask_bad = 0;
  if (f != Fmt::RGBA8 && f != Fmt::BGRA8) {
    const size_t bs = f == Fmt::DXT1 ? 8 : 16;
    blocks = enc.size() / bs;
    for (size_t b = 0; b < blocks; ++b) same += std::memcmp(&enc[b * bs], &d[b * bs], bs) == 0;
  } else {
    blocks = 1;
    same = std::memcmp(enc.data(), d.data(), enc.size()) == 0;
  }
  if (f == Fmt::DXT1)
    for (size_t i = 3; i < stock.px.size(); i += 4) mask_bad += (stock.px[i] < 128) != (again.px[i] < 128);
  // regenerated mips vs stock mips
  Psnr pm;
  Image lvl = stock;
  size_t pos = LevelSize(f, w, h);
  for (int m = 1, lw = w / 2, lh = h / 2; m < mips; ++m, lw = std::max(1, lw / 2), lh = std::max(1, lh / 2)) {
    lvl = HalfBox(lvl, Coverage(mode));
    const Image s = DecodeLevel(f, std::max(1, lw), std::max(1, lh), d.data() + pos);
    pos += LevelSize(f, std::max(1, lw), std::max(1, lh));
    pm.add(s, lvl);
  }
  std::printf("roundtrip %s %dx%d crc %08x psnr_rgb %.2f psnr_a %.2f same_blocks %zu/%zu dxt1_mask_mismatch %zu",
              a.pos[2].c_str(), w, h, Crc32(d.data(), LevelSize(f, w, h)), p.rgb(), p.alpha(), same, blocks,
              mask_bad);
  if (mips > 1) std::printf(" mips_psnr_rgb %.2f mips_psnr_a %.2f", pm.rgb(), pm.alpha());
  std::printf("\n");
  return 0;
}

// Sanity check of a built replacement against its stock texture. Decodes the DDS level 0,
// box-filters it to the stock size and compares it with the stock level 0. The RGB error is
// weighted by the stock alpha, because colour under transparent texels is free. A failed upscaler
// run lands far below the thresholds; a good one lands well above them (texture_upscale.md 3.5).
// A failed run is black or garbage PNGs, for example after a Vulkan device lost. Exit 1 = rejected.
int CmdCheck(const Args& a) {
  if (a.pos.size() < 6) Fail("check <dds> <stock file> <offset> <fmt> <w> <h> [--min-rgb DB] [--min-a DB]");
  const Fmt f = ParseFmt(a.pos[3]);
  const int w = std::atoi(a.pos[4].c_str()), h = std::atoi(a.pos[5].c_str());
  const double min_rgb = std::atof(a.get("--min-rgb", "12").c_str()), min_a = std::atof(a.get("--min-a", "12").c_str());
  const std::vector<uint8_t> hdr = ReadRange(a.pos[0], 0, 128);
  if (std::memcmp(hdr.data(), "DDS ", 4) != 0) Fail("%s is not a DDS file", a.pos[0].c_str());
  uint32_t dh = 0, dw = 0;
  std::memcpy(&dh, &hdr[12], 4);
  std::memcpy(&dw, &hdr[16], 4);
  if (w <= 0 || h <= 0 || dw < static_cast<uint32_t>(w) || dh < static_cast<uint32_t>(h) || dw % w || dh % h ||
      dw > 16384 || dh > 16384)
    Fail("%s: its size is not a multiple of the stock size", a.pos[0].c_str());
  const int W = static_cast<int>(dw), H = static_cast<int>(dh);
  const std::vector<uint8_t> rd = ReadRange(a.pos[0], 128, LevelSize(f, W, H));
  bool blank = true;
  for (uint8_t b : rd) blank &= b == 0;
  const Image big = DecodeLevel(f, W, H, rd.data());
  const Image rep = (W == w && H == h) ? big : Resample(big, 0, 0, W, H, w, h, Filter::Box, false);
  const std::vector<uint8_t> sd = ReadRange(a.pos[1], std::strtoull(a.pos[2].c_str(), nullptr, 0), LevelSize(f, w, h));
  const Image stock = DecodeLevel(f, w, h, sd.data());
  double se_rgb = 0, wsum = 0, se_a = 0;
  for (size_t i = 0; i < stock.px.size(); i += 4) {
    const double wa = stock.px[i + 3] / 255.0;
    for (int k = 0; k < 3; ++k) {
      const double d = static_cast<double>(rep.px[i + k]) - stock.px[i + k];
      se_rgb += wa * d * d;
    }
    wsum += 3 * wa;
    const double d = static_cast<double>(rep.px[i + 3]) - stock.px[i + 3];
    se_a += d * d;
  }
  const double rgb = wsum > 0 ? Psnr::db(se_rgb / wsum, 1) : 99.0;
  const double alpha = Psnr::db(se_a, stock.px.size() / 4);
  const bool bad = blank || rgb < min_rgb || alpha < min_a;
  std::printf("check %s %dx%d->%dx%d psnr_rgb %.2f psnr_a %.2f%s%s\n", a.pos[0].c_str(), w, h, W, H, rgb, alpha,
              blank ? " BLANK" : "", bad ? " REJECTED" : "");
  return bad ? 1 : 0;
}

int CmdCrc(const Args& a) {
  if (a.pos.size() < 3) Fail("crc <file> <offset> <length>");
  const std::vector<uint8_t> d = ReadRange(a.pos[0], std::strtoull(a.pos[1].c_str(), nullptr, 0),
                                           static_cast<size_t>(std::strtoull(a.pos[2].c_str(), nullptr, 0)));
  std::printf("%08x\n", Crc32(d.data(), d.size()));
  return 0;
}

int Run(const std::vector<std::string>& argv);

int CmdBatch(const Args& a) {
  if (a.pos.empty()) Fail("batch <jobs.txt>");
  FILE* fp = std::fopen(a.pos[0].c_str(), "rb");
  if (!fp) Fail("cannot open %s", a.pos[0].c_str());
  std::string line;
  int failures = 0, jobs = 0;
  for (int c = std::fgetc(fp);; c = std::fgetc(fp)) {
    if (c == '\n' || c == EOF) {
      if (!line.empty() && line.back() == '\r') line.pop_back();
      if (!line.empty() && line[0] != '#') {
        std::vector<std::string> v;
        size_t s = 0;
        for (size_t e; (e = line.find('\t', s)) != std::string::npos; s = e + 1) v.push_back(line.substr(s, e - s));
        v.push_back(line.substr(s));
        ++jobs;
        try {
          failures += Run(v) != 0;
        } catch (int) {
          ++failures;
        }
        std::fflush(stdout);
      }
      line.clear();
      if (c == EOF) break;
    } else {
      line.push_back(static_cast<char>(c));
    }
  }
  std::fclose(fp);
  std::printf("batch: %d job(s), %d failed\n", jobs, failures);
  return failures ? 1 : 0;
}

int Run(const std::vector<std::string>& argv) {
  if (argv.empty()) Fail("usage: dw6tex decode|split|convert|roundtrip|check|crc|batch ... (see the source header)");
  const Args a = Parse(std::vector<std::string>(argv.begin() + 1, argv.end()));
  const std::string& cmd = argv[0];
  if (cmd == "decode") return CmdDecode(a);
  if (cmd == "split") return CmdSplit(a);
  if (cmd == "convert") return CmdConvert(a);
  if (cmd == "roundtrip") return CmdRoundtrip(a);
  if (cmd == "crc") return CmdCrc(a);
  if (cmd == "check") return CmdCheck(a);
  if (cmd == "batch") return CmdBatch(a);
  Fail("unknown command %s", cmd.c_str());
}

}  // namespace

// The launcher has this file built in, for "DW6 Overhaul.exe --texture-tool ..." (launcher/src/main.cpp).
int TextureTool(const std::vector<std::string>& argv) {
  try {
    return Run(argv);
  } catch (int) {
    return 2;
  }
}

#ifndef DW6TEX_BUILT_IN
int main(int argc, char** argv) { return TextureTool(std::vector<std::string>(argv + 1, argv + argc)); }
#endif
