#pragma once
// Frame-time diagnostic ([Debug] frame_stats in dw6overhaul.ini, on by default;
// docs/re/framerate.md sections 8 and 9). Every 10 s the log gets the Present
// count, main-loop / sim-tick counts, frame-time percentiles per screen (battle,
// prep, pause, outside the battle scene), the main loop's phases (update,
// render), draw-call counts and, for the worst frame, the time spent in the
// instrumented calls below.
#include <cstdint>

namespace dw6::pacing {

// Timed calls ("leaf" costs). On the render thread the times are exclusive: a
// scope inside another scope (a LOG() inside a texture read) is taken out of
// the outer one, so the costs of a frame never add up to more than the frame.
// Append only: the names in pacing.cpp follow this order.
enum Cost : int {
  kPresent,    // inside IDirect3DDevice9::Present (driver, HDR add-on's D3D11 present, RTSS waits)
  kLimiter,    // the game's 60 Hz limiter FUN_00612290 at the main loop (its wait)
  kTexRead,    // texture replacement: DDS file read + parse
  kTexUpload,  // texture replacement: staging copy + UpdateTexture
  kPostAa,     // post_aa: render-target (re)creation
  kLog,        // LOG()
  kLooseRead,  // loose_files: a LINKDATA override served through ReadFile
  kHookWork,   // the overhaul's own work in the Present hook, before Present (menu, prompts, upload drain)
  kFileRead,   // the game's ReadFile (LINKDATA.BIN, saves, movies), not served by an override
  kFileOpen,   // the game's CreateFileA / SetFilePointer
  kTexHash,    // texture replacement: CRC of a texture the game just filled (UnlockRect)
  kD3dCreate,  // CreateTexture / CreateVertexBuffer / CreateIndexBuffer / Create*Shader
  kD3dLock,    // IDirect3DVertexBuffer9 / IndexBuffer9 ::Lock (a lock of a buffer in use stalls)
  kSleep,      // the game's Sleep() on the main thread outside the limiter (worker joins poll with Sleep(0))
  kWait,       // the game's WaitForSingleObject on the main thread
  kFpsLimit,   // the overhaul's own frame rate limit (fps_limit), after Present
  kGpuSync,    // [Display] hdr_sync_handoff: waiting for the GPU to finish the D3D9 frame before the D3D11 copy
  kCostCount
};

// The main loop's phases, in loop order from the Present hook (framerate.md 1):
// Present -> message pump -> input + render -> update -> limiter.
enum Phase : int { kPhPresent, kPhPump, kPhRender, kPhUpdate, kPhLimiter, kPhaseCount };

// Reads [Debug] frame_stats (0 off, 1 summary every 10 s, 2 + a line per hitch).
// Call once from Startup, after config::Load.
void Init();
uint32_t Level();

int64_t Now();  // QueryPerformanceCounter

// A timed call. Enter() returns true on the render thread (and opens a nesting
// level there); pass it back to Leave(). Never logs.
bool Enter();
void Leave(Cost c, int64_t t0, bool render);
// True on the render thread outside every scope: the Sleep / wait hooks time
// only those calls (a Sleep inside the limiter belongs to the limiter).
bool TopLevel();
// True on the render thread inside a timed call.
bool Nested();

struct Scope {
  explicit Scope(Cost cost) : c(cost), r(Enter()), t0(Now()) {}
  ~Scope() { Leave(c, t0, r); }
  Scope(const Scope&) = delete;
  Scope& operator=(const Scope&) = delete;
  Cost c;
  bool r;
  int64_t t0;
};

// A timed call of the game's (D3D resource creation, buffer locks). Inside
// another timed call on the render thread it is not the game's but ours or the
// add-on's (post_aa targets, replacement textures, the menu's buffers, whatever
// runs inside Present): then it is left to that outer cost.
struct GameScope {
  explicit GameScope(Cost cost) : c(cost), on(!Nested()), r(on && Enter()), t0(on ? Now() : 0) {}
  ~GameScope() {
    if (on) Leave(c, t0, r);
  }
  GameScope(const GameScope&) = delete;
  GameScope& operator=(const GameScope&) = delete;
  Cost c;
  bool on, r;
  int64_t t0;
};

// d3d9 Present hook entry: closes the frame that ends here.
void OnPresent();
// More lines for the 10 s block, written after the per-screen lines (d3d9_hooks.cpp: the buffer
// lock callers; engine_fixes.cpp: the game arena). secs: the window's length. Up to 4.
using ExtraReport = void (*)(double secs);
void AddExtraReport(ExtraReport fn);
// Game thread: the main loop enters `p` now (framerate.cpp, d3d9_hooks.cpp).
void Mark(Phase p);
// Game thread, once per main-loop iteration (framerate.cpp, at the limiter):
// sim ticks the update just ran (0 = unknown).
void OnMainLoop(uint32_t ticks);
// The limiter was called from another loop (loading, movies, menus).
void OnOtherLimiter();
// A draw call of `prims` primitives (post_aa.cpp's draw hooks; render thread).
void OnDraw(uint32_t prims);

// ---- GPU and display side of a frame (framerate.md 10; d3d9_hooks.cpp feeds these) ----
// All render thread, all no-ops with frame_stats=0.
// A frame's GPU timestamps, read back a few frames later. interval_ms: GPU clock time between this
// frame's end marker and the previous frame's (< 0 = unknown). post_ms: GPU clock time between the
// Present-hook entry marker and the end marker (the overhaul's own passes). lag_ms: the end
// marker's GPU time minus the QPC time it was issued at (the two clocks have an unknown offset:
// only differences between frames mean something).
void OnGpuTimes(double interval_ms, double post_ms, double lag_ms);
// A frame's timestamps were not ready when its ring slot came round again.
void OnGpuMiss();
// At the D3D11 present event (the D3D9 frame has been copied to the shared texture and flushed,
// the D3D11 device is about to read it): `pending` = the GPU had not finished the D3D9 frame.
// wait_ms >= 0: hdr_sync_handoff waited that long for it.
void OnGpuHandoff(bool pending, double wait_ms, bool timed_out);
// Right after Present returned: the D3D9 frame was still not finished.
void OnGpuAfterPresent(bool pending);
// IDXGISwapChain::GetFrameStatistics of the HDR add-on's swap chain, once per D3D11 present.
void OnDisplayStats(bool ok, uint32_t present_count, uint32_t present_refresh_count, uint32_t sync_refresh_count,
                    int64_t sync_qpc);

// RivaTuner Statistics Server is hooked into the game and its frame limit,
// counted once per present, holds the game under 60 fps (framerate.md 8.1, 9.1).
// Checked from the Present hook whatever frame_stats says. Read-only: nothing
// of RTSS is changed.
bool RtssHoldsGameBelow60(double* rtss_fps, double* game_fps);

}  // namespace dw6::pacing
