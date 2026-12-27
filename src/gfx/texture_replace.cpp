// D3D9 texture replacement ([Quality] texture_replace; design in
// docs/re/texture_upscale.md 3.2, implementation notes in 3.5).
//
// The game creates its G1T textures in D3DPOOL_MANAGED (0x628B57) and fills
// each level with LockRect(level, &lr, NULL, 0) / file read / UnlockRect
// (0x628B70). The texture vtable's LockRect, UnlockRect and Release are
// detoured (found from a dummy MANAGED texture, so the real d3d9 functions are
// hooked whether or not ReShade sits in between: ReShade does not wrap
// textures). At UnlockRect of level 0 the locked bytes - exactly the G1T
// level-0 bytes - are CRC32'd into the key the offline importer uses
// (tools/upscale/upscale.py) and looked up in an index of mods\textures\.
//
// Device work happens only on the render thread: a hit is recorded as
// pending, and the D3DPOOL_DEFAULT replacement is built (SYSTEMMEM staging
// copy, UpdateTexture) at its first SetTexture, or earlier from Present within
// a small time budget so it lands on the loading screen. The DDS file itself
// is read and checked by a background reader, requested as soon as the fill
// is hashed. Inside the battle scene (preparation, battle, pause) a bind whose
// file is not read yet shows the stock texture for those frames instead of
// reading on the render thread (a hitch of several ms per file; framerate.md
// 8.4); outside it (title, menus, loading) the bind still reads in place.
// Replacements are released when the original's last reference goes, and
// before Reset (reloaded lazily on the next bind).
//
// mods\renbu_aura\ is a second, gated folder: its files are served when
// [Quality] renbu_aura is 2, whatever texture_replace says (the enhanced Renbu
// aura texture, texture_upscale.md 9). With texture_replace off only that
// folder is indexed, so the hooks hash only textures of its size and format.
#include "gfx/texture_replace.h"

#include <windows.h>
#include <d3d9.h>

#include <algorithm>
#include <atomic>
#include <cwchar>
#include <deque>
#include <filesystem>
#include <memory>
#include <new>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"
#include "game/game.h"
#include "game/movesets.h"
#include "gfx/texture_replace_core.h"

namespace dw6::gfx::texreplace {
namespace {

using texrep::Fmt;

constexpr int kTex_Release = 2;
constexpr int kTex_LockRect = 19;
constexpr int kTex_UnlockRect = 20;
constexpr uint8_t kMaxMisses = 3;      // stop re-hashing a pointer after this many misses (until it dies)
constexpr double kDrainBudgetMs = 4.0;  // replacement uploads per Present
constexpr int kDrainBatch = 128;        // pending entries looked at per Present
constexpr size_t kReadAheadBytes = 96u << 20;  // DDS bytes read, not uploaded yet (32-bit; may overshoot by one file)
constexpr DWORD kStatsIntervalMs = 30000;
constexpr size_t kMaxFileBytes = 256u << 20;
// What MANAGED textures report under a D3D9Ex device: the HDR add-on's ReShade
// proxy runs the game on D3D9Ex (same constant as prompt_glyphs.cpp).
constexpr D3DPOOL kPoolManagedEx = static_cast<D3DPOOL>(6);

using PFN_Release = ULONG(STDMETHODCALLTYPE*)(IUnknown*);
using PFN_LockRect = HRESULT(STDMETHODCALLTYPE*)(IDirect3DTexture9*, UINT, D3DLOCKED_RECT*, const RECT*, DWORD);
using PFN_UnlockRect = HRESULT(STDMETHODCALLTYPE*)(IDirect3DTexture9*, UINT);
PFN_Release o_Release = nullptr;
PFN_LockRect o_LockRect = nullptr;
PFN_UnlockRect o_UnlockRect = nullptr;

// ---- index: built once in HookDevice, read-only afterwards ----------------------------
bool g_index_built = false;
std::vector<std::wstring> g_files;
std::unordered_map<uint64_t, uint32_t> g_index;  // key or alias key -> g_files index
std::unordered_set<uint32_t> g_sizes;            // PackSize of every key; other textures are not hashed
std::vector<uint8_t> g_gate;                     // per file: the setting that serves it (Gate)
bool g_gave_up = false;                          // index empty or hooks failed: no lazy install from Present

// Which setting serves a file: the folder it was found in.
enum Gate : uint8_t { kGateGeneral, kGateRenbu, kGateSet };  // kGateSet: an active moveset set, always on

// Live: is a replacement from this folder bound now?
bool GateOn(uint8_t gate) {
  const DW6OV_Settings& s = config::Get();
  return gate == kGateSet || (gate == kGateRenbu ? s.renbu_aura == 2 : s.texture_replace != 0);
}

bool Wanted() {
  const DW6OV_Settings& s = config::Get();
  static const bool s_sets = !game::MovesetTextureFolders().empty();  // read once at the start
  return s.texture_replace != 0 || s.renbu_aura == 2 || s_sets;
}

std::atomic<bool> g_active{false};  // texture hooks installed and live
uint32_t g_log = 0;                 // texture_replace_log
bool g_hash_all = false;            // texture_replace_log >= 2: hash every eligible texture

enum class State : uint8_t { Pending, Loading, Ready, Failed };
struct Entry {
  uint64_t key;
  uint32_t file;
  IDirect3DTexture9* repl;
  State state;
  uint32_t bytes;
};
struct Locked {
  const uint8_t* bits;
  int pitch;
  Fmt fmt;
  uint32_t w, h;
};

// Everything below is guarded by g_lock. No D3D call is made while it is held
// (our own Release hook takes it).
SRWLOCK g_lock = SRWLOCK_INIT;
std::unordered_map<void*, Entry> g_map;       // original -> replacement
std::unordered_map<void*, Locked> g_locks;    // level-0 locks being filled
std::unordered_map<void*, uint8_t> g_misses;  // originals hashed without a match
std::unordered_set<uint64_t> g_logged;        // keys already logged (texture_replace_log)
std::vector<IDirect3DTexture9*> g_graveyard;  // replacements dropped off the render thread
std::atomic<uint32_t> g_tracked{0};           // g_map + g_locks + g_misses, for lock-free early outs
std::atomic<uint32_t> g_nlocks{0};            // g_locks
std::atomic<uint32_t> g_pending{0};           // entries in State::Pending
std::atomic<DWORD> g_render_tid{0};

thread_local bool t_internal = false;  // inside our own texture calls: hooks pass through

struct Stats {
  std::atomic<uint32_t> hashed{0}, hits{0}, misses{0}, loaded{0}, failed{0}, released{0};
  std::atomic<uint32_t> blank{0};  // of failed: DDS files whose level 0 is all zero bytes
  std::atomic<uint64_t> bytes{0};  // live replacement bytes (VRAM, DDS payload)
  std::atomic<uint32_t> read_bg{0}, read_sync{0}, deferred{0};  // reads by the reader / in place; binds shown stock
} g_stats;

struct SharedLock {
  SharedLock() { AcquireSRWLockShared(&g_lock); }
  ~SharedLock() { ReleaseSRWLockShared(&g_lock); }
};
struct ExclusiveLock {
  ExclusiveLock() { AcquireSRWLockExclusive(&g_lock); }
  ~ExclusiveLock() { ReleaseSRWLockExclusive(&g_lock); }
};

void UpdateTracked() {  // under the exclusive lock
  g_tracked.store(static_cast<uint32_t>(g_map.size() + g_locks.size() + g_misses.size()));
  g_nlocks.store(static_cast<uint32_t>(g_locks.size()));
}

Fmt FromD3D(D3DFORMAT f) {
  switch (f) {
    case D3DFMT_DXT1: return Fmt::Dxt1;
    case D3DFMT_DXT3: return Fmt::Dxt3;
    case D3DFMT_DXT5: return Fmt::Dxt5;
    case D3DFMT_A8R8G8B8: return Fmt::Rgba8;  // G1T 0x01, bytes B,G,R,A
    default: return Fmt::None;
  }
}

D3DFORMAT ToD3D(Fmt f) {
  switch (f) {
    case Fmt::Dxt1: return D3DFMT_DXT1;
    case Fmt::Dxt3: return D3DFMT_DXT3;
    case Fmt::Dxt5: return D3DFMT_DXT5;
    default: return D3DFMT_A8R8G8B8;
  }
}

const wchar_t* ShortName(const std::wstring& path) {
  const size_t slash = path.find_last_of(L"\\/");
  return slash == std::wstring::npos ? path.c_str() : path.c_str() + slash + 1;
}

bool ReadAll(const std::wstring& path, std::vector<uint8_t>& out) {
  HANDLE f = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                         FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
  if (f == INVALID_HANDLE_VALUE) return false;
  LARGE_INTEGER size{};
  bool ok = GetFileSizeEx(f, &size) && size.QuadPart > 0 && static_cast<uint64_t>(size.QuadPart) <= kMaxFileBytes;
  if (ok) {
    try {  // 32-bit process: a large file can fail to allocate (also on the reader thread)
      out.resize(static_cast<size_t>(size.QuadPart));
    } catch (const std::bad_alloc&) {
      ok = false;
    }
  }
  if (ok) {
    DWORD got = 0;
    ok = ReadFile(f, out.data(), static_cast<DWORD>(out.size()), &got, nullptr) && got == out.size();
  }
  CloseHandle(f);
  if (!ok) std::vector<uint8_t>().swap(out);
  return ok;
}

// Releases a replacement now on the render thread, otherwise at the next Present.
void Bury(IDirect3DTexture9* t) {
  if (t == nullptr) return;
  g_stats.released++;
  if (GetCurrentThreadId() == g_render_tid.load(std::memory_order_relaxed)) {
    t->Release();
  } else {
    ExclusiveLock x;
    g_graveyard.push_back(t);
  }
}

// Removes an entry (under the exclusive lock); returns its replacement for Bury.
IDirect3DTexture9* EraseEntry(void* t) {
  auto it = g_map.find(t);
  if (it == g_map.end()) return nullptr;
  IDirect3DTexture9* r = it->second.repl;
  if (it->second.state == State::Pending) g_pending--;
  if (r) g_stats.bytes -= it->second.bytes;
  g_map.erase(it);
  return r;
}

// ---- index --------------------------------------------------------------------------
struct ScanCounts {
  uint32_t files = 0, bad_names = 0, dups = 0;
};

// Adds every <key>.dds below root (recursively) to the index, served by `gate`.
// A key already indexed (the gated folder is scanned first) is skipped.
void ScanFolder(const std::filesystem::path& root, Gate gate, std::vector<std::wstring>* alias_files,
                ScanCounts* n) {
  std::error_code ec;
  if (!std::filesystem::is_directory(root, ec)) {
    LOG("texreplace: %ls does not exist", root.c_str());
    return;
  }
  for (auto it = std::filesystem::recursive_directory_iterator(
           root, std::filesystem::directory_options::skip_permission_denied, ec);
       !ec && it != std::filesystem::recursive_directory_iterator(); it.increment(ec)) {
    if (!it->is_regular_file(ec)) continue;
    const std::filesystem::path& p = it->path();
    if (_wcsicmp(p.filename().c_str(), L"aliases.txt") == 0) {
      if (alias_files) alias_files->push_back(p.wstring());
      continue;
    }
    if (_wcsicmp(p.extension().c_str(), L".dds") != 0) continue;
    const std::wstring stem = p.stem().wstring();
    std::string narrow;
    for (wchar_t c : stem) narrow.push_back(c < 0x80 ? static_cast<char>(c) : '?');
    uint64_t key = 0;
    if (!texrep::ParseKey(narrow, &key)) {
      if (++n->bad_names <= 5) LOG("texreplace: %ls is not named <crc>_<fmt>_<w>x<h>.dds - ignored", p.c_str());
      continue;
    }
    if (!g_index.emplace(key, static_cast<uint32_t>(g_files.size())).second) {
      if (++n->dups <= 5) LOG("texreplace: %ls duplicates a key - ignored", p.c_str());
      continue;
    }
    g_files.push_back(p.wstring());
    g_gate.push_back(gate);
    g_sizes.insert(texrep::KeySize(key));
    ++n->files;
  }
}

// mods\renbu_aura always; mods\textures (and its aliases.txt) only with texture_replace.
void BuildIndex(bool general) {
  LARGE_INTEGER f, t0, t1;
  QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&t0);
  ScanCounts renbu, all, sets;
  for (const std::wstring& folder : game::MovesetTextureFolders()) ScanFolder(folder, kGateSet, nullptr, &sets);
  ScanFolder(config::GameDir() + L"mods\\renbu_aura", kGateRenbu, nullptr, &renbu);
  std::vector<std::wstring> alias_files;
  if (general) ScanFolder(config::GameDir() + L"mods\\textures", kGateGeneral, &alias_files, &all);
  // aliases.txt (the only file read here): mip-skip keys -> the same replacement.
  uint32_t aliases = 0, unresolved = 0;
  int malformed = 0;
  for (const auto& path : alias_files) {
    std::vector<uint8_t> buf;
    if (!ReadAll(path, buf)) continue;
    malformed += texrep::ParseAliases(
        std::string_view(reinterpret_cast<const char*>(buf.data()), buf.size()), [&](uint64_t a, uint64_t b) {
          const auto target = g_index.find(b);
          if (target == g_index.end()) {
            ++unresolved;  // the alias' replacement is not installed
            return;
          }
          if (g_index.emplace(a, target->second).second) {
            ++aliases;
            g_sizes.insert(texrep::KeySize(a));
          }
        });
  }
  QueryPerformanceCounter(&t1);
  if (sets.files) LOG("texreplace: %u textures of moveset sets", sets.files);
  LOG("texreplace: index %u textures%s + %u aliases (%u without their dds, %d malformed lines, %u bad names, %u "
      "duplicates) + %u renbu_aura, %zu size/format classes, %.1f ms",
      all.files, general ? "" : " (texture_replace off: mods\\textures not scanned)", aliases, unresolved, malformed,
      all.bad_names + renbu.bad_names, all.dups + renbu.dups, renbu.files, g_sizes.size(),
      1000.0 * static_cast<double>(t1.QuadPart - t0.QuadPart) / static_cast<double>(f.QuadPart));
}

// ---- hashing ------------------------------------------------------------------------
void RequestRead(uint32_t file, Fmt want);  // background reader, below

bool SafeCrc(const Locked& l, uint32_t* out) {
  __try {
    *out = texrep::CrcRows(l.bits, l.pitch, texrep::Rows(l.fmt, l.h), texrep::RowBytes(l.fmt, l.w));
    return true;
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
}

void Hash(void* t, const Locked& l) {
  const pacing::Scope timed(pacing::kTexHash);  // on the thread that fills the texture ([Debug] frame_stats)
  uint32_t crc = 0;
  if (!SafeCrc(l, &crc)) {
    LOG("texreplace: fault while hashing %p", t);
    return;
  }
  if (g_stats.hashed++ == 0)  // tells whether the game fills textures on its render thread
    LOG("texreplace: first texture hashed on thread %lu (render thread %lu)", GetCurrentThreadId(),
        g_render_tid.load());
  const uint64_t key = texrep::PackKey(crc, l.fmt, l.w, l.h);
  const auto found = g_index.find(key);
  bool log_it = false;
  IDirect3DTexture9* stale = nullptr;
  {
    ExclusiveLock x;
    if (found != g_index.end()) {
      stale = EraseEntry(t);
      g_map.emplace(t, Entry{key, found->second, nullptr, State::Pending, 0});
      g_pending++;
      g_misses.erase(t);
    } else {
      uint8_t& m = g_misses[t];
      if (m < 255) ++m;
    }
    if (g_log) log_it = g_logged.insert(key).second;
    UpdateTracked();
  }
  Bury(stale);
  if (found != g_index.end()) {
    g_stats.hits++;
    if (GateOn(g_gate[found->second])) RequestRead(found->second, l.fmt);  // read ahead of the first bind
    if (log_it) LOG("texreplace: hit %s -> %ls", texrep::FormatKey(key).c_str(), ShortName(g_files[found->second]));
  } else {
    g_stats.misses++;
    if (log_it) LOG("texreplace: miss %s", texrep::FormatKey(key).c_str());
  }
}

// ---- loading ------------------------------------------------------------------------
struct DdsData {
  std::vector<uint8_t> buf;
  texrep::DdsInfo info;
  bool ok = false;
};

// Reads and checks a replacement file (any thread; no D3D calls).
void ReadDds(uint32_t file, Fmt want, DdsData* out) {
  const pacing::Scope timed(pacing::kTexRead);
  const std::wstring& path = g_files[file];
  out->ok = false;
  if (!ReadAll(path, out->buf)) {
    LOG("texreplace: cannot read %ls", path.c_str());
    return;
  }
  texrep::DdsInfo& info = out->info;
  const char* why = nullptr;
  if (!texrep::ParseDds(out->buf.data(), out->buf.size(), &info, &why)) {
    LOG("texreplace: %ls: %s", ShortName(path), why);
    out->buf.clear();
    return;
  }
  if (info.fmt != want) {
    LOG("texreplace: %ls is %s, the game texture is %s - ignored", ShortName(path), texrep::FmtName(info.fmt),
        texrep::FmtName(want));
    out->buf.clear();
    return;
  }
  // An all-zero level 0 is a failed upscale, not art: the 2026-12-13 ui_menu
  // run lost its Vulkan device, Real-ESRGAN wrote black PNGs and the importer
  // encoded them, so the whole menu drew black. Keep the stock texture.
  if (texrep::AllZero(out->buf.data() + info.level_offset[0], texrep::LevelSize(info.fmt, info.w, info.h))) {
    if (g_stats.blank++ < 32)
      LOG("texreplace: %ls: level 0 is all zero bytes (a failed upscale, rebuild it) - ignored, the stock texture "
          "stays",
          ShortName(path));
    out->buf.clear();
    return;
  }
  out->ok = true;
}

// Builds the DEFAULT-pool texture from checked DDS bytes (render thread).
IDirect3DTexture9* Upload(IDirect3DDevice9* dev, uint32_t file, const DdsData& data, uint32_t* bytes) {
  const pacing::Scope timed(pacing::kTexUpload);
  const texrep::DdsInfo& info = data.info;
  const D3DFORMAT fmt = ToD3D(info.fmt);
  t_internal = true;
  IDirect3DTexture9* stage = nullptr;
  IDirect3DTexture9* tex = nullptr;
  HRESULT hr = dev->CreateTexture(info.w, info.h, info.mips, 0, fmt, D3DPOOL_SYSTEMMEM, &stage, nullptr);
  uint32_t w = info.w, h = info.h;
  for (uint32_t i = 0; SUCCEEDED(hr) && i < info.mips; ++i) {
    D3DLOCKED_RECT lr;
    hr = stage->LockRect(i, &lr, nullptr, 0);
    if (FAILED(hr)) break;
    const uint32_t rows = texrep::Rows(info.fmt, h), row_bytes = texrep::RowBytes(info.fmt, w);
    const uint8_t* src = data.buf.data() + info.level_offset[i];
    auto* dst = static_cast<uint8_t*>(lr.pBits);
    for (uint32_t r = 0; r < rows; ++r)
      std::memcpy(dst + static_cast<ptrdiff_t>(r) * lr.Pitch, src + static_cast<size_t>(r) * row_bytes, row_bytes);
    stage->UnlockRect(i);
    w = w > 1 ? w / 2 : 1;
    h = h > 1 ? h / 2 : 1;
  }
  if (SUCCEEDED(hr)) hr = dev->CreateTexture(info.w, info.h, info.mips, 0, fmt, D3DPOOL_DEFAULT, &tex, nullptr);
  if (SUCCEEDED(hr)) hr = dev->UpdateTexture(stage, tex);
  if (stage) stage->Release();
  if (FAILED(hr)) {
    if (tex) tex->Release();
    tex = nullptr;
    LOG("texreplace: %ls: upload failed %08lX", ShortName(g_files[file]), hr);
  }
  t_internal = false;
  *bytes = static_cast<uint32_t>(info.data_size);
  return tex;
}

// ---- background reader ----------------------------------------------------------------
// Never held together with g_lock.
struct ReadRequest {
  uint32_t file;
  Fmt want;
};
SRWLOCK g_io_lock = SRWLOCK_INIT;
CONDITION_VARIABLE g_io_cv = CONDITION_VARIABLE_INIT;  // a request was queued, or read-ahead room was freed
std::deque<ReadRequest> g_io_queue;
std::unordered_set<uint32_t> g_io_wanted;  // files queued, being read, or ready
std::unordered_map<uint32_t, std::unique_ptr<DdsData>> g_io_ready;
size_t g_io_bytes = 0;  // bytes in g_io_ready
bool g_io_started = false;

// Does any entry still wait for this file?
bool FilePending(uint32_t file) {
  SharedLock x;
  for (const auto& [t, e] : g_map)
    if (e.file == file && e.state == State::Pending) return true;
  return false;
}

DWORD WINAPI ReaderThread(void*) {
  for (;;) {
    ReadRequest r{};
    AcquireSRWLockExclusive(&g_io_lock);
    while (g_io_queue.empty() || g_io_bytes >= kReadAheadBytes)
      SleepConditionVariableSRW(&g_io_cv, &g_io_lock, INFINITE, 0);
    r = g_io_queue.front();
    g_io_queue.pop_front();
    ReleaseSRWLockExclusive(&g_io_lock);
    if (!FilePending(r.file)) {  // released or bound in place meanwhile
      AcquireSRWLockExclusive(&g_io_lock);
      g_io_wanted.erase(r.file);
      ReleaseSRWLockExclusive(&g_io_lock);
      continue;
    }
    // Out of address space (32-bit): forget the request, a later bind asks again.
    std::unique_ptr<DdsData> data;
    try {
      data = std::make_unique<DdsData>();
      ReadDds(r.file, r.want, data.get());
      g_stats.read_bg++;
    } catch (const std::bad_alloc&) {
      data.reset();
    }
    AcquireSRWLockExclusive(&g_io_lock);
    bool stored = false;
    if (data) {
      try {
        const size_t n = data->buf.size();
        g_io_ready[r.file] = std::move(data);
        g_io_bytes += n;
        stored = true;
      } catch (const std::bad_alloc&) {
      }
    }
    if (!stored) g_io_wanted.erase(r.file);
    ReleaseSRWLockExclusive(&g_io_lock);
  }
}

// Queues a background read of `file` (any thread, g_lock not held).
void RequestRead(uint32_t file, Fmt want) {
  AcquireSRWLockExclusive(&g_io_lock);
  const bool queued = g_io_wanted.insert(file).second;
  if (queued) g_io_queue.push_back(ReadRequest{file, want});
  if (queued && !g_io_started) {
    g_io_started = true;
    HANDLE th = CreateThread(nullptr, 0, ReaderThread, nullptr, 0, nullptr);
    if (th) {
      SetThreadPriority(th, THREAD_PRIORITY_BELOW_NORMAL);
      CloseHandle(th);
    }
    LOG("texreplace: background reader %s (read-ahead %u MB)", th ? "started" : "FAILED to start",
        static_cast<unsigned>(kReadAheadBytes >> 20));
  }
  ReleaseSRWLockExclusive(&g_io_lock);
  if (queued) WakeAllConditionVariable(&g_io_cv);
}

// The reader's result for `file`, or null if it is not ready.
std::unique_ptr<DdsData> TakeRead(uint32_t file) {
  std::unique_ptr<DdsData> d;
  AcquireSRWLockExclusive(&g_io_lock);
  const auto it = g_io_ready.find(file);
  if (it != g_io_ready.end()) {
    d = std::move(it->second);
    g_io_ready.erase(it);
    g_io_wanted.erase(file);
    g_io_bytes -= d->buf.size();
  }
  ReleaseSRWLockExclusive(&g_io_lock);
  if (d) WakeAllConditionVariable(&g_io_cv);
  return d;
}

bool ReadReady(uint32_t file) {
  AcquireSRWLockShared(&g_io_lock);
  const bool ready = g_io_ready.count(file) != 0;
  ReleaseSRWLockShared(&g_io_lock);
  return ready;
}

// Drops read-ahead nobody waits for any more (render thread, about once a second).
void TrimReads() {
  std::vector<uint32_t> files;
  AcquireSRWLockShared(&g_io_lock);
  for (const auto& [f, d] : g_io_ready) files.push_back(f);
  ReleaseSRWLockShared(&g_io_lock);
  if (files.empty()) return;
  std::vector<uint32_t> stale;
  for (uint32_t f : files)
    if (!FilePending(f)) stale.push_back(f);
  for (uint32_t f : stale) TakeRead(f);  // freed here
}

// Inside the battle scene a bind never reads the file on the render thread.
bool ReadInPlace() { return game::BattleScreenState(nullptr) < 0; }

// Builds the replacement of a Pending entry. Returns it, or nullptr. Without
// `in_place` an entry whose file the reader has not delivered stays Pending
// (the read is requested) and the stock texture is used meanwhile.
IDirect3DTexture9* Resolve(IDirect3DDevice9* dev, void* t, bool in_place) {
  uint64_t key = 0;
  uint32_t file = 0;
  {
    SharedLock x;
    auto it = g_map.find(t);
    if (it == g_map.end()) return nullptr;
    if (it->second.state != State::Pending) return it->second.state == State::Ready ? it->second.repl : nullptr;
    key = it->second.key;
    file = it->second.file;
  }
  std::unique_ptr<DdsData> data = TakeRead(file);
  if (!data && !in_place) {
    RequestRead(file, texrep::KeyFmt(key));
    return nullptr;
  }
  {
    ExclusiveLock x;
    auto it = g_map.find(t);
    if (it == g_map.end() || it->second.state != State::Pending || it->second.key != key) return nullptr;
    it->second.state = State::Loading;
    g_pending--;
  }
  if (!data) {
    data = std::make_unique<DdsData>();
    ReadDds(file, texrep::KeyFmt(key), data.get());
    g_stats.read_sync++;
  }
  uint32_t bytes = 0;
  IDirect3DTexture9* r = data->ok ? Upload(dev, file, *data, &bytes) : nullptr;
  data.reset();
  bool kept = false;
  {
    ExclusiveLock x;
    auto it = g_map.find(t);
    if (it != g_map.end() && it->second.state == State::Loading) {  // not released meanwhile
      it->second.state = r ? State::Ready : State::Failed;
      it->second.repl = r;
      it->second.bytes = bytes;
      if (r) g_stats.bytes += bytes;  // under the lock: EraseEntry subtracts it
      kept = true;
    }
  }
  if (!r) {
    g_stats.failed++;
    return nullptr;
  }
  if (!kept) {
    r->Release();
    return nullptr;
  }
  g_stats.loaded++;
  return r;
}

void DropAll() {
  std::vector<IDirect3DTexture9*> dead;
  {
    ExclusiveLock x;
    for (auto& [t, e] : g_map)
      if (e.repl) dead.push_back(e.repl);
    dead.insert(dead.end(), g_graveyard.begin(), g_graveyard.end());
    g_graveyard.clear();
    g_map.clear();
    g_locks.clear();
    g_misses.clear();
    g_pending = 0;
    g_stats.bytes = 0;
    UpdateTracked();
  }
  for (auto* t : dead) t->Release();
}

// ---- texture vtable hooks --------------------------------------------------------------
ULONG STDMETHODCALLTYPE Hook_Release(IUnknown* self) {
  const ULONG r = o_Release(self);
  if (r == 0 && g_tracked.load(std::memory_order_relaxed) != 0) {
    IDirect3DTexture9* dead = nullptr;
    {
      ExclusiveLock x;
      g_locks.erase(self);
      g_misses.erase(self);
      dead = EraseEntry(self);
      UpdateTracked();
    }
    Bury(dead);
  }
  return r;
}

HRESULT STDMETHODCALLTYPE Hook_LockRect(IDirect3DTexture9* t, UINT level, D3DLOCKED_RECT* lr, const RECT* rect,
                                        DWORD flags) {
  const HRESULT hr = o_LockRect(t, level, lr, rect, flags);
  if (level != 0 || t_internal || FAILED(hr) || lr == nullptr || (flags & D3DLOCK_READONLY) ||
      !g_active.load(std::memory_order_relaxed))
    return hr;
  D3DSURFACE_DESC d;
  if (FAILED(t->GetLevelDesc(0, &d)) || (d.Pool != D3DPOOL_MANAGED && d.Pool != kPoolManagedEx)) return hr;
  const Fmt f = FromD3D(d.Format);
  if (f == Fmt::None || d.Width > texrep::kMaxDim || d.Height > texrep::kMaxDim) return hr;
  // A writable level-0 lock changes the content: any mapping is stale. A partial
  // lock is not hashed (it is not a G1T fill).
  const bool hash = rect == nullptr && (g_hash_all || g_sizes.count(texrep::PackSize(f, d.Width, d.Height)) != 0);
  IDirect3DTexture9* stale = nullptr;
  {
    ExclusiveLock x;
    stale = EraseEntry(t);
    g_locks.erase(t);
    const auto m = g_misses.find(t);
    if (hash && (m == g_misses.end() || m->second < kMaxMisses))
      g_locks[t] = Locked{static_cast<const uint8_t*>(lr->pBits), lr->Pitch, f, d.Width, d.Height};
    UpdateTracked();
  }
  Bury(stale);
  return hr;
}

HRESULT STDMETHODCALLTYPE Hook_UnlockRect(IDirect3DTexture9* t, UINT level) {
  if (level == 0 && !t_internal && g_nlocks.load(std::memory_order_relaxed) != 0) {
    Locked l{};
    bool have = false;
    {
      ExclusiveLock x;
      const auto it = g_locks.find(t);
      if (it != g_locks.end()) {
        l = it->second;
        have = true;
        g_locks.erase(it);
        UpdateTracked();
      }
    }
    if (have) Hash(t, l);  // before the original: the bits are valid until it runs
  }
  return o_UnlockRect(t, level);
}

void LogModuleOf(void* fn, const char* what) {
  HMODULE m = nullptr;
  wchar_t name[MAX_PATH] = L"?";
  if (GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                         static_cast<LPCWSTR>(fn), &m))
    GetModuleFileNameW(m, name, MAX_PATH);
  LOG("texreplace: %s at %p in %ls", what, fn, name);
}

}  // namespace

void HookDevice(IDirect3DDevice9* dev) {
  const DW6OV_Settings& s = config::Get();
  if (!Wanted()) return;  // texture_replace off and renbu_aura not 2: no index, no texture hooks
  g_log = s.texture_replace_log;
  g_hash_all = g_log >= 2 && s.texture_replace;
  if (!g_index_built) {
    g_index_built = true;
    BuildIndex(s.texture_replace != 0);
  }
  if (g_index.empty() && !g_hash_all) {
    LOG("texreplace: no replacement textures, texture hooks not installed");
    g_gave_up = true;
    return;
  }
  g_render_tid = GetCurrentThreadId();
  DropAll();  // replacements made on an earlier device
  IDirect3DTexture9* dummy = nullptr;
  if (FAILED(dev->CreateTexture(1, 1, 1, 0, D3DFMT_A8R8G8B8, D3DPOOL_MANAGED, &dummy, nullptr)) || !dummy) {
    LOG("texreplace: cannot create the probe texture, disabled");
    return;
  }
  LogModuleOf((*reinterpret_cast<void***>(dummy))[kTex_LockRect], "IDirect3DTexture9::LockRect");
  const bool ok =
      hooks::DetourVtable(dummy, kTex_LockRect, &Hook_LockRect, reinterpret_cast<void**>(&o_LockRect),
                          "IDirect3DTexture9::LockRect") &&
      hooks::DetourVtable(dummy, kTex_UnlockRect, &Hook_UnlockRect, reinterpret_cast<void**>(&o_UnlockRect),
                          "IDirect3DTexture9::UnlockRect") &&
      hooks::DetourVtable(dummy, kTex_Release, &Hook_Release, reinterpret_cast<void**>(&o_Release),
                          "IDirect3DTexture9::Release");
  dummy->Release();
  g_active = ok;
  g_gave_up = !ok;
  LOG("texreplace: %s (log level %u)", ok ? "active" : "hooks failed, disabled", g_log);
}

IDirect3DBaseTexture9* OnSetTexture(IDirect3DDevice9* dev, IDirect3DBaseTexture9* tex) {
  if (!g_active.load(std::memory_order_relaxed) || g_tracked.load(std::memory_order_relaxed) == 0) return tex;
  State state;
  IDirect3DTexture9* r = nullptr;
  uint32_t file = 0;
  {
    SharedLock x;
    const auto it = g_map.find(tex);
    if (it == g_map.end()) return tex;
    state = it->second.state;
    r = it->second.repl;
    file = it->second.file;
  }
  if (!GateOn(g_gate[file])) return tex;  // live: its setting off shows the stock texture again
  if (state == State::Ready) return r;
  if (state == State::Pending) {
    if ((r = Resolve(dev, tex, ReadInPlace())) != nullptr) return r;
    g_stats.deferred++;
  }
  return tex;
}

void OnPresent(IDirect3DDevice9* dev) {
  if (!g_active.load(std::memory_order_relaxed)) {
    // renbu_aura (or texture_replace) switched on after the device was made:
    // hook now, so textures filled from here on (the next battle) are hashed.
    static uint32_t seen_generation = 0;
    const uint32_t generation = config::Get().generation;
    if (generation != seen_generation) {
      seen_generation = generation;
      if (!g_gave_up && Wanted()) HookDevice(dev);
    }
    return;
  }
  g_render_tid.store(GetCurrentThreadId(), std::memory_order_relaxed);

  std::vector<IDirect3DTexture9*> dead;
  {
    ExclusiveLock x;
    dead.swap(g_graveyard);
  }
  for (auto* t : dead) t->Release();

  // Upload pending replacements within a budget, so they are ready when the
  // loading screen ends. Skipped while a level-0 fill is in progress. What
  // the reader delivered is uploaded first; the rest is requested (and, outside
  // the battle scene, read here as before).
  static LARGE_INTEGER freq{};
  if (!freq.QuadPart) QueryPerformanceFrequency(&freq);
  if (g_pending.load() != 0) {
    LARGE_INTEGER t0, now;
    QueryPerformanceCounter(&t0);
    const LONGLONG budget = static_cast<LONGLONG>(kDrainBudgetMs * static_cast<double>(freq.QuadPart) / 1000.0);
    // Files the reader has delivered: their entries go first, wherever they sit
    // in the map, so the read-ahead always drains (and the reader never stalls).
    static std::vector<uint32_t> ready;
    ready.clear();
    AcquireSRWLockShared(&g_io_lock);
    for (const auto& [f, d] : g_io_ready) ready.push_back(f);
    ReleaseSRWLockShared(&g_io_lock);
    std::sort(ready.begin(), ready.end());
    void* up[kDrainBatch];
    void* other[kDrainBatch];
    uint32_t other_file[kDrainBatch];
    Fmt other_fmt[kDrainBatch];
    int n_up = 0, n_other = 0;
    {
      SharedLock x;
      if (g_locks.empty()) {
        for (const auto& [t, e] : g_map) {
          if (e.state != State::Pending || !GateOn(g_gate[e.file])) continue;
          if (std::binary_search(ready.begin(), ready.end(), e.file)) {
            if (n_up < kDrainBatch) up[n_up++] = t;
          } else if (n_other < kDrainBatch) {
            other[n_other] = t;
            other_file[n_other] = e.file;
            other_fmt[n_other++] = texrep::KeyFmt(e.key);
          }
          if (n_up == kDrainBatch && n_other == kDrainBatch) break;
        }
      }
    }
    // After a Reset, entries go back to Pending without a new fill: ask for them.
    for (int i = 0; i < n_other; ++i) RequestRead(other_file[i], other_fmt[i]);
    bool over = false;
    for (int i = 0; i < n_up && !over; ++i) {
      Resolve(dev, up[i], false);
      QueryPerformanceCounter(&now);
      over = now.QuadPart - t0.QuadPart > budget;
    }
    // Outside the battle scene: read the rest here, as before.
    if (!over && n_other != 0 && ReadInPlace()) {
      for (int i = 0; i < n_other && !over; ++i) {
        Resolve(dev, other[i], true);
        QueryPerformanceCounter(&now);
        over = now.QuadPart - t0.QuadPart > budget;
      }
    }
  }
  static DWORD last_trim = GetTickCount();
  if (GetTickCount() - last_trim >= 1000) {
    last_trim = GetTickCount();
    TrimReads();
  }

  static DWORD last_log = GetTickCount();
  static uint32_t last_hashed = 0, last_loaded = 0;
  const DWORD tick = GetTickCount();
  if (tick - last_log >= kStatsIntervalMs) {
    last_log = tick;
    const uint32_t hashed = g_stats.hashed, loaded = g_stats.loaded;
    if (hashed != last_hashed || loaded != last_loaded) {
      last_hashed = hashed;
      last_loaded = loaded;
      size_t live = 0;
      {
        SharedLock x;
        live = g_map.size();
      }
      size_t ahead = 0;
      AcquireSRWLockShared(&g_io_lock);
      ahead = g_io_bytes;
      ReleaseSRWLockShared(&g_io_lock);
      LOG("texreplace: hashed %u (hits %u, misses %u), loaded %u, failed %u (blank %u), released %u, mapped %zu "
          "(pending %u), %.1f MB live; files read in the background %u, in place %u, binds shown stock while "
          "reading %u, %.1f MB read ahead",
          hashed, g_stats.hits.load(), g_stats.misses.load(), loaded, g_stats.failed.load(), g_stats.blank.load(),
          g_stats.released.load(), live, g_pending.load(), static_cast<double>(g_stats.bytes.load()) / (1 << 20),
          g_stats.read_bg.load(), g_stats.read_sync.load(), g_stats.deferred.load(),
          static_cast<double>(ahead) / (1 << 20));
    }
  }
}

void OnBeforeReset() {
  if (!g_active.load(std::memory_order_relaxed)) return;
  std::vector<IDirect3DTexture9*> dead;
  {
    ExclusiveLock x;
    for (auto& [t, e] : g_map) {
      if (e.repl) {
        dead.push_back(e.repl);
        g_stats.bytes -= e.bytes;
        e.repl = nullptr;
      }
      if (e.state == State::Ready || e.state == State::Failed) {  // failed may mean "device lost": retry
        e.state = State::Pending;  // rebuilt at the next bind
        g_pending++;
      }
    }
    dead.insert(dead.end(), g_graveyard.begin(), g_graveyard.end());
    g_graveyard.clear();
  }
  for (auto* t : dead) t->Release();
  if (!dead.empty()) LOG("texreplace: released %zu replacements before Reset", dead.size());
}

}  // namespace dw6::gfx::texreplace
