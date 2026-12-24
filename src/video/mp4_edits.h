#pragma once

// Start offsets of an MP4's tracks, from their edit lists. Media Foundation's MP4 source ignores them, and
// encoders rely on them: with B-frames the first picture's time stamp is not 0 (67 ms late at 30 fps), and AAC
// starts with 21 ms of encoder delay. Played as they are, picture and sound would be up to 50 ms apart.
// Header only and without game access: tests/movie_player_test.cpp uses it too.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <vector>

namespace dw6::video::mp4 {

struct TrackOffsets {
  // Add to a sample's time stamp to get its presentation time. 100 ns, 0 = no edit list.
  int64_t video = 0, audio = 0;
  int64_t first_picture = 0;  // the first picture's time stamp in the file, before the offset
};

// Whether time stamps come with the edit lists applied already, told by the first picture's: it is then nearer
// to first_picture + video than to first_picture. (A file cut without re-encoding has a large offset.)
inline bool AlreadyApplied(const TrackOffsets& o, int64_t first_pts) {
  const auto distance = [&](int64_t to) { return first_pts > to ? first_pts - to : to - first_pts; };
  return distance(o.first_picture + o.video) < distance(o.first_picture);
}

namespace detail {

inline uint32_t U32(const uint8_t* p) { return p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
inline uint64_t U64(const uint8_t* p) { return static_cast<uint64_t>(U32(p)) << 32 | U32(p + 4); }

// Calls fn(type, body, size) for each box in [p, p + size).
template <typename Fn>
void Boxes(const uint8_t* p, size_t size, Fn&& fn) {
  while (size >= 8) {
    uint64_t n = U32(p);
    size_t head = 8;
    if (n == 1 && size >= 16) n = U64(p + 8), head = 16;
    if (n == 0) n = size;
    if (n < head || n > size) return;
    fn(U32(p + 4), p + head, static_cast<size_t>(n) - head);
    p += n;
    size -= static_cast<size_t>(n);
  }
}

constexpr uint32_t Type(const char (&s)[5]) {
  return static_cast<uint32_t>(static_cast<uint8_t>(s[0])) << 24 | static_cast<uint8_t>(s[1]) << 16 |
         static_cast<uint8_t>(s[2]) << 8 | static_cast<uint8_t>(s[3]);
}

inline uint32_t Timescale(const uint8_t* p, size_t n) {  // mvhd and mdhd have it at the same place
  const size_t at = n && p[0] == 1 ? 20 : 12;
  return n >= at + 4 ? U32(p + at) : 0;
}

}  // namespace detail

// `moov`: the body of the moov box.
inline TrackOffsets ParseMoov(const uint8_t* moov, size_t size) {
  using namespace detail;
  TrackOffsets out;
  bool have_video = false, have_audio = false;
  uint32_t movie_scale = 0;
  Boxes(moov, size, [&](uint32_t type, const uint8_t* p, size_t n) {
    if (type == Type("mvhd")) movie_scale = Timescale(p, n);
    if (type != Type("trak")) return;
    uint32_t scale = 0, handler = 0;
    uint64_t empty = 0;
    int64_t start = 0, first = 0;
    bool edits = false;
    Boxes(p, n, [&](uint32_t t2, const uint8_t* p2, size_t n2) {
      if (t2 == Type("mdia"))
        Boxes(p2, n2, [&](uint32_t t3, const uint8_t* p3, size_t n3) {
          if (t3 == Type("mdhd")) scale = Timescale(p3, n3);
          if (t3 == Type("hdlr") && n3 >= 12) handler = U32(p3 + 8);
          if (t3 == Type("minf"))
            Boxes(p3, n3, [&](uint32_t t4, const uint8_t* p4, size_t n4) {
              if (t4 != Type("stbl")) return;
              Boxes(p4, n4, [&](uint32_t t5, const uint8_t* p5, size_t n5) {
                if (t5 == Type("ctts") && n5 >= 16 && U32(p5 + 4)) first = static_cast<int32_t>(U32(p5 + 12));
              });
            });
        });
      if (t2 == Type("edts"))
        Boxes(p2, n2, [&](uint32_t t3, const uint8_t* p3, size_t n3) {
          if (t3 != Type("elst") || n3 < 8) return;
          const bool wide = p3[0] == 1;
          const size_t entry = wide ? 20 : 12;
          const size_t count = U32(p3 + 4);
          for (size_t i = 0; i < count && 8 + (i + 1) * entry <= n3; ++i) {
            const uint8_t* e = p3 + 8 + i * entry;
            const uint64_t length = wide ? U64(e) : U32(e);
            const int64_t media = wide ? static_cast<int64_t>(U64(e + 8)) : static_cast<int32_t>(U32(e + 4));
            if (media < 0) {
              empty += length;  // the track starts later
              continue;
            }
            start = media;  // the first real edit; later ones (cuts) are not supported
            edits = true;
            break;
          }
        });
    });
    if (!edits || !scale) return;
    int64_t offset = -static_cast<int64_t>(start * 1e7 / scale);
    if (empty && movie_scale) offset += static_cast<int64_t>(empty * 1e7 / movie_scale);
    if (handler == Type("vide") && !have_video) {
      out.video = offset;
      out.first_picture = static_cast<int64_t>(first * 1e7 / scale);
    }
    if (handler == Type("soun") && !have_audio) out.audio = offset;
    have_video |= handler == Type("vide");
    have_audio |= handler == Type("soun");
  });
  return out;
}

inline TrackOffsets ReadOffsets(const wchar_t* path) {
  TrackOffsets out;
  std::unique_ptr<FILE, int (*)(FILE*)> f(_wfopen(path, L"rb"), &std::fclose);
  if (!f) return out;
  uint8_t head[16];
  int64_t at = 0;
  for (int i = 0; i < 64; ++i) {
    if (_fseeki64(f.get(), at, SEEK_SET) || std::fread(head, 1, 16, f.get()) < 8) return out;
    uint64_t n = detail::U32(head);
    const uint32_t type = detail::U32(head + 4);
    int skip = 8;
    if (n == 1) n = detail::U64(head + 8), skip = 16;
    if (type == detail::Type("moov")) {
      if (n < 16 || n > (16u << 20)) return out;
      std::vector<uint8_t> moov(static_cast<size_t>(n) - skip);
      if (_fseeki64(f.get(), at + skip, SEEK_SET) || std::fread(moov.data(), 1, moov.size(), f.get()) != moov.size()) return out;
      return ParseMoov(moov.data(), moov.size());
    }
    if (n < 8) return out;
    at += static_cast<int64_t>(n);
  }
  return out;
}

}  // namespace dw6::video::mp4
