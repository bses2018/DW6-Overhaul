// Frame-time diagnostic, docs/re/framerate.md section 8.
//
// A frame is the interval between two calls of our IDirect3DDevice9::Present
// hook (one per game loop; the HDR add-on's own D3D11 present happens inside
// that call and is not counted separately). Per frame: its length, the screen
// it ended on, and the time the instrumented hooks spent on the render thread.
// Every 10 s one block of lines goes to the log; the samples live in a fixed
// array, so nothing is allocated per frame.
//
// Screens come from the battle scene's sub-state ([[0x75C408]+0x30]+0x10,
// controls.cpp) and, in sub-states 1-2, the camp menu mode [[0x75C5EC]+0xC]:
// 0 preparation, 1/2 pause (docs/re/pause_map.md; mode 0 = preparation is
// [inferred] from the menu item lists, the raw values are logged too).
#include "core/pacing.h"

#include <windows.h>
#include <intrin.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>

#include "core/config.h"
#include "core/log.h"
#include "game/game.h"
#include "gfx/d3d9_hooks.h"

namespace dw6::pacing {
namespace {

constexpr int64_t kWindowSeconds = 10;
constexpr int kMaxSamples = 8192;    // 10 s at up to ~800 fps
constexpr int kMaxHitchLines = 20;   // frame_stats=2: per window
constexpr float kHitchMs = 2.5f;     // frame_stats=2: a frame this much longer than the screen's median
constexpr int kMaxDepth = 16;        // nested scopes

uint32_t g_level = 0;
int64_t g_freq = 1;
std::atomic<DWORD> g_render_tid{0};

const char* const kCostNames[kCostCount] = {
    "Present",   "game limiter", "tex read",   "tex upload", "post_aa alloc", "log",   "loose read", "overhaul hook",
    "file read", "file open/seek", "tex hash", "d3d create", "d3d lock",      "sleep", "wait",       "fps_limit wait",
    "gpu sync wait"};
const char* const kPhaseNames[kPhaseCount] = {"present", "pump", "render", "update", "limiter"};

// Costs present in every frame: always printed for a frame, left out of the window totals.
bool EveryFrame(int k) { return k == kPresent || k == kLimiter || k == kHookWork; }

enum Screen : uint8_t { kBattle, kPrep, kPause, kBattleMenu, kBattleOther, kOutside, kScreenCount };
const char* const kScreenNames[kScreenCount] = {"battle",      "prep",       "pause",
                                                "battle menu", "battle (other screen)", "outside the battle scene"};

struct Costs {
  int64_t t[kCostCount];
  uint32_t n[kCostCount];
};

// What one frame did besides the timed calls.
struct Work {
  int64_t phase[kPhaseCount];
  uint64_t cycles[kPhaseCount];  // QueryThreadCycleTime of the render thread, per phase
  uint32_t draws;
  uint64_t prims;
};

struct Sample {
  float ms;
  float busy;    // ms minus the waits (Present, the game limiter, fps_limit)
  float update;  // main-loop frames
  float render;
  float shown;   // from the previous Present's return to this one's
  uint8_t screen;
  uint8_t main;  // the frame ran the main loop
};

struct ScreenStats {
  uint32_t frames, loops, ticks, catchup, max_ticks;
  uint32_t reset_frames;  // battle: frames with the main loop's accumulator reset (FRAME SKIP or flags & 0x3E0)
  uint32_t late;          // main-loop frames busy for longer than the budget (see Budget)
  int64_t cost[kCostCount];
  uint64_t cycles[kPhaseCount], draws, prims;
  uint32_t max_draws;
  int last_sub, last_mode;
};

struct Worst {
  float ms;
  uint8_t screen;
  int64_t at;
  uint32_t loops, ticks;
  Costs costs;
  Work work;
};

// Render thread only.
Costs g_cur{};
Work g_work{};
int g_depth = 0;
int64_t g_child[kMaxDepth]{};
int g_phase = kPhPresent;
int64_t g_phase_t0 = 0;
int64_t g_done_prev = 0, g_shown = 0;
uint64_t g_cycles_prev = 0;
double g_cycles_per_ms = 0;
uint64_t g_tsc0 = 0;
int64_t g_qpc0 = 0;
uint32_t g_cur_loops = 0, g_cur_ticks = 0, g_cur_max_ticks = 0;
Sample g_samples[kMaxSamples];
float g_scratch[kMaxSamples];
int g_nsamples = 0;
ScreenStats g_screens[kScreenCount]{};
Costs g_window{};
Worst g_worst{};
float g_median[kScreenCount]{};
int g_hitch_lines = 0;
uint32_t g_presents = 0;
bool g_rtss_found = false;
double g_rtss_fps = 0;
uint32_t g_presents_seen = 0;
DWORD g_rtss_check_at = 0;
bool g_limiter_logged = false;
int64_t g_window_start = 0, g_prev = 0;

// GPU and display side (framerate.md 10). Render thread only; one window's samples.
struct Series {
  float v[kMaxSamples];
  int n;
  void Add(float x) {
    if (n < kMaxSamples) v[n++] = x;
  }
};
Series g_gpu_interval{}, g_gpu_post{}, g_gpu_lag{}, g_gpu_wait{}, g_disp_interval{};
uint32_t g_gpu_miss = 0, g_gpu_handoffs = 0, g_gpu_pending_copy = 0, g_gpu_after = 0, g_gpu_pending_after = 0,
         g_gpu_timeouts = 0;
bool g_lag_have_ref = false, g_lag_have_min = false;
double g_lag_ref = 0;    // the first raw lag: the samples are stored relative to it (float precision)
float g_lag_min = 0;     // the session's smallest lag: taken as "the GPU reached the marker at once"
struct DisplayRead {
  uint32_t present, refresh, sync_refresh;
  int64_t sync_qpc;
};
DisplayRead g_disp_prev{}, g_disp_first{};
bool g_disp_have_prev = false, g_disp_have_first = false, g_disp_absent_said = false;
uint32_t g_disp_reads = 0, g_disp_fail = 0, g_disp_same = 0, g_disp_multi = 0, g_disp_hist[4] = {};

// Camera 0 of the battle (framerate.md 4): [0x75C414] + 0x38, eye at +4, look-at target at +0x14.
// Per tick: how far each moved, and how much that step differs from the step before.
constexpr uintptr_t kCameraBasePtr = 0x0075C414;
constexpr float kCutUnits = 300.f;  // a step this long is a camera cut, not motion
constexpr float kMovingUnits = 0.5f;
Series g_m_eye_speed{}, g_m_eye_dv{}, g_m_eye_dvy{}, g_m_tgt_speed{}, g_m_tgt_dv{}, g_m_tgt_dvy{};
struct CamState {
  float eye[3], tgt[3];      // last tick
  float d_eye[3], d_tgt[3];  // last step
  float speed[2];            // eye speed of the last two steps
  int have;                  // 0 nothing, 1 a position, 2 a step, 3 two steps
};
CamState g_cam{};
uint32_t g_m_frames = 0, g_m_moving = 0, g_m_stalls = 0, g_m_cuts = 0;

// Any thread.
std::atomic<int64_t> g_other_t[kCostCount]{};
std::atomic<uint32_t> g_other_n[kCostCount]{};
std::atomic<uint32_t> g_other_limiter{0};

// framerate.md 1.2: the main loop discards the tick accumulator (no catch-up,
// the game slows down instead) when options +0xD8 (FRAME SKIP) is nonzero or
// the battle flags [[0x75C4DC]] have any of 0x3E0.
constexpr uintptr_t kOptFrameSkip = game::addr::OptionsSingleton + 0xD8;
constexpr uintptr_t kBattleFlagsObj = 0x0075C4DC;

bool AccumulatorReset() {
  if (*reinterpret_cast<const volatile int*>(kOptFrameSkip) != 0) return true;
  const uintptr_t flags = *reinterpret_cast<const volatile uintptr_t*>(kBattleFlagsObj);
  return flags && (*reinterpret_cast<const volatile uint32_t*>(flags) & 0x3E0) != 0;
}

double Ms(int64_t ticks) { return 1000.0 * static_cast<double>(ticks) / static_cast<double>(g_freq); }

uint8_t Classify(int* sub_out, int* mode_out) {
  int mode = -1;
  const int sub = game::BattleScreenState(&mode);
  *sub_out = sub;
  *mode_out = mode;
  if (sub < 0) return kOutside;
  if (sub == 0) return kBattle;
  if (sub == 1 || sub == 2) return mode == 0 ? kPrep : (mode == 1 || mode == 2) ? kPause : kBattleMenu;
  return kBattleOther;
}

// "Present 2.10, overhaul hook 0.30, game limiter 5.30, file read 30.10 (2), ...;
// rest 7.90". With frame_ms < 0 (window totals): only the occasional costs that
// occurred.
std::string FormatCosts(const Costs& c, double frame_ms) {
  std::string out;
  char buf[96];
  double known = 0;
  for (int k = 0; k < kCostCount; ++k) {
    const double ms = Ms(c.t[k]);
    known += ms;
    const bool per_frame = EveryFrame(k);
    if (per_frame ? frame_ms < 0 : c.n[k] == 0) continue;
    if (per_frame)
      std::snprintf(buf, sizeof(buf), "%s%s %.2f", out.empty() ? "" : ", ", kCostNames[k], ms);
    else
      std::snprintf(buf, sizeof(buf), "%s%s %.2f (%u)", out.empty() ? "" : ", ", kCostNames[k], ms, c.n[k]);
    out += buf;
  }
  if (frame_ms >= 0) {
    std::snprintf(buf, sizeof(buf), "; rest %.2f (game code, not timed)", frame_ms - known);
    out += buf;
  }
  return out;
}

double CpuMs(uint64_t cycles) { return g_cycles_per_ms > 0 ? static_cast<double>(cycles) / g_cycles_per_ms : 0.0; }

uint64_t Total(const uint64_t* cycles) {
  uint64_t sum = 0;
  for (int p = 0; p < kPhaseCount; ++p) sum += cycles[p];
  return sum;
}

// "phases, ms (of which on CPU): present 9.90 (0.6), pump 0.10 (0.1), render
// 4.20 (4.1), update 93.10 (30.2), limiter 0.00 (0.0); 2100 draws, 1.90 M
// triangles". The phases are the main loop's (framerate.md 9.2); a frame of
// another loop has only its total CPU time.
std::string FormatWork(const Work& w, uint32_t loops) {
  std::string out;
  char buf[96];
  if (loops) {
    out = "phases, ms (of which on CPU):";
    for (int p = 0; p < kPhaseCount; ++p) {
      std::snprintf(buf, sizeof(buf), "%s %s %.2f (%.1f)", p ? "," : "", kPhaseNames[p], Ms(w.phase[p]),
                    CpuMs(w.cycles[p]));
      out += buf;
    }
  } else {
    std::snprintf(buf, sizeof(buf), "on CPU %.1f ms", CpuMs(Total(w.cycles)));
    out = buf;
  }
  std::snprintf(buf, sizeof(buf), "; %u draws, %.2f M triangles", w.draws, static_cast<double>(w.prims) / 1e6);
  out += buf;
  return out;
}

// The time a frame may be busy before its image is late: with an RTSS limit
// that counts both presents of an HDR frame, the interval RTSS puts between
// two presents (framerate.md 9.1); else one 60 Hz tick.
double BudgetMs() {
  const int presents = gfx::PresentsPerFrame();
  if (g_rtss_fps > 0 && presents == 2 && g_rtss_fps / presents < 60.5) return 1000.0 / g_rtss_fps;
  return 1000.0 / 60.0;
}

// RivaTuner Statistics Server limits every present it sees. With the HDR
// add-on a game frame is two presents (the D3D11 swap chain inside the d3d9
// Present, then the d3d9 one), so a global 117 fps cap holds the game at 58.4
// fps. The logs of 2026-12-20 show the game clock then runs 2.6 % slow (one
// tick per frame, no catch-up; framerate.md 8.1). Read-only: the profiles are
// INI files. False while RTSS is not (yet) in the process.
bool CheckRtss(bool say_absent) {
  HMODULE m = GetModuleHandleW(L"RTSSHooks.dll");
  if (!m) {
    if (say_absent) LOG("pacing: RivaTuner Statistics Server is not hooked into the game (checked again later)");
    return false;
  }
  wchar_t path[MAX_PATH] = L"";
  GetModuleFileNameW(m, path, MAX_PATH);
  std::wstring dir = path;
  const size_t slash = dir.find_last_of(L"\\/");
  dir = slash == std::wstring::npos ? L"" : dir.substr(0, slash + 1);
  wchar_t exe_path[MAX_PATH] = L"";
  GetModuleFileNameW(nullptr, exe_path, MAX_PATH);
  std::wstring exe = exe_path;
  const size_t exe_slash = exe.find_last_of(L"\\/");
  if (exe_slash != std::wstring::npos) exe = exe.substr(exe_slash + 1);

  const std::wstring global = dir + L"Profiles\\Global";
  const std::wstring app = dir + L"Profiles\\" + exe + L".cfg";
  const bool have_global = GetFileAttributesW(global.c_str()) != INVALID_FILE_ATTRIBUTES;
  const bool have_app = GetFileAttributesW(app.c_str()) != INVALID_FILE_ATTRIBUTES;
  int limit = have_global ? static_cast<int>(GetPrivateProfileIntW(L"Framerate", L"Limit", 0, global.c_str())) : 0;
  int den = have_global ? static_cast<int>(GetPrivateProfileIntW(L"Framerate", L"LimitDenominator", 1, global.c_str()))
                        : 1;
  if (have_app) {
    limit = static_cast<int>(GetPrivateProfileIntW(L"Framerate", L"Limit", limit, app.c_str()));
    den = static_cast<int>(GetPrivateProfileIntW(L"Framerate", L"LimitDenominator", den, app.c_str()));
  }
  if (den <= 0) den = 1;
  const double fps = static_cast<double>(limit) / den;
  const int presents = gfx::PresentsPerFrame();
  g_rtss_fps = fps;
  LOG("pacing: RTSS hooked (%ls); frame limit %.2f fps from the %s profile; %d present(s) per game frame%s", path, fps,
      have_app ? "game's own" : have_global ? "Global" : "(no)", presents,
      presents == 2 ? " (HDR add-on: D3D11 + d3d9)" : "");
  if (fps <= 0) return true;
  const double game_fps = fps / presents;
  if (game_fps < 60.5)
    LOG("pacing: WARNING: RTSS holds the game at %.2f fps (%.2f / %d presents), under its 60 Hz tick rate (the game "
        "then runs %.1f %% slow, or catches up with 2-tick frames). Afterburner shows %.0f fps. Fix: in RTSS add a "
        "profile for %ls with Framerate limit 0 (README, \"Frame rate with HDR and RivaTuner\").",
        game_fps, fps, presents, game_fps < 60.0 ? 100.0 * (1.0 - game_fps / 60.0) : 0.0, fps, exe.c_str());
  return true;
}

// A Present of a second or more: Windows or the driver holds the picture back (seen once: twice 3.00 s, framerate.md 12).
// Written at every frame_stats level, with the window that has the focus, so that the next one tells more.
void LogStuckPresent(float ms) {
  const HWND front = GetForegroundWindow();
  DWORD pid = 0;
  wchar_t cls[64] = L"";
  if (front != nullptr) {
    GetWindowThreadProcessId(front, &pid);
    GetClassNameW(front, cls, 64);
  }
  LOG("pacing: Present held the game for %.0f ms; the focus is on %s (class %ls)", ms,
      front == nullptr ? "no window" : pid == GetCurrentProcessId() ? "the game" : "another program", cls);
}

void LogHitch(float ms, uint8_t screen) {
  LOG("pacing: hitch %.2f ms (%s, median %.2f): loops %u, ticks %u; %s; timed: %s", ms, kScreenNames[screen],
      g_median[screen], g_cur_loops, g_cur_ticks, FormatWork(g_work, g_cur_loops).c_str(),
      FormatCosts(g_cur, ms).c_str());
}

// Percentiles of one Sample field over the window's frames of a screen.
struct Dist {
  int n;
  float p50, p95, p99, max;
};
Dist Collect(int screen, float Sample::*field, bool main_only) {
  int n = 0;
  for (int i = 0; i < g_nsamples; ++i)
    if (g_samples[i].screen == screen && (!main_only || g_samples[i].main)) g_scratch[n++] = g_samples[i].*field;
  if (n == 0) return Dist{};
  std::sort(g_scratch, g_scratch + n);
  const auto pct = [&](int p) { return g_scratch[std::min(n - 1, n * p / 100)]; };
  return Dist{n, pct(50), pct(95), pct(99), g_scratch[n - 1]};
}

Dist Percentiles(Series& s) {
  if (s.n == 0) return Dist{};
  std::sort(s.v, s.v + s.n);
  const auto pct = [&](int p) { return s.v[std::min(s.n - 1, s.n * p / 100)]; };
  return Dist{s.n, pct(50), pct(95), pct(99), s.v[s.n - 1]};
}

bool ReadCamera(float* eye, float* tgt) {
  __try {
    const uintptr_t base = *reinterpret_cast<const volatile uintptr_t*>(kCameraBasePtr);
    if (!base) return false;
    const float* cam = reinterpret_cast<const float*>(base + 0x38);
    for (int i = 0; i < 3; ++i) {
      eye[i] = cam[1 + i];  // +0x04
      tgt[i] = cam[5 + i];  // +0x14
    }
    return true;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

float Len(const float* v) { return std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); }

// One battle frame of exactly one sim tick: the camera's step and its change from the last step.
// The y axis is up (item and camp positions in the log are (x, height, z)).
void SampleCamera(bool one_tick) {
  float eye[3], tgt[3];
  if (!one_tick || !ReadCamera(eye, tgt)) {
    g_cam.have = 0;
    return;
  }
  ++g_m_frames;
  if (g_cam.have >= 1) {
    float d_eye[3], d_tgt[3];
    for (int i = 0; i < 3; ++i) {
      d_eye[i] = eye[i] - g_cam.eye[i];
      d_tgt[i] = tgt[i] - g_cam.tgt[i];
    }
    const float speed = Len(d_eye), tgt_speed = Len(d_tgt);
    if (!(speed < kCutUnits) || !(tgt_speed < kCutUnits)) {  // also catches NaN
      ++g_m_cuts;
      g_cam.have = 0;
    } else {
      if (g_cam.have >= 2) {
        float dv[3], tdv[3];
        for (int i = 0; i < 3; ++i) {
          dv[i] = d_eye[i] - g_cam.d_eye[i];
          tdv[i] = d_tgt[i] - g_cam.d_tgt[i];
        }
        if (speed > kMovingUnits || g_cam.speed[1] > kMovingUnits) {
          ++g_m_moving;
          g_m_eye_speed.Add(speed);
          g_m_eye_dv.Add(Len(dv));
          g_m_eye_dvy.Add(std::fabs(dv[1]));
          g_m_tgt_speed.Add(tgt_speed);
          g_m_tgt_dv.Add(Len(tdv));
          g_m_tgt_dvy.Add(std::fabs(tdv[1]));
        }
        // A tick in which the camera (nearly) stood still between two ticks in which it moved.
        if (g_cam.have >= 3) {
          const float around = std::min(g_cam.speed[0], speed);
          if (around > 2.f * kMovingUnits && g_cam.speed[1] < 0.2f * around) ++g_m_stalls;
        }
      }
      for (int i = 0; i < 3; ++i) {
        g_cam.d_eye[i] = d_eye[i];
        g_cam.d_tgt[i] = d_tgt[i];
      }
      g_cam.speed[0] = g_cam.speed[1];
      g_cam.speed[1] = speed;
      g_cam.have = std::min(g_cam.have + 1, 3);
    }
  }
  if (g_cam.have == 0) g_cam.have = 1;
  for (int i = 0; i < 3; ++i) {
    g_cam.eye[i] = eye[i];
    g_cam.tgt[i] = tgt[i];
  }
}

// The window's GPU, display and camera lines (framerate.md 10.2).
void ReportGpuDisplayMotion(double secs) {
  // GPU.
  const uint32_t gpu_frames = static_cast<uint32_t>(g_gpu_interval.n);
  if (g_gpu_lag.n > 0) {
    float wmin = g_gpu_lag.v[0];
    for (int i = 1; i < g_gpu_lag.n; ++i) wmin = std::min(wmin, g_gpu_lag.v[i]);
    if (!g_lag_have_min || wmin < g_lag_min) g_lag_min = wmin;
    g_lag_have_min = true;
    for (int i = 0; i < g_gpu_lag.n; ++i) g_gpu_lag.v[i] -= g_lag_min;
  }
  const Dist gi = Percentiles(g_gpu_interval), gl = Percentiles(g_gpu_lag), gp = Percentiles(g_gpu_post);
  if (gl.n > 0)
    LOG("pacing:   gpu: frame end reached every p50 %.2f p95 %.2f p99 %.2f max %.2f ms (GPU clock, %u frames); "
        "that is p50 %.2f p95 %.2f p99 %.2f max %.2f ms after the CPU issued it (over the session's fastest frame; "
        "this window's fastest %.2f); overhaul hook on the GPU p50 %.2f p99 %.2f max %.2f ms; %u frames not read back",
        gi.p50, gi.p95, gi.p99, gi.max, gpu_frames, gl.p50, gl.p95, gl.p99, gl.max, g_gpu_lag.v[0], gp.p50, gp.p99,
        gp.max, g_gpu_miss);
  else
    LOG("pacing:   gpu: no timestamps this window (%u frames not read back; see the \"d3d9: gpu timing\" line)",
        g_gpu_miss);
  if (g_gpu_handoffs || g_gpu_after) {
    const Dist w = Percentiles(g_gpu_wait);
    char wait[160] = "no wait (hdr_sync_handoff=0)";
    if (w.n > 0)
      std::snprintf(wait, sizeof(wait), "waited p50 %.2f p95 %.2f p99 %.2f max %.2f ms in %d frames, %u timeouts", w.p50,
                    w.p95, w.p99, w.max, w.n, g_gpu_timeouts);
    LOG("pacing:   gpu handoff: the D3D9 frame was not finished at the D3D11 copy in %u of %u frames, and still not "
        "after Present returned in %u of %u; %s",
        g_gpu_pending_copy, g_gpu_handoffs, g_gpu_pending_after, g_gpu_after, wait);
  }
  // Display.
  if (g_disp_reads > 0) {
    const Dist di = Percentiles(g_disp_interval);
    double refresh_rate = 0;
    if (g_disp_have_first && g_disp_have_prev && g_disp_prev.sync_qpc > g_disp_first.sync_qpc)
      refresh_rate = static_cast<double>(g_disp_prev.sync_refresh - g_disp_first.sync_refresh) /
                     (static_cast<double>(g_disp_prev.sync_qpc - g_disp_first.sync_qpc) / static_cast<double>(g_freq));
    LOG("pacing:   display (DXGI statistics, HDR swap chain): %u reads, %u failed; presents counted +%u, refreshes "
        "+%u (%.1f/s by SyncQPCTime); refreshes per counted present: 0 x%u, 1 x%u, 2 x%u, 3+ x%u; reads with no "
        "new present %u, with several %u; refresh time of a new present moved by p50 %.2f p95 %.2f p99 %.2f max "
        "%.2f ms (%d samples)",
        g_disp_reads, g_disp_fail,
        g_disp_have_first && g_disp_have_prev ? g_disp_prev.present - g_disp_first.present : 0,
        g_disp_have_first && g_disp_have_prev ? g_disp_prev.sync_refresh - g_disp_first.sync_refresh : 0, refresh_rate,
        g_disp_hist[0], g_disp_hist[1], g_disp_hist[2], g_disp_hist[3], g_disp_same, g_disp_multi, di.p50, di.p95,
        di.p99, di.max, di.n);
  } else if (!g_disp_absent_said && gfx::HdrAddonInstalled() && secs > 0) {
    g_disp_absent_said = true;
    LOG("pacing:   display: no DXGI statistics (the HDR add-on does not send its swap chain: an add-on older than "
        "this build, or it is not presenting); said once");
  }
  // Camera.
  if (g_m_frames > 0) {
    const Dist es = Percentiles(g_m_eye_speed), ed = Percentiles(g_m_eye_dv), ey = Percentiles(g_m_eye_dvy);
    const Dist ts = Percentiles(g_m_tgt_speed), td = Percentiles(g_m_tgt_dv), ty = Percentiles(g_m_tgt_dvy);
    LOG("pacing:   battle motion (camera 0, map units per tick): moving in %u of %u one-tick frames; eye step p50 "
        "%.2f p99 %.2f, its change from the step before p50 %.2f p95 %.2f p99 %.2f max %.2f (vertical p50 %.2f p95 "
        "%.2f p99 %.2f max %.2f); target step p50 %.2f p99 %.2f, change p50 %.2f p95 %.2f p99 %.2f max %.2f "
        "(vertical p50 %.2f p95 %.2f p99 %.2f max %.2f); %u stalled ticks, %u cuts",
        g_m_moving, g_m_frames, es.p50, es.p99, ed.p50, ed.p95, ed.p99, ed.max, ey.p50, ey.p95, ey.p99, ey.max, ts.p50,
        ts.p99, td.p50, td.p95, td.p99, td.max, ty.p50, ty.p95, ty.p99, ty.max, g_m_stalls, g_m_cuts);
  } else if (g_screens[kBattle].frames > 0) {
    LOG("pacing:   battle motion: n/a (%u battle frames, none with exactly one sim tick and a readable camera at "
        "[0x75C414]; %u cuts)",
        g_screens[kBattle].frames, g_m_cuts);
  }
  g_gpu_interval.n = g_gpu_post.n = g_gpu_lag.n = g_gpu_wait.n = g_disp_interval.n = 0;
  g_gpu_miss = g_gpu_handoffs = g_gpu_pending_copy = g_gpu_after = g_gpu_pending_after = g_gpu_timeouts = 0;
  g_disp_reads = g_disp_fail = g_disp_same = g_disp_multi = 0;
  for (auto& h : g_disp_hist) h = 0;
  g_disp_have_first = false;
  g_m_eye_speed.n = g_m_eye_dv.n = g_m_eye_dvy.n = g_m_tgt_speed.n = g_m_tgt_dv.n = g_m_tgt_dvy.n = 0;
  g_m_frames = g_m_moving = g_m_stalls = g_m_cuts = 0;
}

// How the game's limiter waits (framerate.md 9.4): once, at the first window
// with main-loop frames. FUN_00612290 polls with Sleep(0) unless [[0x75C3E8]+0x18]
// is set, and then Sleep(1) when the processor count [0x74CC88] is under 2.
void LogLimiterMode() {
  g_limiter_logged = true;
  __try {
    const uintptr_t obj = *reinterpret_cast<const volatile uintptr_t*>(0x0075C3E8);
    const int flag = obj ? *reinterpret_cast<const volatile int*>(obj + 0x18) : 0;
    const int procs = *reinterpret_cast<const volatile int*>(0x0074CC88);
    DWORD_PTR proc_mask = 0, sys_mask = 0;
    GetProcessAffinityMask(GetCurrentProcess(), &proc_mask, &sys_mask);
    const DWORD_PTR thread_mask = SetThreadAffinityMask(GetCurrentThread(), proc_mask);  // returns the old mask
    if (thread_mask) SetThreadAffinityMask(GetCurrentThread(), thread_mask);
    LOG("pacing: game limiter waits with %s ([[0x75C3E8]+0x18] = %d, processors %d); main thread affinity mask %#lx "
        "of %#lx, priority %d",
        flag == 0 ? "Sleep(0) polling" : procs < 2 ? "Sleep(1) steps" : "Sleep(remaining seconds) polling", flag, procs,
        static_cast<unsigned long>(thread_mask), static_cast<unsigned long>(proc_mask),
        GetThreadPriority(GetCurrentThread()));
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    LOG("pacing: game limiter state not readable");
  }
}

constexpr int kMaxExtraReports = 4;
std::atomic<ExtraReport> g_extra_report[kMaxExtraReports] = {};

void Report(int64_t now) {
  const double secs = static_cast<double>(now - g_window_start) / static_cast<double>(g_freq);
  uint32_t loops = 0;
  for (const auto& s : g_screens) loops += s.loops;
  if (loops && !g_limiter_logged) LogLimiterMode();
  LOG("pacing: %.1f s: %u presents (%.1f/s), %u main-loop iterations, %u limiter calls from other loops", secs,
      g_presents, g_presents / secs, loops, g_other_limiter.exchange(0));
  const double budget = BudgetMs();
  for (int sc = 0; sc < kScreenCount; ++sc) {
    ScreenStats& s = g_screens[sc];
    if (s.frames == 0) continue;
    const Dist f = Collect(sc, &Sample::ms, false);
    if (f.n == 0) continue;
    g_median[sc] = f.p50;
    int over = 0;
    for (int i = 0; i < f.n; ++i) over += g_scratch[i] > 2.f * f.p50;
    char ticks[256] = "";
    if (sc == kBattle)
      std::snprintf(ticks, sizeof(ticks),
                    "; sim ticks %u in %u loops, %u catch-up loops (most ticks in one: %u), %u frames without "
                    "catch-up (FRAME SKIP %d)",
                    s.ticks, s.loops, s.catchup, s.max_ticks, s.reset_frames,
                    *reinterpret_cast<const volatile int*>(kOptFrameSkip));
    else
      std::snprintf(ticks, sizeof(ticks), "; %u loops (sub-state %d, menu mode %d)", s.loops, s.last_sub, s.last_mode);
    LOG("pacing:   %s: %u frames, ms p50 %.2f p95 %.2f p99 %.2f max %.2f, %d over 2x median%s; per frame Present "
        "%.2f ms, game limiter %.2f ms",
        kScreenNames[sc], s.frames, f.p50, f.p95, f.p99, f.max, over, ticks, Ms(s.cost[kPresent]) / s.frames,
        Ms(s.cost[kLimiter]) / s.frames);
    // The main loop's work (framerate.md 9.2), for the screens it draws.
    const Dist busy = Collect(sc, &Sample::busy, true);
    if (busy.n == 0) continue;
    const Dist upd = Collect(sc, &Sample::update, true);
    const Dist rnd = Collect(sc, &Sample::render, true);
    const Dist shown = Collect(sc, &Sample::shown, true);
    LOG("pacing:   %s work: busy ms p50 %.2f p95 %.2f p99 %.2f max %.2f (frame minus Present and limiter waits), %u "
        "of %d frames over the %.2f ms budget; update p50 %.2f p99 %.2f max %.2f; render p50 %.2f p99 %.2f max "
        "%.2f; Present returned every p50 %.2f p99 %.2f max %.2f ms",
        kScreenNames[sc], busy.p50, busy.p95, busy.p99, busy.max, s.late, busy.n, budget, upd.p50, upd.p99, upd.max,
        rnd.p50, rnd.p99, rnd.max, shown.p50, shown.p99, shown.max);
    LOG("pacing:   %s load: main thread on CPU %.2f ms per frame (update %.2f, render %.2f, present %.2f, limiter "
        "%.2f); draw calls %.0f per frame (most %u), %.2f M triangles per frame; per frame overhaul hook %.2f ms, "
        "d3d lock %.2f ms, sleep %.2f ms",
        kScreenNames[sc], CpuMs(Total(s.cycles)) / s.frames, CpuMs(s.cycles[kPhUpdate]) / s.frames,
        CpuMs(s.cycles[kPhRender]) / s.frames, CpuMs(s.cycles[kPhPresent]) / s.frames,
        CpuMs(s.cycles[kPhLimiter]) / s.frames, static_cast<double>(s.draws) / s.frames, s.max_draws,
        static_cast<double>(s.prims) / s.frames / 1e6, Ms(s.cost[kHookWork]) / s.frames,
        Ms(s.cost[kD3dLock]) / s.frames, Ms(s.cost[kSleep]) / s.frames);
  }
  for (auto& slot : g_extra_report)
    if (ExtraReport extra = slot.load()) extra(secs);
  if (g_worst.ms > 0)
    LOG("pacing:   worst frame %.2f ms (%s, %.1f s before this line, %u loops, %u ticks): %s; timed: %s", g_worst.ms,
        kScreenNames[g_worst.screen], static_cast<double>(now - g_worst.at) / static_cast<double>(g_freq),
        g_worst.loops, g_worst.ticks, FormatWork(g_worst.work, g_worst.loops).c_str(),
        FormatCosts(g_worst.costs, g_worst.ms).c_str());
  // Window totals of the occasional costs, render thread and other threads.
  Costs other{}, render = g_window;
  bool any_other = false, any_render = false;
  for (int k = 0; k < kCostCount; ++k) {
    other.t[k] = g_other_t[k].exchange(0);
    other.n[k] = g_other_n[k].exchange(0);
    if (EveryFrame(k)) {
      render.n[k] = 0;
      continue;
    }
    any_other |= other.n[k] != 0;
    any_render |= render.n[k] != 0;
  }
  if (any_render || any_other)
    LOG("pacing:   totals: render thread [%s], other threads [%s]",
        any_render ? FormatCosts(render, -1.0).c_str() : "none", any_other ? FormatCosts(other, -1.0).c_str() : "none");
  ReportGpuDisplayMotion(secs);
  // Reset the window.
  g_nsamples = 0;
  g_presents = 0;
  g_hitch_lines = 0;
  g_window = Costs{};
  g_worst = Worst{};
  for (auto& s : g_screens) s = ScreenStats{};
  g_window_start = now;
}

// RTSS may inject after the first Present: look again every 10 s until it is
// found. Runs whatever frame_stats says (the menu shows the result).
void PollRtss() {
  if (g_rtss_found) return;
  // Not before the presents per frame are known (the add-on reports its own from the first frame on).
  if (g_presents_seen < 120) {
    ++g_presents_seen;
    return;
  }
  const DWORD t = GetTickCount();
  const bool first = g_rtss_check_at == 0;
  if (!first && static_cast<int32_t>(t - g_rtss_check_at) < 0) return;
  g_rtss_check_at = (t + 10000) | 1;
  g_rtss_found = CheckRtss(first);
}

}  // namespace

void Init() {
  const std::wstring ini = config::GameDir() + L"dw6overhaul.ini";
  g_level = GetPrivateProfileIntW(L"Debug", L"frame_stats", 1, ini.c_str());
  LARGE_INTEGER f;
  QueryPerformanceFrequency(&f);
  g_freq = f.QuadPart ? f.QuadPart : 1;
  g_tsc0 = __rdtsc();
  g_qpc0 = Now();
  LOG("pacing: frame_stats=%u ([Debug]; 0 off, 1 summary every %d s, 2 + a line per hitch)", g_level,
      static_cast<int>(kWindowSeconds));
}

uint32_t Level() { return g_level; }

int64_t Now() {
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  return t.QuadPart;
}

bool Enter() {
  if (!g_level || GetCurrentThreadId() != g_render_tid.load(std::memory_order_relaxed)) return false;
  if (++g_depth < kMaxDepth) g_child[g_depth] = 0;
  return true;
}

void Leave(Cost c, int64_t t0, bool render) {
  if (!g_level) return;
  const int64_t d = Now() - t0;
  if (render) {
    // Exclusive time: what the scopes opened inside this one took is theirs.
    const int64_t inner = g_depth > 0 && g_depth < kMaxDepth ? g_child[g_depth] : 0;
    if (g_depth > 0) --g_depth;
    if (g_depth > 0 && g_depth < kMaxDepth) g_child[g_depth] += d;
    g_cur.t[c] += d > inner ? d - inner : 0;
    ++g_cur.n[c];
  } else {
    g_other_t[c].fetch_add(d, std::memory_order_relaxed);
    g_other_n[c].fetch_add(1, std::memory_order_relaxed);
  }
}

bool Nested() {
  return g_level && GetCurrentThreadId() == g_render_tid.load(std::memory_order_relaxed) && g_depth > 0;
}

bool TopLevel() {
  return g_level && GetCurrentThreadId() == g_render_tid.load(std::memory_order_relaxed) && g_depth == 0;
}

void Mark(Phase p) {
  if (p == kPhLimiter) gfx::OnUpdateDone();  // [Display] hdr_sync_handoff=2: submit the frame's draws now
  if (!g_level) return;
  const int64_t now = Now();
  ULONG64 cycles = 0;
  QueryThreadCycleTime(GetCurrentThread(), &cycles);
  if (g_phase_t0) {
    g_work.phase[g_phase] += now - g_phase_t0;
    g_work.cycles[g_phase] += cycles - g_cycles_prev;
  }
  g_cycles_prev = cycles;
  g_phase = p;
  g_phase_t0 = now;
  if (p == kPhPump) {  // Present (and fps_limit) just returned
    g_shown = g_done_prev ? now - g_done_prev : 0;
    g_done_prev = now;
  }
}

void OnMainLoop(uint32_t ticks) {
  if (!g_level) return;
  ++g_cur_loops;
  g_cur_ticks += ticks;
  g_cur_max_ticks = std::max(g_cur_max_ticks, ticks);
}

void OnOtherLimiter() {
  if (g_level) g_other_limiter.fetch_add(1, std::memory_order_relaxed);
}

void OnDraw(uint32_t prims) {
  ++g_work.draws;
  g_work.prims += prims;
}

bool OnRenderThread() { return g_level && GetCurrentThreadId() == g_render_tid.load(std::memory_order_relaxed); }

void OnGpuTimes(double interval_ms, double post_ms, double lag_ms) {
  if (!OnRenderThread()) return;
  if (interval_ms >= 0 && interval_ms < 1000.0) g_gpu_interval.Add(static_cast<float>(interval_ms));
  if (post_ms >= 0 && post_ms < 1000.0) g_gpu_post.Add(static_cast<float>(post_ms));
  if (!g_lag_have_ref) {
    g_lag_have_ref = true;
    g_lag_ref = lag_ms;
  }
  g_gpu_lag.Add(static_cast<float>(lag_ms - g_lag_ref));
}

void OnGpuMiss() {
  if (OnRenderThread()) ++g_gpu_miss;
}

void OnGpuHandoff(bool pending, double wait_ms, bool timed_out) {
  if (!OnRenderThread()) return;
  ++g_gpu_handoffs;
  if (pending) ++g_gpu_pending_copy;
  if (wait_ms >= 0) g_gpu_wait.Add(static_cast<float>(wait_ms));
  if (timed_out) ++g_gpu_timeouts;
}

void OnGpuAfterPresent(bool pending) {
  if (!OnRenderThread()) return;
  ++g_gpu_after;
  if (pending) ++g_gpu_pending_after;
}

void OnDisplayStats(bool ok, uint32_t present_count, uint32_t present_refresh_count, uint32_t sync_refresh_count,
                    int64_t sync_qpc) {
  if (!OnRenderThread()) return;
  ++g_disp_reads;
  if (!ok) {
    ++g_disp_fail;
    g_disp_have_prev = false;
    return;
  }
  const DisplayRead now{present_count, present_refresh_count, sync_refresh_count, sync_qpc};
  if (!g_disp_have_first) {
    g_disp_have_first = true;
    g_disp_first = now;
  }
  if (g_disp_have_prev) {
    const uint32_t presents = now.present - g_disp_prev.present;
    const uint32_t refreshes = now.refresh - g_disp_prev.refresh;
    if (presents == 0) {
      ++g_disp_same;
    } else if (presents == 1) {
      ++g_disp_hist[std::min<uint32_t>(refreshes, 3)];
      if (now.sync_qpc > g_disp_prev.sync_qpc)
        g_disp_interval.Add(static_cast<float>(Ms(now.sync_qpc - g_disp_prev.sync_qpc)));
    } else {
      ++g_disp_multi;
    }
  }
  g_disp_prev = now;
  g_disp_have_prev = true;
}

bool RtssHoldsGameBelow60(double* rtss_fps, double* game_fps) {
  if (!g_rtss_found || g_rtss_fps <= 0) return false;
  const double game = g_rtss_fps / gfx::PresentsPerFrame();
  if (game >= 60.5) return false;
  if (rtss_fps) *rtss_fps = g_rtss_fps;
  if (game_fps) *game_fps = game;
  return true;
}

void AddExtraReport(ExtraReport fn) {
  for (auto& slot : g_extra_report) {
    ExtraReport cur = slot.load();
    if (cur == fn) return;
    if (!cur && slot.compare_exchange_strong(cur, fn)) return;
  }
}

void OnPresent() {
  PollRtss();
  if (!g_level) return;
  g_render_tid.store(GetCurrentThreadId(), std::memory_order_relaxed);
  Mark(kPhPresent);
  const int64_t now = g_phase_t0;
  if (g_cycles_per_ms <= 0 && now - g_qpc0 > g_freq / 4)
    g_cycles_per_ms = static_cast<double>(__rdtsc() - g_tsc0) / Ms(now - g_qpc0);
  if (g_window_start == 0) {
    g_window_start = g_prev = now;
  } else {
    const float ms = static_cast<float>(Ms(now - g_prev));
    g_prev = now;
    int sub = -1, mode = -1;
    const uint8_t screen = Classify(&sub, &mode);
    ++g_presents;
    ScreenStats& s = g_screens[screen];
    ++s.frames;
    s.loops += g_cur_loops;
    s.ticks += g_cur_ticks;
    if (g_cur_max_ticks > 1) ++s.catchup;
    s.max_ticks = std::max(s.max_ticks, g_cur_max_ticks);
    s.last_sub = sub;
    s.last_mode = mode;
    if (screen == kBattle && AccumulatorReset()) ++s.reset_frames;
    for (int k = 0; k < kCostCount; ++k) {
      s.cost[k] += g_cur.t[k];
      g_window.t[k] += g_cur.t[k];
      g_window.n[k] += g_cur.n[k];
    }
    for (int p = 0; p < kPhaseCount; ++p) s.cycles[p] += g_work.cycles[p];
    s.draws += g_work.draws;
    s.prims += g_work.prims;
    s.max_draws = std::max(s.max_draws, g_work.draws);
    const float busy =
        ms - static_cast<float>(Ms(g_cur.t[kPresent] + g_cur.t[kLimiter] + g_cur.t[kFpsLimit] + g_cur.t[kGpuSync]));
    SampleCamera(screen == kBattle && g_cur_loops == 1 && g_cur_ticks == 1);
    const bool main = g_cur_loops != 0;
    if (main && busy > BudgetMs()) ++s.late;
    if (g_nsamples < kMaxSamples)
      g_samples[g_nsamples++] =
          Sample{ms,
                 busy,
                 static_cast<float>(Ms(g_work.phase[kPhUpdate])),
                 static_cast<float>(Ms(g_work.phase[kPhRender])),
                 static_cast<float>(Ms(g_shown)),
                 screen,
                 static_cast<uint8_t>(main)};
    if (Ms(g_cur.t[kPresent]) >= 1000) LogStuckPresent(static_cast<float>(Ms(g_cur.t[kPresent])));
    if (ms > g_worst.ms) g_worst = Worst{ms, screen, now, g_cur_loops, g_cur_ticks, g_cur, g_work};
    if (g_level >= 2 && g_median[screen] > 0 && ms > g_median[screen] + kHitchMs &&
        g_hitch_lines < kMaxHitchLines) {
      ++g_hitch_lines;
      LogHitch(ms, screen);
    }
  }
  g_cur = Costs{};
  g_work = Work{};
  g_cur_loops = g_cur_ticks = g_cur_max_ticks = 0;
  if (now - g_window_start >= kWindowSeconds * g_freq) Report(now);
}

}  // namespace dw6::pacing
