// Loose-file overrides for LINKDATA_UK.BIN.
//
// A file at <game>\mods\<path> replaces the archive entry with that path. Paths
// come from the exe's name table (0x750C20), and tools/linkdata extracts under
// the same paths, so "extract, edit, drop into mods\" is the whole workflow.
// Loose files are always plain (uncompressed) data.
//
// Nothing in the loader is patched. Every LINKDATA read the game makes ends in
// kernel32 ReadFile on a BIN handle, in one of two forms:
//   - KslStrFile (FUN_00401290, used by FUN_00402270 for entry loads): opens the
//     BIN per read, GetFileSize, SetFilePointer, then ReadFile with NO
//     OVERLAPPED (FUN_00610600/006106a0/006106e0/00610730). The offset is the
//     handle's file pointer. A short read makes FUN_00401290 retry forever.
//   - FUN_00621170 reads with GetFileSizeEx and an OVERLAPPED offset (not
//     confirmed to touch the BIN; handled anyway).
// So:
//   1. when the game first opens the BIN, the entry table built from the IDX
//      (FUN_00401c80, at archive+0x240) is rewritten for overridden entries:
//      size = loose size, zsize = 0 (read raw), and an offset either in place
//      (when the file fits the entry's original slot) or past the end of the
//      BIN;
//   2. ReadFile on a BIN handle serves those byte ranges from the loose file,
//      taking the offset from the OVERLAPPED or, without one, from the file
//      pointer (which it then advances, as a real read would);
//   3. GetFileSize / GetFileSizeEx on a BIN handle report the virtual end, so
//      the size clamp in FUN_00401140 never trims a read.
//
// Virtual files (RegisterVirtualFile) are served past the BIN end the same way
// but replace no entry: the caller points an entry at them itself
// (VirtualFileRange), e.g. ps2content's scenario loader. mods\ps2\ holds such
// files and is skipped by the path scan.
//
// mods\sound\voice_jp\{voiceidx.bin,voice.bin} is the Japanese voice bank: with
// [Audio] voice_language=1 (UseJapaneseVoices, voice_bank.cpp) it is mapped onto
// the sound/voice/ entries in place of any English loose bank. In the same way
// mods\sound\se_jp\{seidx.bin,se.bin} (UseJapaneseSoundBank) stands in for the
// sound/se/ entries: the battle shouts and grunts. It is never larger than the
// stock bank, so it sits in place and uses none of the space past the BIN end.
//
// mods\tests\orochi_chain\<path> replaces the entry <path> (and any normal loose file for it) while [Tests]
// test_orochi_chain=1; the rest of mods\tests\ is ignored.

#include <windows.h>

#include <algorithm>
#include <cwctype>
#include <filesystem>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "core/pacing.h"
#include "game/game.h"

namespace dw6::game {
namespace {

struct LinkEntry {
  uint32_t size;         // decompressed size
  uint32_t offset;       // byte offset in the BIN
  uint32_t zsize;        // 0 = stored raw
  uint32_t chunk_table;  // offset into the LZP2 chunk-size table
  uint32_t loaded_size;
};
static_assert(sizeof(LinkEntry) == 0x14);

constexpr uint32_t kVirtual = 0xFFFFFFFF;  // Override::index of a virtual file
constexpr uint32_t kTailPlaced = 0xFFFFFFFE;  // Override::index once placed in PatchTable's first pass

struct Override {
  uint32_t index;  // archive entry, or kVirtual
  uint64_t start;  // first BIN byte the entry now occupies
  uint32_t size;
  std::filesystem::path path;
};

constexpr uint32_t kAlign = 0x800;
// The game keeps BIN offsets in unsigned 32-bit fields and seeks with a 64-bit SetFilePointer (FUN_006106e0,
// high dword 0), so everything below 4 GB can be read. Its size check (FUN_00401140) takes only the low
// dword of GetFileSize, and a seek result of 0xFFFFFFFF counts as an error: ending one block short of 4 GB
// keeps clear of both. tests/loose_files_test.cpp runs the game's own reader over this range.
constexpr uint64_t kVirtualLimit = 0xFFFFF800;

std::vector<Override> g_overrides;  // sorted by start; immutable once patched
std::vector<std::filesystem::path> g_virtual_paths;  // by virtual id
std::vector<std::pair<uint32_t, uint32_t>> g_virtual_ranges;  // by virtual id: offset, size (0 = unplaced)
std::vector<void (*)()> g_when_opened;
std::once_flag g_patch_once;
std::once_flag g_hooks_once;
bool g_patched = false;
SRWLOCK g_handles_lock = SRWLOCK_INIT;
std::vector<HANDLE> g_bin_handles;
uint64_t g_virtual_end = 0;

// Replaced by the IAT's previous values when patching succeeds.
decltype(&CreateFileA) Real_CreateFileA = &CreateFileA;
decltype(&ReadFile) Real_ReadFile = &ReadFile;
decltype(&CloseHandle) Real_CloseHandle = &CloseHandle;
decltype(&GetFileSizeEx) Real_GetFileSizeEx = &GetFileSizeEx;
decltype(&GetFileSize) Real_GetFileSize = &GetFileSize;
decltype(&SetFilePointer) Real_SetFilePointer = &SetFilePointer;

LinkEntry* Entries() { return reinterpret_cast<LinkEntry*>(addr::LinkArchive + addr::LinkTableOffset); }

uint64_t AlignUp(uint64_t v) { return (v + kAlign - 1) & ~uint64_t{kAlign - 1}; }

std::wstring NormalizeKey(std::wstring s) {
  for (auto& c : s) c = (c == L'\\') ? L'/' : static_cast<wchar_t>(std::towlower(c));
  return s;
}

// Collects mods\ files that match archive names. Runs before the IDX is loaded;
// offsets are assigned later in PatchTable.
void ScanMods() {
  const std::filesystem::path root = config::GameDir() + L"mods";
  std::error_code ec;
  if (!std::filesystem::is_directory(root, ec)) return;

  const bool jp_voices = UseJapaneseVoices();
  const bool jp_shouts = UseJapaneseSoundBank();
  constexpr std::wstring_view kTestDir = L"tests/orochi_chain/";
  const bool test_chain = config::Get().test_orochi_chain != 0;
  std::vector<Override> test_files;
  std::unordered_map<std::wstring, uint32_t> by_name;
  const auto* names = reinterpret_cast<const char* const*>(addr::LinkNameTable);
  for (uint32_t i = 0; i < addr::LinkEntryCount; ++i) {
    if (!names[i]) continue;
    std::string n(names[i]);
    by_name.emplace(NormalizeKey(std::wstring(n.begin(), n.end())), i);
  }

  for (auto it = std::filesystem::recursive_directory_iterator(root, ec);
       !ec && it != std::filesystem::recursive_directory_iterator(); it.increment(ec)) {
    if (!it->is_regular_file(ec)) continue;
    auto rel = NormalizeKey(std::filesystem::relative(it->path(), root, ec).wstring());
    bool test_file = false;
    if (rel.rfind(L"tests/", 0) == 0) {
      if (!test_chain || rel.rfind(kTestDir, 0) != 0) continue;
      rel.erase(0, kTestDir.size());
      test_file = true;
    }
    if (rel.rfind(L"movie/", 0) == 0) continue;  // mods\movie is handled by movies.cpp
    if (rel.rfind(L"ps2/", 0) == 0) continue;    // mods\ps2 holds virtual files (ps2content.cpp)
    if (rel.rfind(L"guests/", 0) == 0) continue;  // the same for added officers (slot42_content.cpp)
    if (rel.rfind(L"movesets/", 0) == 0) continue;  // the same for moveset sets (movesets.cpp)
    if (rel.rfind(L"mythic/", 0) == 0) continue;    // and for the looks of mythic weapons (mythic_weapons.cpp)
    if (rel.rfind(L"outfits/", 0) == 0) continue;   // mods\outfits: own bodies, read by path (outfit_files.cpp)
    if (rel.rfind(L"textures/", 0) == 0) continue;  // mods\textures: D3D9 replacements (texture_replace.cpp)
    if (rel.rfind(L"renbu_aura/", 0) == 0) continue;  // mods\renbu_aura: the same, for [Quality] renbu_aura=2
    if (rel.rfind(L"bgm/", 0) == 0) continue;    // mods\bgm: the 43-stream BGM pack, opened by path (ps2content.cpp)
    if (rel.rfind(L"sound/voice_jp/", 0) == 0) continue;  // mapped below when selected
    if (jp_voices && (rel == L"sound/voice/voiceidx.bin" || rel == L"sound/voice/voice.bin")) continue;
    if (rel.rfind(L"sound/se_jp/", 0) == 0) continue;  // the same
    if (jp_shouts && (rel == L"sound/se/seidx.bin" || rel == L"sound/se/se.bin")) continue;
    const auto found = by_name.find(rel);
    if (found == by_name.end()) {
      LOG("mods: %ls does not match any LINKDATA path - ignored", rel.c_str());
      continue;
    }
    const auto size = it->file_size(ec);
    if (ec || size == 0 || size > 0x40000000) {
      LOG("mods: %ls has an unusable size - ignored", rel.c_str());
      continue;
    }
    (test_file ? test_files : g_overrides)
        .push_back({found->second, 0, static_cast<uint32_t>(size), it->path()});
  }
  for (auto& t : test_files) {
    std::erase_if(g_overrides, [&t](const Override& o) { return o.index == t.index; });
    LOG("mods: test_orochi_chain: entry %u <- %ls", t.index, t.path.c_str());
    g_overrides.push_back(std::move(t));
  }
  if (test_chain && test_files.empty()) LOG("mods: test_orochi_chain is on, but mods\\tests\\orochi_chain has no file");

  // Japanese banks: the same entries, served from mods\sound\voice_jp\ (dialogue) and mods\sound\se_jp\ (shouts).
  struct JapaneseFile {
    bool use;
    const wchar_t *dir, *jp_dir, *name;
  };
  for (const JapaneseFile& j : {JapaneseFile{jp_voices, L"sound/voice/", L"voice_jp", L"voiceidx.bin"},
                                JapaneseFile{jp_voices, L"sound/voice/", L"voice_jp", L"voice.bin"},
                                JapaneseFile{jp_shouts, L"sound/se/", L"se_jp", L"seidx.bin"},
                                JapaneseFile{jp_shouts, L"sound/se/", L"se_jp", L"se.bin"}}) {
    if (!j.use) continue;
    const auto found = by_name.find(std::wstring(j.dir) + j.name);
    const std::filesystem::path path = root / L"sound" / j.jp_dir / j.name;
    const auto size = std::filesystem::file_size(path, ec);
    if (found == by_name.end() || ec || size == 0 || size > 0x40000000) {
      LOG("mods: Japanese voice file %ls unusable - ignored", path.c_str());
      continue;
    }
    g_overrides.push_back({found->second, 0, static_cast<uint32_t>(size), path});
    LOG("mods: %ls%ls <- %ls (Japanese voices)", j.dir, j.name, path.c_str());
  }
}

void PatchTable(HANDLE bin) {
  LARGE_INTEGER bin_size = {};
  Real_GetFileSizeEx(bin, &bin_size);
  uint64_t cursor = AlignUp(static_cast<uint64_t>(bin_size.QuadPart));
  LinkEntry* entries = Entries();

  std::vector<Override> placed;
  // An override of the last entry (its slot ends at the BIN end: sound/voice/voice.bin) grows in place
  // past the end instead of being appended whole, so it does not use its own size again in address space.
  const uint64_t bin_end = cursor;
  for (auto& o : g_overrides) {
    if (o.index == kVirtual) continue;
    LinkEntry& e = entries[o.index];
    const uint64_t slot = AlignUp(e.zsize ? e.zsize : e.size);
    if (o.size <= slot || AlignUp(static_cast<uint64_t>(e.offset) + slot) < bin_end) continue;
    if (AlignUp(static_cast<uint64_t>(e.offset) + o.size) > kVirtualLimit) continue;  // appended below, or refused
    o.start = e.offset;
    cursor = std::max(cursor, AlignUp(o.start + o.size));
    LOG("mods: entry %u <- %ls (%u -> %u bytes, last entry: grown in place past the BIN end)", o.index,
        o.path.c_str(), e.size, o.size);
    e.size = o.size;
    e.zsize = 0;
    e.chunk_table = 0;
    o.index = kTailPlaced;
    placed.push_back(std::move(o));
  }
  // [Debug] append_start_mb: put everything that goes past the BIN end at this position (in MB) or later, to
  // test reads above 2 GB without 400 MB of mods. 0 = right after the BIN.
  const uint64_t start_mb =
      GetPrivateProfileIntW(L"Debug", L"append_start_mb", 0, (config::GameDir() + L"dw6overhaul.ini").c_str());
  if (start_mb != 0 && start_mb < 4096 && (start_mb << 20) > cursor) {
    cursor = start_mb << 20;
    LOG("mods: [Debug] append_start_mb: files past the BIN end start at %08X", static_cast<unsigned>(cursor));
  }
  for (auto& o : g_overrides) {
    if (o.index == kTailPlaced) continue;  // moved into `placed` above
    if (o.index == kVirtual) {
      if (cursor + AlignUp(o.size) > kVirtualLimit) {
        LOG("mods: no address space left for virtual %ls (%u bytes) - ignored", o.path.c_str(), o.size);
        continue;
      }
      o.start = cursor;
      cursor += AlignUp(o.size);
      for (size_t id = 0; id < g_virtual_paths.size(); ++id)
        if (g_virtual_paths[id] == o.path) g_virtual_ranges[id] = {static_cast<uint32_t>(o.start), o.size};
      LOG("mods: virtual %ls (%u bytes) at %08X", o.path.c_str(), o.size, static_cast<unsigned>(o.start));
      placed.push_back(std::move(o));
      continue;
    }
    LinkEntry& e = entries[o.index];
    const uint64_t slot = AlignUp(e.zsize ? e.zsize : e.size);
    const bool in_place = o.size <= slot;
    if (!in_place && cursor + AlignUp(o.size) > kVirtualLimit) {
      LOG("mods: no address space left for %ls (%u bytes) - ignored", o.path.c_str(), o.size);
      continue;
    }
    o.start = in_place ? e.offset : cursor;
    if (!in_place) cursor += AlignUp(o.size);
    LOG("mods: entry %u <- %ls (%u -> %u bytes, %s)", o.index, o.path.c_str(), e.size, o.size,
        in_place ? "in place" : "appended");
    e.size = o.size;
    e.offset = static_cast<uint32_t>(o.start);
    e.zsize = 0;
    e.chunk_table = 0;
    placed.push_back(std::move(o));
  }
  std::sort(placed.begin(), placed.end(), [](const Override& a, const Override& b) { return a.start < b.start; });
  g_overrides = std::move(placed);
  g_virtual_end = cursor;
  g_patched = true;
  LOG("mods: %zu LINKDATA override(s) active, %llu MB of address space left", g_overrides.size(),
      cursor < kVirtualLimit ? (kVirtualLimit - cursor) >> 20 : 0ull);
  for (void (*call)() : g_when_opened) call();
}

bool IsBinHandle(HANDLE h) {
  AcquireSRWLockShared(&g_handles_lock);
  const bool found = std::find(g_bin_handles.begin(), g_bin_handles.end(), h) != g_bin_handles.end();
  ReleaseSRWLockShared(&g_handles_lock);
  return found;
}

const Override* FindOverride(uint64_t offset) {
  auto it = std::upper_bound(g_overrides.begin(), g_overrides.end(), offset,
                             [](uint64_t off, const Override& o) { return off < o.start; });
  if (it == g_overrides.begin()) return nullptr;
  --it;
  return offset < it->start + AlignUp(it->size) ? &*it : nullptr;
}

HANDLE WINAPI Hook_CreateFileA(LPCSTR name, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES sa, DWORD disposition,
                               DWORD flags, HANDLE templ) {
  HANDLE h;
  {
    const pacing::Scope timed(pacing::kFileOpen);  // [Debug] frame_stats
    h = Real_CreateFileA(name, access, share, sa, disposition, flags, templ);
  }
  if (h == INVALID_HANDLE_VALUE || !name) return h;
  constexpr char kBin[] = "LINKDATA_UK.BIN";
  const size_t len = strlen(name), bin_len = sizeof(kBin) - 1;
  if (len < bin_len || _stricmp(name + len - bin_len, kBin) != 0) return h;

  std::call_once(g_patch_once, [h] { PatchTable(h); });
  AcquireSRWLockExclusive(&g_handles_lock);
  g_bin_handles.push_back(h);
  ReleaseSRWLockExclusive(&g_handles_lock);
  return h;
}

BOOL WINAPI Hook_CloseHandle(HANDLE h) {
  AcquireSRWLockExclusive(&g_handles_lock);
  g_bin_handles.erase(std::remove(g_bin_handles.begin(), g_bin_handles.end(), h), g_bin_handles.end());
  ReleaseSRWLockExclusive(&g_handles_lock);
  return Real_CloseHandle(h);
}

BOOL WINAPI Hook_GetFileSizeEx(HANDLE h, PLARGE_INTEGER size) {
  const BOOL ok = Real_GetFileSizeEx(h, size);
  if (ok && size && g_virtual_end && IsBinHandle(h))
    size->QuadPart = std::max<LONGLONG>(size->QuadPart, static_cast<LONGLONG>(g_virtual_end));
  return ok;
}

DWORD WINAPI Hook_GetFileSize(HANDLE h, LPDWORD high) {
  DWORD lo = Real_GetFileSize(h, high);
  if (lo == INVALID_FILE_SIZE && GetLastError() != NO_ERROR) return lo;
  if (g_virtual_end && IsBinHandle(h)) {
    const uint64_t real = lo | (high ? static_cast<uint64_t>(*high) << 32 : 0);
    if (g_virtual_end > real) {
      lo = static_cast<DWORD>(g_virtual_end);
      if (high) *high = static_cast<DWORD>(g_virtual_end >> 32);
    }
  }
  return lo;
}

// The game's own read, timed for the frame-time log ([Debug] frame_stats; framerate.md 9.2).
BOOL TimedRead(HANDLE h, LPVOID buffer, DWORD to_read, LPDWORD read, LPOVERLAPPED ov) {
  const pacing::Scope timed(pacing::kFileRead);
  return Real_ReadFile(h, buffer, to_read, read, ov);
}

// Timed only: the game seeks LINKDATA with this before most reads.
DWORD WINAPI Hook_SetFilePointer(HANDLE h, LONG distance, PLONG distance_high, DWORD method) {
  const pacing::Scope timed(pacing::kFileOpen);
  return Real_SetFilePointer(h, distance, distance_high, method);
}

BOOL WINAPI Hook_ReadFile(HANDLE h, LPVOID buffer, DWORD to_read, LPDWORD read, LPOVERLAPPED ov) {
  if (g_overrides.empty() || !IsBinHandle(h)) return TimedRead(h, buffer, to_read, read, ov);
  uint64_t offset = 0;
  if (ov) {
    offset = ov->Offset | (static_cast<uint64_t>(ov->OffsetHigh) << 32);
  } else {
    LARGE_INTEGER pos = {};
    if (!SetFilePointerEx(h, LARGE_INTEGER{}, &pos, FILE_CURRENT)) return TimedRead(h, buffer, to_read, read, ov);
    offset = static_cast<uint64_t>(pos.QuadPart);
  }
  const Override* o = FindOverride(offset);
  if (!o) return TimedRead(h, buffer, to_read, read, ov);
  pacing::Scope timed(pacing::kLooseRead);  // open + read + close of the loose file ([Debug] frame_stats)

  // The game only asks for ranges inside one entry; past the loose file's end
  // (alignment padding) reads as zeros.
  auto* dst = static_cast<uint8_t*>(buffer);
  memset(dst, 0, to_read);
  const uint64_t rel = offset - o->start;
  DWORD got = 0;
  HANDLE f = CreateFileW(o->path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (f == INVALID_HANDLE_VALUE) {
    LOG("mods: cannot open %ls (error %lu)", o->path.c_str(), GetLastError());
    SetLastError(ERROR_READ_FAULT);
    return FALSE;
  }
  if (rel < o->size) {
    OVERLAPPED at = {};
    at.Offset = static_cast<DWORD>(rel);
    const DWORD want = static_cast<DWORD>(std::min<uint64_t>(to_read, o->size - rel));
    Real_ReadFile(f, dst, want, &got, &at);
  }
  Real_CloseHandle(f);

  if (read) *read = to_read;
  if (ov) {
    ov->Internal = 0;  // STATUS_SUCCESS
    ov->InternalHigh = to_read;
    if (ov->hEvent) SetEvent(ov->hEvent);
  } else {
    LARGE_INTEGER next = {};
    next.QuadPart = static_cast<LONGLONG>(offset + to_read);
    SetFilePointerEx(h, next, nullptr, FILE_BEGIN);
  }
  return TRUE;
}

void InstallHooks() {
  HMODULE exe = GetModuleHandleW(nullptr);
  bool ok = hooks::PatchIat(exe, "kernel32.dll", "CreateFileA", reinterpret_cast<void*>(&Hook_CreateFileA),
                            reinterpret_cast<void**>(&Real_CreateFileA));
  ok &= hooks::PatchIat(exe, "kernel32.dll", "ReadFile", reinterpret_cast<void*>(&Hook_ReadFile),
                        reinterpret_cast<void**>(&Real_ReadFile));
  ok &= hooks::PatchIat(exe, "kernel32.dll", "CloseHandle", reinterpret_cast<void*>(&Hook_CloseHandle),
                        reinterpret_cast<void**>(&Real_CloseHandle));
  ok &= hooks::PatchIat(exe, "kernel32.dll", "GetFileSizeEx", reinterpret_cast<void*>(&Hook_GetFileSizeEx),
                        reinterpret_cast<void**>(&Real_GetFileSizeEx));
  ok &= hooks::PatchIat(exe, "kernel32.dll", "GetFileSize", reinterpret_cast<void*>(&Hook_GetFileSize),
                        reinterpret_cast<void**>(&Real_GetFileSize));
  if (pacing::Level() != 0)  // optional: the exe may not import it
    hooks::PatchIat(exe, "kernel32.dll", "SetFilePointer", reinterpret_cast<void*>(&Hook_SetFilePointer),
                    reinterpret_cast<void**>(&Real_SetFilePointer));
  LOG("mods: %zu loose file(s) found, kernel32 hooks %s", g_overrides.size(), ok ? "installed" : "FAILED");
}

}  // namespace

void InstallLooseFileOverrides() {
  ScanMods();
  if (g_overrides.empty()) return;  // no mods: leave kernel32 alone
  std::call_once(g_hooks_once, InstallHooks);
}

int RegisterVirtualFile(const std::wstring& path) {
  if (g_patched) {
    LOG("mods: virtual %ls registered after the BIN was opened - ignored", path.c_str());
    return -1;
  }
  std::error_code ec;
  const auto size = std::filesystem::file_size(path, ec);
  if (ec || size == 0 || size > 0x40000000) {
    LOG("mods: virtual %ls is missing or has an unusable size", path.c_str());
    return -1;
  }
  g_overrides.push_back({kVirtual, 0, static_cast<uint32_t>(size), path});
  g_virtual_paths.push_back(path);
  g_virtual_ranges.push_back({0, 0});
  std::call_once(g_hooks_once, InstallHooks);
  return static_cast<int>(g_virtual_paths.size() - 1);
}

bool VirtualFilesPlaced() { return g_patched; }

void OnArchiveOpened(void (*call)()) { g_when_opened.push_back(call); }

bool VirtualFileRange(int id, uint32_t* offset, uint32_t* size) {
  if (!g_patched || id < 0 || id >= static_cast<int>(g_virtual_ranges.size())) return false;
  const auto [off, sz] = g_virtual_ranges[id];
  if (!sz) return false;
  if (offset) *offset = off;
  if (size) *size = sz;
  return true;
}

}  // namespace dw6::game
