// A 42nd officer slot (docs/re/character_import.md section 11).
//
// The game has 41 officers (0-40) and uses 41 for "no officer" (no second player, empty ranking line, nothing
// unlocked). To add officer 41, "none" becomes 42 at every site together (slot42_sites.inc, kNone), in the
// kingdom table and in the three kinds of place save.dat keeps an officer number.
//
// The officer records sit in the middle of the save object (41 x 0xA8 at +0xB58, the next field follows
// directly), so record 41 has no room there. The 42 instructions that reach the live records (kRecord) use a
// larger table here instead. That table is what the game reads and writes while it runs; the save object's own
// copy is refreshed just before each save.
//
// save.dat stays a stock file: it holds the 41 stock records and 41 for "none", so the game still loads it
// without this DLL. The added officers' records, and which "none" really was an added officer, go to
// save_guests.dat next to it.
//
// Approach and most site addresses: SM5MOD (MIT, THIRD_PARTY_NOTICES.md).

#include "game/slot42.h"

#include <windows.h>

#include <cstddef>
#include <cstring>
#include <string>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/ps2content.h"
#include "game/slot42_content.h"

namespace dw6::game {
namespace {

enum Kind : uint8_t { kNone, kRecord };
struct Site {
  uint32_t va;
  Kind kind;
  uint8_t off;  // operand: one byte for kNone, a 32-bit displacement for kRecord
  uint8_t len;
  const char* bytes;
};
constexpr Site kSites[] = {
#include "game/slot42_sites.inc"
};

constexpr uint8_t kStockNone = kStockOfficers;
constexpr uint8_t kNoneNow = kOfficerCount;

constexpr uintptr_t kLiveSave = addr::OptionsSingleton;
constexpr uintptr_t kStagingSave = 0x0077EAA8;
constexpr uint32_t kSaveSize = 0x33D18;
constexpr uint32_t kSaveRecords = 0xB58;
constexpr uint32_t kStockBytes = kStockOfficers * kOfficerRecord;

// The kingdom table: 4 rows of 13 officer numbers, each row ended by "none".
constexpr uintptr_t kKingdoms = 0x00716A2C;
constexpr uint8_t kKingdomBytes[52] = {0,  1,  2,  3,  4,  17, 18, 19, 20, 21, 22, 38, 41, 5,  6,  7,  8,  9,
                                       23, 24, 25, 26, 27, 28, 29, 39, 10, 11, 12, 13, 14, 30, 31, 32, 33, 34,
                                       40, 41, 41, 15, 16, 35, 36, 37, 41, 41, 41, 41, 41, 41, 41, 41};

// The live records. Eight spare ones, so save_guests.dat keeps its format when more officers follow.
constexpr int kGuestRecords = 8;
alignas(16) uint8_t g_records[(kStockOfficers + kGuestRecords) * kOfficerRecord];
static_assert(kOfficerCount <= kStockOfficers + kGuestRecords);

// Officer numbers save.dat keeps outside the records: the newly unlocked officer, both players of the interim
// save, and the 50 lines of the Challenge ranking ({u16 score, u8 officer, u8}).
constexpr uint32_t kNumberFields[] = {0x334C, 0x335C, 0x3360};
constexpr uint32_t kRanking = 0x2BF6;
constexpr int kRankingLines = 50;
constexpr int kNumbers = 3 + kRankingLines;

#pragma pack(push, 1)
struct GuestFile {
  char magic[8];  // "DW6GUEST"
  uint32_t version;
  uint32_t size;
  uint32_t save_crc;           // of the save.dat written together with this file
  uint8_t number[kNumbers];    // officer behind a stored "none", 0 = really none; only valid with save_crc
  uint8_t pad[3];
  uint8_t record[kGuestRecords][kOfficerRecord];
  uint32_t crc;  // of every byte before this field
};
#pragma pack(pop)
constexpr uint32_t kFileVersion = 1;

SRWLOCK g_lock = SRWLOCK_INIT;
GuestFile g_staging = {};  // belongs to the staging buffer, which always holds stock values
bool g_active = false;

// The options (config.h), read once at start.
bool g_level50 = false;
bool g_unlock_in_battle = false;

// Offsets in an officer record. Level counts from 0; title 153 is the last one of a normal level 50.
constexpr uint32_t kRecSkills = 0, kRecTitle = 0x90, kRecLevel = 0x94, kRecExp = 0x98, kRecPoints = 0x9C, kRecOpen = 0xA4;
constexpr uint64_t kAllSkills = (1ull << 49) - 1;
constexpr uint32_t kTopTitle = 153, kTopLevel = 49, kTopExp = 99999;

// Unlocked by winning a battle target: FUN_0042c540 looks through (scenario, target) pairs, one per officer, for
// officers 0-40. The pair behind them is empty.
constexpr uintptr_t kUnlockPairs = 0x0070EC68, kUnlockLoop = 0x0042C848;
constexpr uint8_t kUnlockWas[4] = {43, 0, 0, 0};        // officer 40's pair and the empty one
constexpr uint8_t kMengHuoPair[2] = {36, 0};            // Han Zhong, Shu side, first target (as on the PSP)
constexpr uint8_t kUnlockLoopWas[3] = {0x83, 0xF8, 0x28};  // cmp eax, 40

// The save object's own records as we last wrote or read them. Nothing else should touch them any more.
uint8_t g_stock_copy[kStockBytes];
void CopyFromLive(const uint8_t* live) {
  std::memcpy(g_records, live + kSaveRecords, kStockBytes);
  std::memcpy(g_stock_copy, live + kSaveRecords, kStockBytes);
}

// FUN_0060dd30: a fresh officer record. EAX = record, EDI = officer.
__declspec(naked) void __cdecl StockInitRecord(void* /*record*/, int /*officer*/) {
  __asm {
    push edi
    mov eax, [esp + 8]
    mov edi, [esp + 12]
    mov ecx, 0x0060DD30
    call ecx
    pop edi
    ret
  }
}

void InitGuestRecord(uint8_t* r, int officer) {
  std::memset(r, 0, kOfficerRecord);
  StockInitRecord(r, officer);
  // The stock starting weapon is officer * 3; the added officers' weapons start at 144.
  *reinterpret_cast<uint32_t*>(r + 8) = 144 + 3 * (officer - kStockOfficers);
}

void ResetFile(GuestFile& f) {
  std::memset(&f, 0, sizeof(f));
  std::memcpy(f.magic, "DW6GUEST", 8);
  f.version = kFileVersion;
  f.size = sizeof(f);
  for (int i = 0; i < kGuestRecords; ++i) InitGuestRecord(f.record[i], kStockOfficers + i);
}

uint32_t GetNumber(const uint8_t* save, int i) {
  if (i < 3) return *reinterpret_cast<const uint32_t*>(save + kNumberFields[i]);
  return save[kRanking + (i - 3) * 4 + 2];
}
void SetNumber(uint8_t* save, int i, uint8_t v) {
  if (i < 3)
    *reinterpret_cast<uint32_t*>(save + kNumberFields[i]) = v;
  else
    save[kRanking + (i - 3) * 4 + 2] = v;
}

// Our numbers -> the stock file's. Officers 41 and up become "none" there and are remembered in `f`.
void ToStock(uint8_t* save, GuestFile& f) {
  for (int i = 0; i < kNumbers; ++i) {
    const uint32_t v = GetNumber(save, i);
    f.number[i] = 0;
    if (v < kStockNone || v > kNoneNow) continue;
    if (v != kNoneNow) f.number[i] = static_cast<uint8_t>(v);
    SetNumber(save, i, kStockNone);
  }
}

int FromStock(uint8_t* save, const GuestFile& f) {
  int none = 0;
  for (int i = 0; i < kNumbers; ++i) {
    if (GetNumber(save, i) != kStockNone) continue;
    const uint8_t guest = f.number[i];
    const bool real = guest >= kStockOfficers && guest < kOfficerCount && Slot42ContentActive();
    SetNumber(save, i, real ? guest : kNoneNow);
    none += !real;
  }
  return none;
}

uint8_t* GuestRecords() { return g_records + kStockBytes; }

uint32_t& Field(uint8_t* record, uint32_t off) { return *reinterpret_cast<uint32_t*>(record + off); }
uint64_t& Skills(uint8_t* record) { return *reinterpret_cast<uint64_t*>(record + kRecSkills); }

// Without his files the slot must stay locked whatever the save says. Otherwise he is there from the start, or
// with menghuo_unlock_in_battle once `file` says so; anyone who has already played him keeps him.
void SetGuestLocks(GuestFile& file) {
  for (int i = 0; i < kGuestRecords; ++i) {
    const bool real = kStockOfficers + i < kOfficerCount;
    uint8_t* had = file.record[i];
    if (real && (Field(had, kRecExp) || Field(had, kRecLevel))) had[kRecOpen] = 1;
    GuestRecords()[i * kOfficerRecord + kRecOpen] =
        real && Slot42ContentActive() && (had[kRecOpen] || !g_unlock_in_battle);
  }
}

// menghuo_level50: the live record is raised, the earned one waits here and is what gets saved.
uint8_t g_earned[kOfficerRecord];
bool g_raised = false;

void RaiseGuest() {
  uint8_t* r = GuestRecords();
  g_raised = g_level50 && Slot42ContentActive() &&
             ((Skills(r) & kAllSkills) != kAllSkills || Field(r, kRecLevel) < kTopLevel || Field(r, kRecExp) < kTopExp);
  if (!g_raised) return;
  std::memcpy(g_earned, r, sizeof(g_earned));
  Skills(r) |= kAllSkills;
  if (Field(r, kRecLevel) < kTopLevel) {
    Field(r, kRecLevel) = kTopLevel;
    Field(r, kRecTitle) = kTopTitle;
  }
  if (Field(r, kRecExp) < kTopExp) Field(r, kRecExp) = kTopExp;
}

void StoreGuests(GuestFile& f) {
  uint8_t had[kGuestRecords];
  for (int i = 0; i < kGuestRecords; ++i) had[i] = f.record[i][kRecOpen];
  std::memcpy(f.record, GuestRecords(), sizeof(f.record));
  for (int i = 0; i < kGuestRecords; ++i) f.record[i][kRecOpen] |= had[i];  // locked now only for lack of his files
  if (!g_raised) return;
  uint8_t* r = f.record[0];
  Skills(r) = Skills(g_earned);
  for (uint32_t off : {kRecTitle, kRecLevel, kRecExp, kRecPoints}) Field(r, off) = Field(g_earned, off);
}

// Verified and written only for menghuo_unlock_in_battle. The popup and the commit already know officer 41.
bool InstallUnlock() {
  const uintptr_t last = kUnlockPairs + 2 * (kStockOfficers - 1);
  return hooks::Matches(last, kUnlockWas, sizeof(kUnlockWas)) &&
         hooks::Matches(kUnlockLoop, kUnlockLoopWas, sizeof(kUnlockLoopWas)) &&
         hooks::WriteMemory(reinterpret_cast<void*>(last + 2), kMengHuoPair, sizeof(kMengHuoPair)) &&
         hooks::WriteValue(kUnlockLoop + 2, static_cast<uint8_t>(kOfficerCount - 1));
}

bool ReadFileInto(GuestFile& f, bool& present) {
  present = false;
  const std::wstring path = SaveFolderFile(L"save_guests.dat");
  if (path.empty()) return false;
  HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  present = true;
  DWORD got = 0;
  const BOOL ok = ReadFile(h, &f, sizeof(f), &got, nullptr);
  CloseHandle(h);
  return ok && got == sizeof(f) && std::memcmp(f.magic, "DW6GUEST", 8) == 0 && f.version == kFileVersion &&
         f.size == sizeof(f) && f.crc == SaveCrc32(&f, offsetof(GuestFile, crc));
}

bool WriteFileFrom(GuestFile f) {
  const std::wstring path = SaveFolderFile(L"save_guests.dat");
  if (path.empty()) return false;
  f.crc = SaveCrc32(&f, offsetof(GuestFile, crc));
  const std::wstring tmp = path + L".tmp";
  HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  DWORD put = 0;
  const BOOL ok = WriteFile(h, &f, sizeof(f), &put, nullptr) && put == sizeof(f) && FlushFileBuffers(h);
  CloseHandle(h);
  return ok && MoveFileExW(tmp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
}

}  // namespace

const uint8_t* Slot42Records() { return g_active ? g_records : nullptr; }

void Slot42OnNewSave(uint8_t* save) {
  if (!g_active) return;
  const auto at = reinterpret_cast<uintptr_t>(save);
  if (at == kLiveSave) {
    CopyFromLive(save);
    for (int i = 0; i < kGuestRecords; ++i)
      InitGuestRecord(GuestRecords() + i * kOfficerRecord, kStockOfficers + i);
    AcquireSRWLockExclusive(&g_lock);
    SetGuestLocks(g_staging);
    ReleaseSRWLockExclusive(&g_lock);
    RaiseGuest();
  } else if (at == kStagingSave) {
    AcquireSRWLockExclusive(&g_lock);
    ResetFile(g_staging);
    ToStock(save, g_staging);  // the constructor filled in the new "none"
    ReleaseSRWLockExclusive(&g_lock);
  }
}

void Slot42OnSaveLoaded(uint8_t* live) {
  if (!g_active) return;
  AcquireSRWLockExclusive(&g_lock);
  const int none = FromStock(live, g_staging);
  CopyFromLive(live);
  std::memcpy(GuestRecords(), g_staging.record, sizeof(g_staging.record));
  SetGuestLocks(g_staging);
  ReleaseSRWLockExclusive(&g_lock);
  RaiseGuest();
  LOG("slot42: save loaded (%d stored \"none\" values moved to %d)", none, kNoneNow);
}

void Slot42BeforeStore(uint8_t* live) {
  if (!g_active) return;
  uint8_t* at = live + kSaveRecords;
  for (uint32_t i = 0; i < kStockBytes; ++i) {
    if (at[i] == g_stock_copy[i]) continue;
    LOG("slot42: something wrote the old record of officer %u at +0x%X - that change is lost", i / kOfficerRecord,
        i % kOfficerRecord);
    break;
  }
  std::memcpy(at, g_records, kStockBytes);
  std::memcpy(g_stock_copy, g_records, kStockBytes);
}

void Slot42AfterStore(uint8_t* staging) {
  if (!g_active || reinterpret_cast<uintptr_t>(staging) != kStagingSave) return;
  AcquireSRWLockExclusive(&g_lock);
  ToStock(staging, g_staging);
  StoreGuests(g_staging);
  ReleaseSRWLockExclusive(&g_lock);
}

void Slot42OnSaveRead(uint8_t* staging) {  // worker thread
  if (!g_active) return;
  GuestFile f;
  bool present = false;
  if (!ReadFileInto(f, present)) {
    LOG("slot42: no usable save_guests.dat (%s) - the added officers start fresh", present ? "invalid" : "missing");
    ResetFile(f);
    f.record[0][kRecOpen] = present;  // it may have said that he is unlocked
  } else if (f.save_crc != SaveCrc32(staging, kSaveSize)) {
    // save.dat was changed without us (a restored backup, the game without the DLL): keep the officers'
    // progress, but not the notes about numbers inside that other save.dat.
    LOG("slot42: save.dat is not the one save_guests.dat was written with");
    std::memset(f.number, 0, sizeof(f.number));
  }
  AcquireSRWLockExclusive(&g_lock);
  g_staging = f;
  ReleaseSRWLockExclusive(&g_lock);
}

void Slot42OnSaveWritten(const uint8_t* staging) {  // worker thread
  if (!g_active) return;
  AcquireSRWLockExclusive(&g_lock);
  g_staging.save_crc = SaveCrc32(staging, kSaveSize);
  const GuestFile copy = g_staging;
  ReleaseSRWLockExclusive(&g_lock);
  if (!WriteFileFrom(copy)) LOG("slot42: writing save_guests.dat failed (%lu)", GetLastError());
}

void InstallSlot42() {
  const DW6OV_Settings& set = config::Get();
  if (!set.menghuo) {
    InstallYiJiName();
    return;
  }
  g_level50 = set.menghuo_level50 != 0;
  g_unlock_in_battle = set.menghuo_unlock_in_battle != 0;
  if (!Ps2ContentActive() || !SaveHooksInstalled()) {
    LOG("slot42: needs the PS2 content and the save hooks - not installed");
    return;
  }
  bool ok = hooks::Matches(kKingdoms, kKingdomBytes, sizeof(kKingdomBytes));
  if (!ok) LOG("slot42: the kingdom table does not match");
  for (const Site& s : kSites) {
    if (hooks::Matches(s.va, reinterpret_cast<const uint8_t*>(s.bytes), s.len)) continue;
    LOG("slot42: 0x%08X does not match", static_cast<unsigned>(s.va));
    ok = false;
  }
  if (!ok) {
    LOG("slot42: nothing patched");
    return;
  }

  ResetFile(g_staging);
  int none = 0, records = 0;
  for (const Site& s : kSites) {
    const uintptr_t at = s.va + s.off;
    if (s.kind == kNone) {
      ok &= hooks::WriteValue(at, kNoneNow);
      ++none;
    } else {
      // The code adds this displacement to the live save's address.
      const uint32_t field = *reinterpret_cast<const uint32_t*>(at) - kSaveRecords;
      ok &= hooks::WriteValue(at, static_cast<uint32_t>(reinterpret_cast<uintptr_t>(g_records) - kLiveSave + field));
      ++records;
    }
  }
  uint8_t kingdoms[sizeof(kKingdomBytes)];
  std::memcpy(kingdoms, kKingdomBytes, sizeof(kingdoms));
  for (uint8_t& k : kingdoms)
    if (k == kStockNone) k = kNoneNow;
  ok &= hooks::WriteMemory(reinterpret_cast<void*>(kKingdoms), kingdoms, sizeof(kingdoms));

  g_active = true;  // the sites are changed even if one write failed, so the save hooks must follow them
  LOG("slot42: %d officers (%d \"none\" sites, %d record sites)%s", kOfficerCount, none, records,
      ok ? "" : " - a write FAILED, restart with menghuo=0");
  if (!ok || !InstallSlot42Content()) return;
  if (g_unlock_in_battle && !InstallUnlock()) {
    LOG("menghuo: the unlock table does not match - he is there right away");
    g_unlock_in_battle = false;
  }
  LOG("menghuo: %s, %s", g_level50 ? "raised to level 50" : "own level",
      g_unlock_in_battle ? "unlocked at Han Zhong" : "there right away");
}

}  // namespace dw6::game
