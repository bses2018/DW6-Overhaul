// Test of the MP4 movie player (src/video) outside the game. It drives the player object the way
// DW6_WIN.exe does: raw calls through the COM slots FUN_00622e20 / 00622eb0 / 00622f60 / 00622900 use,
// once per 60 Hz frame, with a Direct3D 9 device made with the game's flags. The sound is muted.
//   cmake --build build/x86 --config Release --target movie_player_test
//   movie_player_test.exe                      pure logic: clock, colour matrices, edit lists (exit code 0 = pass)
//   movie_player_test.exe clip.mp4 [options]   plays the clip; exit code 0 = played to the end as asked
//     --mode 0|1|2       decoder: software, hardware, low memory (default: the automatic choice)
//     --dump N file      writes the picture of frame N (shown order) as raw RGB24, top row first
//     --skip S           the player presses skip after S seconds
//     --stall S          nothing is drawn for 2 s after S seconds (window dragged, device lost)
//     --reset S          device Reset after S seconds
//     --loops N          opens and closes the movie N times (address space must not grow)
//     --free MB          only so much address space is left before the movie opens
//     --sync             the clip has a white flash and a tone at the same times: prints both
//     --expect-fail      the clip must be refused (then the game would play the WMV)
#include <windows.h>
#include <d3d9.h>

#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

#include "video/movie_player.h"
#include "video/movie_shell.h"
#include "video/mp4_edits.h"

namespace dw6::log {
void Write(const char* fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  std::printf("  log: ");
  std::vprintf(fmt, ap);
  std::printf("\n");
  va_end(ap);
}
}  // namespace dw6::log

using namespace dw6::video;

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

constexpr int64_t kMs = 10000;

double Seconds() {
  static LARGE_INTEGER f = [] { LARGE_INTEGER x; QueryPerformanceFrequency(&x); return x; }();
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  return static_cast<double>(t.QuadPart) / f.QuadPart;
}

int UsedMb() {
  MEMORYSTATUSEX m{sizeof(m)};
  GlobalMemoryStatusEx(&m);
  return static_cast<int>((m.ullTotalVirtual - m.ullAvailVirtual) >> 20);
}

void TestClock() {
  MediaClock c;
  CHECK(c.At(5) == 0, "not started");
  c.Start(1000 * kMs, 0);
  CHECK(c.At(1500 * kMs) == 500 * kMs, "%lld", static_cast<long long>(c.At(1500 * kMs)));
  // Reports with +-3 ms of jitter: the clock must stay within 2 ms of the truth and never step back.
  int64_t last = 0, worst = 0;
  for (int i = 0; i < 1000; ++i) {
    const int64_t t = (1500 + i * 10) * kMs;
    c.Sync(t, t - 1000 * kMs + ((i * 7919) % 7 - 3) * kMs);
    const int64_t at = c.At(t);
    CHECK(at >= last, "ran backwards at %d", i);
    last = at;
    worst = (std::max)(worst, std::llabs(at - (t - 1000 * kMs)));
  }
  CHECK(worst <= 2 * kMs, "jitter %lld us", static_cast<long long>(worst / 10));
  // The device starts 30 ms late, then stalls for good: the clock waits with it.
  c.Start(0, 0);
  for (int i = 1; i <= 100; ++i) c.Sync(i * 10 * kMs, 200 * kMs);
  CHECK(c.At(1000 * kMs) <= 260 * kMs, "stall %lld ms", static_cast<long long>(c.At(1000 * kMs) / kMs));
}

// A one-track moov: time scale 30000, first picture at 2002 (67 ms), and an edit list that starts at `media`.
mp4::TrackOffsets OffsetsFor(uint32_t media) {
  using Bytes = std::vector<uint8_t>;
  const auto box = [](const char* type, std::initializer_list<uint32_t> words, std::initializer_list<Bytes> inner) {
    Bytes b(8);
    for (uint32_t w : words)
      for (int s = 24; s >= 0; s -= 8) b.push_back(static_cast<uint8_t>(w >> s));
    for (const Bytes& i : inner) b.insert(b.end(), i.begin(), i.end());
    for (int k = 0; k < 4; ++k) b[k] = static_cast<uint8_t>(b.size() >> (24 - 8 * k)), b[4 + k] = type[k];
    return b;
  };
  const Bytes trak = box("trak", {}, {box("edts", {}, {box("elst", {0, 1, 1000, media, 0x10000}, {})}),
                                      box("mdia", {}, {box("mdhd", {0, 0, 0, 30000, 0}, {}), box("hdlr", {0, 0, 0x76696465}, {}),
                                                       box("minf", {}, {box("stbl", {}, {box("ctts", {0, 1, 1, 2002}, {})})})})});
  return mp4::ParseMoov(trak.data(), trak.size());
}

void TestEdits() {
  const mp4::TrackOffsets usual = OffsetsFor(2002), cut = OffsetsFor(53814);
  CHECK(usual.video == -667333 && usual.first_picture == 667333, "%lld", static_cast<long long>(usual.video));
  CHECK(cut.video == -17938000, "%lld", static_cast<long long>(cut.video));
  CHECK(!mp4::AlreadyApplied(usual, 667333) && mp4::AlreadyApplied(usual, 0), "usual");
  CHECK(!mp4::AlreadyApplied(cut, 667333) && mp4::AlreadyApplied(cut, 667333 - 17938000), "cut");
  CHECK(!mp4::AlreadyApplied({}, 0), "no edit list");
}

void TestMatrix() {
  struct Case {
    Matrix m;
    bool full;
    int y, cb, cr, r, g, b;
  };
  // Code values of 100 % red / 75 % white etc. from BT.601 / BT.709.
  const Case cases[] = {{Matrix::kBt709, false, 16, 128, 128, 0, 0, 0},    {Matrix::kBt709, false, 235, 128, 128, 255, 255, 255},
                        {Matrix::kBt709, false, 63, 102, 240, 255, 0, 0},  {Matrix::kBt709, false, 173, 42, 26, 0, 255, 0},
                        {Matrix::kBt709, false, 32, 240, 118, 0, 0, 255},  {Matrix::kBt601, false, 81, 90, 240, 255, 0, 0},
                        {Matrix::kBt601, false, 145, 54, 34, 0, 255, 0},   {Matrix::kBt601, false, 41, 240, 110, 0, 0, 255},
                        {Matrix::kBt601, true, 76, 85, 255, 255, 0, 0},    {Matrix::kBt709, true, 255, 128, 128, 255, 255, 255}};
  for (const Case& c : cases) {
    for (int ten = 0; ten < 2; ++ten) {
      float m[3][4];
      YuvToRgb(c.m, c.full, ten != 0, m);
      const double peak_scale = c.full ? 1023.0 / 255.0 : 4.0;
      auto code = [&](int v, bool chroma) {
        if (!ten) return v / 255.0;
        const double v10 = c.full && !chroma ? v * peak_scale : c.full ? 512 + (v - 128) * peak_scale : v * 4.0;
        return v10 * 64.0 / 65535.0;
      };
      const double in[4] = {code(c.y, false), code(c.cb, true), code(c.cr, true), 1.0};
      const int want[3] = {c.r, c.g, c.b};
      for (int i = 0; i < 3; ++i) {
        double v = 0;
        for (int k = 0; k < 4; ++k) v += m[i][k] * in[k];
        const double got = (std::min)((std::max)(v, 0.0), 1.0) * 255.0;
        CHECK(std::fabs(got - want[i]) <= 2.5, "matrix %d full %d ten %d (%d,%d,%d) channel %d: %.1f, want %d",
              static_cast<int>(c.m), c.full, ten, c.y, c.cb, c.cr, i, got, want[i]);
      }
    }
  }
}

// ---- playing a clip ----

IDirect3DDevice9* g_dev = nullptr;
IDirect3DDevice9* Device() { return g_dev; }

// The game's calls, by slot offset.
template <typename... A>
HRESULT Slot(void* object, int offset, A... args) {
  using Fn = HRESULT(__stdcall*)(void*, A...);
  return reinterpret_cast<Fn>((*static_cast<void***>(object))[offset / 4])(object, args...);
}

void PollEvents(GameMoviePlayer* p) {  // FUN_00622e20
  long code = 0;
  LONG_PTR a = 0, b = 0;
  if (Slot(p->event, 0x20, &code, &a, &b, 0L) < 0) return;
  if (code == 1) p->state = 0;
  Slot(p->event, 0x30, code, a, b);
}

int64_t PositionOf(GameMoviePlayer* p) {  // FUN_00622eb0
  int64_t t = 0;
  Slot(p->seeking, 0x30, &t);
  return t;
}

void SetVolumeOf(GameMoviePlayer* p, long centibels) {  // FUN_00622f60
  static const GUID iid = {0x56A868B3, 0x0AD4, 0x11CE, {0xB0, 0x3A, 0x00, 0x20, 0xAF, 0x0B, 0xA7, 0x70}};
  void* audio = nullptr;
  if (Slot(p->graph, 0, &iid, &audio) >= 0) {
    Slot(audio, 0x1C, centibels);
    Slot(audio, 8);
  } else {
    CHECK(false, "no IBasicAudio");
  }
}

void ClosePlayer(GameMoviePlayer* p) {  // FUN_00622900
  Slot(p->control, 0x24);
  p->state = 4;
  for (void** slot : {&p->control, &p->event, &p->seeking, &p->graph, &p->filter}) {
    Slot(*slot, 8);
    *slot = nullptr;
  }
}

struct Tone {
  std::mutex mutex;
  bool on = false;
  int quiet = 0;
  std::vector<double> starts;
} g_tone;

void Tap(const float* s, size_t frames, int channels, int64_t media) {
  std::lock_guard lock(g_tone.mutex);
  for (size_t i = 0; i < frames; ++i) {
    float level = 0;
    for (int c = 0; c < channels; ++c) level = (std::max)(level, std::fabs(s[i * channels + c]));
    if (level > 0.02f) {
      if (!g_tone.on) g_tone.starts.push_back(media / 1e7 + static_cast<double>(i) / 48000);
      g_tone.on = true;
      g_tone.quiet = 0;
    } else if (++g_tone.quiet > 4800) {
      g_tone.on = false;
    }
  }
}

struct Args {
  std::wstring clip;
  int mode = -1, loops = 1, dump_frame = -1, free_mb = 0;
  std::string dump_file;
  double skip = -1, stall = -1, reset = -1;
  bool sync = false, expect_fail = false;
};

// Is the middle of the picture bright? Scaled down on the GPU first: reading a whole frame back is slow.
bool IsBright(IDirect3DTexture9* tex) {
  IDirect3DSurface9 *src = nullptr, *tiny = nullptr;
  tex->GetSurfaceLevel(0, &src);
  bool bright = false;
  if (SUCCEEDED(g_dev->CreateRenderTarget(16, 16, D3DFMT_X8R8G8B8, D3DMULTISAMPLE_NONE, 0, TRUE, &tiny, nullptr))) {
    g_dev->StretchRect(src, nullptr, tiny, nullptr, D3DTEXF_LINEAR);
    D3DLOCKED_RECT lock{};
    if (SUCCEEDED(tiny->LockRect(&lock, nullptr, D3DLOCK_READONLY))) {
      bright = static_cast<const uint8_t*>(lock.pBits)[8 * lock.Pitch + 8 * 4] > 128;
      tiny->UnlockRect();
    }
    tiny->Release();
  }
  src->Release();
  return bright;
}

bool ReadPicture(IDirect3DTexture9* tex, std::vector<uint8_t>* rgb, int* w, int* h) {
  D3DSURFACE_DESC d;
  tex->GetLevelDesc(0, &d);
  IDirect3DSurface9 *src = nullptr, *dst = nullptr;
  tex->GetSurfaceLevel(0, &src);
  HRESULT hr = g_dev->CreateOffscreenPlainSurface(d.Width, d.Height, d.Format, D3DPOOL_SYSTEMMEM, &dst, nullptr);
  if (SUCCEEDED(hr)) hr = g_dev->GetRenderTargetData(src, dst);
  D3DLOCKED_RECT lock{};
  if (SUCCEEDED(hr)) hr = dst->LockRect(&lock, nullptr, D3DLOCK_READONLY);
  if (SUCCEEDED(hr)) {
    *w = d.Width;
    *h = d.Height;
    rgb->resize(d.Width * d.Height * 3);
    for (UINT y = 0; y < d.Height; ++y) {  // stored bottom-up
      const auto* p = reinterpret_cast<const uint32_t*>(static_cast<const uint8_t*>(lock.pBits) + (d.Height - 1 - y) * lock.Pitch);
      uint8_t* o = rgb->data() + y * d.Width * 3;
      for (UINT x = 0; x < d.Width; ++x, o += 3) {
        if (d.Format == D3DFMT_A2R10G10B10) {
          for (int c = 0; c < 3; ++c) o[c] = static_cast<uint8_t>(((p[x] >> (20 - 10 * c)) & 1023) * 255.0 / 1023.0 + 0.5);
        } else {
          for (int c = 0; c < 3; ++c) o[c] = static_cast<uint8_t>(p[x] >> (16 - 8 * c));
        }
      }
    }
    dst->UnlockRect();
  }
  if (dst) dst->Release();
  src->Release();
  return SUCCEEDED(hr);
}

HWND g_window = nullptr;
D3DPRESENT_PARAMETERS g_pp{};

bool MakeDevice() {
  IDirect3D9* d3d = Direct3DCreate9(D3D_SDK_VERSION);
  g_window = CreateWindowW(L"STATIC", L"movie_player_test", WS_POPUP, 0, 0, 1280, 720, nullptr, nullptr, nullptr, nullptr);
  g_pp.Windowed = TRUE;
  g_pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
  g_pp.BackBufferFormat = D3DFMT_X8R8G8B8;
  g_pp.BackBufferWidth = 1280;
  g_pp.BackBufferHeight = 720;
  g_pp.hDeviceWindow = g_window;
  g_pp.PresentationInterval = D3DPRESENT_INTERVAL_IMMEDIATE;
  return d3d && SUCCEEDED(d3d->CreateDevice(0, D3DDEVTYPE_HAL, g_window,
                                            D3DCREATE_HARDWARE_VERTEXPROCESSING | D3DCREATE_MULTITHREADED, &g_pp, &g_dev));
}

void PlayOnce(const Args& a) {
  GameMoviePlayer p{};
  p.state = 4;
  std::string why;
  OpenOptions options;
  options.only_mode = a.mode;
  if (a.sync) options.audio_tap = &Tap;
  const int mb0 = UsedMb();
  const double t_open = Seconds();
  const bool ok = OpenMp4(&p, a.clip.c_str(), 59.94f, &Device, &why, options);
  std::printf("open: %s in %.0f ms\n", ok ? "ok" : why.c_str(), (Seconds() - t_open) * 1e3);
  CHECK(ok != a.expect_fail, "open result");
  if (!ok) {
    CHECK(p.state == 4 && !p.graph && !p.event, "a failed open changed the player");
    return;
  }
  SetVolumeOf(&p, -10000);
  Slot(p.control, 0x1C);  // Run
  p.state = 2;

  auto* renderer = static_cast<uint8_t*>(p.renderer);
  auto* game_texture = *reinterpret_cast<uint8_t**>(renderer + 0x160);
  const double t0 = Seconds();
  double next = t0, worst_draw = 0, sum_draw = 0, worst_drift = 0, stalled_until = 0;
  bool reset_done = false, stall_done = false, was_white = false, skipped = false;
  int frames = 0, draws = 0, peak = 0;
  std::vector<double> flashes;
  while (p.state != 0 && Seconds() - t0 < 120) {
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) DispatchMessageW(&msg);
    const double t = Seconds() - t0;
    PollEvents(&p);  // update
    if (a.skip >= 0 && t >= a.skip && p.state == 2) {  // FUN_0060faf0 after the fade
      Slot(p.control, 0x24);
      p.state = 0;
      skipped = true;
      const int64_t at = PositionOf(&p);
      Sleep(50);
      CHECK(PositionOf(&p) == at, "the clock runs after Stop");
      break;
    }
    if (a.reset >= 0 && !reset_done && t >= a.reset) {
      reset_done = true;
      OnBeforeReset();
      const HRESULT hr = g_dev->Reset(&g_pp);
      CHECK(hr == D3D_OK, "Reset %08lX: a movie resource is still alive", static_cast<unsigned long>(hr));
    }
    if (a.stall >= 0 && !stall_done && t >= a.stall) stall_done = true, stalled_until = t + 2;
    if (t >= stalled_until) {  // draw (FUN_00623320)
      PollEvents(&p);
      if (p.state == 2) {
        g_dev->BeginScene();
        const double d0 = Seconds();
        const QuadState q = PrepareQuad(g_dev);
        const double d = Seconds() - d0;
        g_dev->EndScene();
        ++draws;
        sum_draw += d;
        worst_draw = (std::max)(worst_draw, d);
        CHECK(q != QuadState::kStock, "no movie");
        auto* tex = *reinterpret_cast<IDirect3DTexture9**>(game_texture + 8);
        if (q == QuadState::kReady && a.sync) {
          const bool white = IsBright(tex);
          if (white && !was_white) flashes.push_back(PositionOf(&p) / 1e7);
          was_white = white;
        }
        if (q == QuadState::kReady && frames == a.dump_frame) {
          std::vector<uint8_t> rgb;
          int w = 0, h = 0;
          CHECK(ReadPicture(tex, &rgb, &w, &h), "readback");
          if (FILE* f = std::fopen(a.dump_file.c_str(), "wb")) std::fwrite(rgb.data(), 1, rgb.size(), f), std::fclose(f);
        }
        ++frames;
      }
      g_dev->Present(nullptr, nullptr, nullptr, nullptr);
    }
    if (t > 1) worst_drift = (std::max)(worst_drift, std::fabs(PositionOf(&p) / 1e7 - (Seconds() - t0)));
    peak = (std::max)(peak, UsedMb());
    next += 1 / 60.0;
    const double wait = next - Seconds();
    if (wait > 0) Sleep(static_cast<DWORD>(wait * 1000));
    else next = Seconds();
  }
  const double played = Seconds() - t0;
  CHECK(p.state == 0, "the movie did not end");
  const double c0 = Seconds();
  ClosePlayer(&p);
  std::printf("played %.2f s%s; %d draws, picture update avg %.2f ms, worst %.2f ms; clock against real time within %.0f ms;"
              " close %.0f ms; address space %d -> peak %d -> %d MB\n",
              played, skipped ? " (skipped)" : "", draws, sum_draw / (std::max)(draws, 1) * 1e3, worst_draw * 1e3,
              worst_drift * 1e3, (Seconds() - c0) * 1e3, mb0, peak, UsedMb());
  CHECK(PrepareQuad(g_dev) == QuadState::kStock, "still current after the close");
  if (a.sync) {
    std::lock_guard lock(g_tone.mutex);
    for (size_t i = 0; i < (std::min)(flashes.size(), g_tone.starts.size()); ++i)
      std::printf("flash seen at %.3f s, tone at %.3f s: %+.0f ms\n", flashes[i], g_tone.starts[i], (flashes[i] - g_tone.starts[i]) * 1e3);
    CHECK(!flashes.empty() && flashes.size() == g_tone.starts.size(), "%zu flashes, %zu tones", flashes.size(), g_tone.starts.size());
  }
}

}  // namespace

int wmain(int argc, wchar_t** argv) {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  if (argc < 2) {
    TestClock();
    TestMatrix();
    TestEdits();
    std::printf(g_failures ? "%d failure(s)\n" : "ok\n", g_failures);
    return g_failures != 0;
  }
  Args a;
  a.clip = argv[1];
  for (int i = 2; i < argc; ++i) {
    const std::wstring o = argv[i];
    auto number = [&] { return i + 1 < argc ? _wtof(argv[++i]) : 0.0; };
    if (o == L"--mode") a.mode = static_cast<int>(number());
    else if (o == L"--loops") a.loops = static_cast<int>(number());
    else if (o == L"--skip") a.skip = number();
    else if (o == L"--stall") a.stall = number();
    else if (o == L"--reset") a.reset = number();
    else if (o == L"--free") a.free_mb = static_cast<int>(number());
    else if (o == L"--sync") a.sync = true;
    else if (o == L"--expect-fail") a.expect_fail = true;
    else if (o == L"--dump" && i + 2 < argc) {
      a.dump_frame = static_cast<int>(number());
      for (const wchar_t* c = argv[++i]; *c; ++c) a.dump_file += static_cast<char>(*c);
    } else {
      std::printf("unknown option %ls\n", o.c_str());
      return 2;
    }
  }
  CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);  // the game's main thread is an STA
  if (!MakeDevice()) return std::printf("no Direct3D 9 device\n"), 2;
  if (a.free_mb) {
    MEMORYSTATUSEX m{sizeof(m)};
    while (GlobalMemoryStatusEx(&m), (m.ullAvailVirtual >> 20) > static_cast<ULONGLONG>(a.free_mb) &&
                                         VirtualAlloc(nullptr, 16 << 20, MEM_RESERVE, PAGE_NOACCESS)) {
    }
  }
  for (int i = 0; i < a.loops; ++i) PlayOnce(a);
  std::printf(g_failures ? "%d failure(s)\n" : "ok\n", g_failures);
  return g_failures != 0;
}
