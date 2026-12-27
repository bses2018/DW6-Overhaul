// Officer slots after the game's 41 (docs/re/character_import.md, sections 11 and 12).
//
// The game has 41 officers (0-40) and uses 41 for "nobody" (no second player, empty ranking line, nothing unlocked).
// To add officers 41 up to n - 1, "nobody" becomes n at every site together (slot42_sites.inc, kNone), in the
// kingdom table and in the three kinds of place save.dat keeps an officer number. n follows from the settings
// (g_nobody): 42 with Meng Huo alone.
//
// The officer records sit in the middle of the save object (41 x 0xA8 at +0xB58, the next field follows
// directly), so record 41 has no room there. The 42 instructions that reach the live records (kRecord) use a
// larger table here instead. That table is what the game reads and writes while it runs; the save object's own
// copy is refreshed just before each save.
//
// save.dat stays a stock file: it holds the 41 stock records and 41 for "nobody", so the game still loads it
// without this DLL. The added officers' records, and which "nobody" really was an added officer, go to
// save_guests.dat next to it: eight officers per file, 49-56 in save_guests2.dat once one of them is on. Every
// file is tied to its save.dat by a checksum of its own.
//
// Approach and most site addresses: SM5MOD (MIT, THIRD_PARTY_NOTICES.md).

#include "game/slot42.h"

#include <windows.h>

#include <cstddef>
#include <cstring>
#include <iterator>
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
uint8_t g_nobody = kStockNone;  // the engine's value now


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

// The live records.
alignas(16) uint8_t g_records[(kStockOfficers + kMaxGuests) * kOfficerRecord];

constexpr int kPerFile = 8;
constexpr int kFiles = (kGuests + kPerFile - 1) / kPerFile, kGuestRecords = kFiles * kPerFile;
constexpr const wchar_t* kFileNames[] = {L"save_guests.dat", L"save_guests2.dat"};
static_assert(kFiles <= static_cast<int>(std::size(kFileNames)) && kGuestRecords <= kMaxGuests);

// Officer numbers save.dat keeps outside the records: the newly unlocked officer, both players of the interim
// save, and the 50 lines of the Challenge ranking ({u16 score, u8 officer, u8}).
constexpr uint32_t kNumberFields[] = {0x334C, 0x335C, 0x3360};
constexpr uint32_t kRanking = 0x2BF6;
constexpr int kRankingLines = 50;
constexpr int kNumbers = 3 + kRankingLines;
constexpr int kPlayer1 = 1, kPlayer2 = 2;  // of the interim save, in that order

// 1 while there is an interim save; the main menu asks for nothing else.
constexpr uint32_t kInterim = 0x33D08;

#pragma pack(push, 1)
struct GuestFile {
  char magic[8];  // "DW6GUEST"
  uint32_t version;
  uint32_t size;
  uint32_t save_crc;           // of the save.dat written together with this file
  uint8_t number[kNumbers];    // officer behind a stored "nobody", 0 = really nobody; only valid with save_crc
  uint8_t interim;             // 1: save.dat says "no interim save", but there is one with number[1] or [2] in it
  uint8_t pad[2];
  uint8_t record[kPerFile][kOfficerRecord];
  uint32_t crc;  // of every byte before this field
};
#pragma pack(pop)
constexpr uint32_t kFileVersion = 1;

SRWLOCK g_lock = SRWLOCK_INIT;
GuestFile g_staging[kFiles] = {};  // belong to the staging buffer, which always holds stock values
bool g_active = false;

// The options (config.h), read once at start.
bool g_unlock_in_battle = false;

// Offsets in an officer record. Level counts from 0; title 153 is the last one of a normal level 50.
constexpr uint32_t kRecTitle = 0x90, kRecLevel = 0x94, kRecExp = 0x98, kRecOpen = 0xA4;
constexpr uint32_t kRecWeapon = 8;
uint32_t& Field(uint8_t* record, uint32_t off) { return *reinterpret_cast<uint32_t*>(record + off); }

// Unlocked by winning a battle target: FUN_0042c540 looks through (scenario, target) pairs, one per officer, for
// officers 0-40. The pair behind them is empty, and there is only that one: Meng Huo has it.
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

uint32_t StartWeapon(int guest) { return kGuestTable[guest].weapon_group * 3; }
bool Counted(int guest) { return kStockOfficers + guest < g_nobody; }  // the engine knows this officer

// The stock starting weapon is officer * 3. Slots without an officer have always been written with this instead:
uint32_t EmptySlotWeapon(int guest) { return 144 + 3 * guest; }

void InitGuestRecord(uint8_t* r, int guest, uint32_t weapon) {
  std::memset(r, 0, kOfficerRecord);
  StockInitRecord(r, kStockOfficers + guest);
  Field(r, kRecWeapon) = weapon;
}
void InitGuestRecord(uint8_t* r, int guest) {
  InitGuestRecord(r, guest, guest < kGuests && Counted(guest) ? StartWeapon(guest) : EmptySlotWeapon(guest));
}

// save_guests.dat has had records for eight officers from the start, with a start weapon nobody can carry in those
// that had no officer yet. Such a record gets the officer's own weapon. It is one that was never played: every
// byte up to the "unlocked" flag at +0xA4 is what the empty slot was written with. A battle changes at least the
// experience at +0x98 or the last weapon at +8, the skill screen +0.
void GiveFirstWeapon(uint8_t* r, int guest) {
  uint8_t empty[kOfficerRecord];
  InitGuestRecord(empty, guest, EmptySlotWeapon(guest));
  if (!std::memcmp(r, empty, kRecOpen)) Field(r, kRecWeapon) = StartWeapon(guest);
}

void ResetFile(GuestFile& f, int file) {
  std::memset(&f, 0, sizeof(f));
  std::memcpy(f.magic, "DW6GUEST", 8);
  f.version = kFileVersion;
  f.size = sizeof(f);
  for (int i = 0; i < kPerFile; ++i) InitGuestRecord(f.record[i], file * kPerFile + i);
}
void ResetFiles() {
  for (int i = 0; i < kFiles; ++i) ResetFile(g_staging[i], i);
}
uint8_t* Stored(int guest) { return g_staging[guest / kPerFile].record[guest % kPerFile]; }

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

// An interim save with an added officer as a player only makes sense while he is there: anything else would go on with
// somebody else in his place, and write his record over that one's.
//  - In save.dat it does not exist (kInterim 0) if he is officer 42 or later, because neither the stock game nor
//    an older version of this DLL can resume it. GuestFile::interim keeps the fact. Meng Huo's stays visible, as
//    it always was.
//  - In the live save it does not exist while his slot is off. It is not lost: g_hidden brings it back into the
//    file at the next store, unless a new interim save has taken its place.
struct Hidden {
  bool is;
  uint8_t player[2];
} g_hidden = {};

int NumberIn(int i) {  // the officer behind number i, 0 = nobody
  for (const GuestFile& f : g_staging)
    if (f.number[i]) return f.number[i];
  return 0;
}
void NoteNumber(int i, int officer) {
  const int file = (officer - kStockOfficers) / kPerFile;
  if (file >= 0 && file < kFiles) g_staging[file].number[i] = static_cast<uint8_t>(officer);
}

// Our numbers -> the stock file's. Added officers become "nobody" there and are remembered in g_staging.
void ToStock(uint8_t* save) {
  for (GuestFile& f : g_staging) {
    std::memset(f.number, 0, sizeof(f.number));
    f.interim = 0;
  }
  for (int i = 0; i < kNumbers; ++i) {
    const uint32_t v = GetNumber(save, i);
    if (v < kStockNone || v > g_nobody) continue;
    if (v != g_nobody) NoteNumber(i, v);
    SetNumber(save, i, kStockNone);
  }
  if (save[kInterim]) {
    g_hidden.is = false;
  } else if (g_hidden.is) {
    for (int p = 0; p < 2; ++p) {
      for (GuestFile& f : g_staging) f.number[kPlayer1 + p] = 0;
      if (g_hidden.player[p]) NoteNumber(kPlayer1 + p, g_hidden.player[p]);
    }
    save[kInterim] = 1;
  }
  if (save[kInterim] && (NumberIn(kPlayer1) > kStockOfficers || NumberIn(kPlayer2) > kStockOfficers)) {
    save[kInterim] = 0;
    g_staging[0].interim = 1;
  }
}

int FromStock(uint8_t* save) {
  int none = 0;
  g_hidden = {};
  const int player[2] = {NumberIn(kPlayer1), NumberIn(kPlayer2)};
  const bool later = player[0] > kStockOfficers || player[1] > kStockOfficers;  // an old DLL keeps the mark, not them
  if (save[kInterim] || (g_staging[0].interim && later)) {
    for (int p = 0; p < 2; ++p) {
      g_hidden.is |= player[p] && !Slot42GuestActive(player[p]);
      g_hidden.player[p] = static_cast<uint8_t>(player[p]);
    }
    save[kInterim] = !g_hidden.is;
    if (g_hidden.is) LOG("slot42: the interim save has officer %d and %d, who are not both there - kept, but not offered", player[0], player[1]);
  }
  for (int i = 0; i < kNumbers; ++i) {
    if (GetNumber(save, i) != kStockNone) continue;
    const int guest = NumberIn(i);
    const bool real = Slot42GuestActive(guest);
    SetNumber(save, i, real ? static_cast<uint8_t>(guest) : g_nobody);
    none += !real;
  }
  return none;
}

uint8_t* GuestRecords() { return g_records + kStockBytes; }

// Without an officer's files his slot must stay locked whatever the save says. Otherwise he is there from the start;
// Meng Huo, with menghuo_unlock_in_battle, once the file says so. Who has already been played stays.
void SetGuestLocks() {
  for (int i = 0; i < kGuestRecords; ++i) {
    uint8_t* had = Stored(i);
    if (Counted(i) && (Field(had, kRecExp) || Field(had, kRecLevel))) had[kRecOpen] = 1;
    GuestRecords()[i * kOfficerRecord + kRecOpen] =
        Slot42GuestActive(kStockOfficers + i) && (had[kRecOpen] || i > 0 || !g_unlock_in_battle);
  }
}
// The records of g_staging are the live ones now.
void TakeGuests() {
  for (int i = 0; i < kGuestRecords; ++i) {
    if (i > 0 && i < kGuests && Slot42GuestActive(kStockOfficers + i)) GiveFirstWeapon(Stored(i), i);
    std::memcpy(GuestRecords() + i * kOfficerRecord, Stored(i), kOfficerRecord);
  }
  SetGuestLocks();
}

void StoreGuests() {
  for (int i = 0; i < kGuestRecords; ++i) {
    uint8_t* to = Stored(i);
    const uint8_t had = to[kRecOpen];
    std::memcpy(to, GuestRecords() + i * kOfficerRecord, kOfficerRecord);
    to[kRecOpen] |= had;  // locked now only for lack of his files
  }
}

// Verified and written only for menghuo_unlock_in_battle. The popup and the commit already know officer 41.
bool InstallUnlock() {
  const uintptr_t last = kUnlockPairs + 2 * (kStockOfficers - 1);
  return hooks::Matches(last, kUnlockWas, sizeof(kUnlockWas)) &&
         hooks::Matches(kUnlockLoop, kUnlockLoopWas, sizeof(kUnlockLoopWas)) &&
         hooks::WriteMemory(reinterpret_cast<void*>(last + 2), kMengHuoPair, sizeof(kMengHuoPair)) &&
         hooks::WriteValue(kUnlockLoop + 2, static_cast<uint8_t>(kStockOfficers));
}

bool ReadFileInto(GuestFile& f, int file, bool& present) {
  present = false;
  const std::wstring path = SaveFolderFile(kFileNames[file]);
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

// The second file only with an officer in it who is on, or once it is there: then it stays with its save.dat.
bool Wanted(int file) {
  if (file == 0 || Slot42LastOfficer() >= kStockOfficers + file * kPerFile) return true;
  const std::wstring path = SaveFolderFile(kFileNames[file]);
  return !path.empty() && GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES;
}

bool WriteFileFrom(GuestFile f, int file) {
  const std::wstring path = SaveFolderFile(kFileNames[file]);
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
    for (int i = 0; i < kMaxGuests; ++i) InitGuestRecord(GuestRecords() + i * kOfficerRecord, i);
    AcquireSRWLockExclusive(&g_lock);
    g_hidden = {};
    SetGuestLocks();
    ReleaseSRWLockExclusive(&g_lock);
  } else if (at == kStagingSave) {
    AcquireSRWLockExclusive(&g_lock);
    ResetFiles();
    g_hidden = {};
    ToStock(save);  // the constructor filled in the new "nobody"
    ReleaseSRWLockExclusive(&g_lock);
  }
}

void Slot42OnSaveLoaded(uint8_t* live) {
  if (!g_active) return;
  AcquireSRWLockExclusive(&g_lock);
  const int none = FromStock(live);
  CopyFromLive(live);
  TakeGuests();
  ReleaseSRWLockExclusive(&g_lock);
  LOG("slot42: save loaded (%d stored \"nobody\" values moved to %d)", none, g_nobody);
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
  ToStock(staging);
  StoreGuests();
  ReleaseSRWLockExclusive(&g_lock);
}

void Slot42OnSaveRead(uint8_t* staging) {  // worker thread
  if (!g_active) return;
  const uint32_t crc = SaveCrc32(staging, kSaveSize);
  static GuestFile read[kFiles];
  for (int i = 0; i < kFiles; ++i) {
    GuestFile& f = read[i];
    bool present = false;
    if (!ReadFileInto(f, i, present)) {
      if (present || Wanted(i))
        LOG("slot42: no usable %ls (%s) - its officers start fresh", kFileNames[i], present ? "invalid" : "missing");
      ResetFile(f, i);
      if (i == 0) f.record[0][kRecOpen] = present;  // it may have said that Meng Huo is unlocked
    } else if (f.save_crc != crc) {
      // save.dat was changed without us (a restored backup, the game without the DLL): keep the officers'
      // progress, but not the notes about numbers inside that other save.dat.
      LOG("slot42: save.dat is not the one %ls was written with", kFileNames[i]);
      std::memset(f.number, 0, sizeof(f.number));
      f.interim = 0;
    }
  }
  AcquireSRWLockExclusive(&g_lock);
  std::memcpy(g_staging, read, sizeof(g_staging));
  ReleaseSRWLockExclusive(&g_lock);
}

void Slot42OnSaveWritten(const uint8_t* staging) {  // worker thread
  if (!g_active) return;
  static GuestFile copy[kFiles];
  AcquireSRWLockExclusive(&g_lock);
  const uint32_t crc = SaveCrc32(staging, kSaveSize);
  for (GuestFile& f : g_staging) f.save_crc = crc;
  std::memcpy(copy, g_staging, sizeof(copy));
  ReleaseSRWLockExclusive(&g_lock);
  for (int i = 0; i < kFiles; ++i)
    if (Wanted(i) && !WriteFileFrom(copy[i], i)) LOG("slot42: writing %ls failed (%lu)", kFileNames[i], GetLastError());
}

void InstallSlot42() {
  const DW6OV_Settings& set = config::Get();
  uint32_t guests = 0;
  for (int i = 0; i < kGuests; ++i) guests |= (set.*kGuestTable[i].setting ? 1u : 0u) << i;
  // Meng Huo's slot has always been counted without his files too. Later ones are not: their number is a unit type of
  // many battles until slot42_battles.h has moved it.
  guests = (guests & 1) | Slot42GuestsInstalled(guests & ~1u);
  struct OnReturn {  // does nothing if a slot is on
    bool yi_ji;
    ~OnReturn() { if (yi_ji) InstallYiJiName(); }
  } on_return{!(guests & 1)};
  if (!guests) return;
  g_unlock_in_battle = set.menghuo_unlock_in_battle != 0;
  if (!SaveHooksInstalled()) {
    LOG("slot42: needs the save hooks - not installed");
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
  if (!InstallOfficerSites()) {
    LOG("slot42: the hooks shared with the PS2 content are not there - not installed");
    return;
  }

  g_nobody = static_cast<uint8_t>(NobodyFor(guests));
  ResetFiles();
  int none = 0, records = 0;
  for (const Site& s : kSites) {
    const uintptr_t at = s.va + s.off;
    if (s.kind == kNone) {
      ok &= hooks::WriteValue(at, g_nobody);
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
    if (k == kStockNone) k = g_nobody;
  ok &= hooks::WriteMemory(reinterpret_cast<void*>(kKingdoms), kingdoms, sizeof(kingdoms));

  g_active = true;  // the sites are changed even if one write failed, so the save hooks must follow them
  LOG("slot42: %d officers (%d \"nobody\" sites, %d record sites)%s", g_nobody, none, records,
      ok ? "" : " - a write FAILED, restart with menghuo=0 and orochi=0");
  if (!ok || !InstallSlot42Content(guests)) return;
  if (!Slot42GuestActive(kStockOfficers)) return;
  if (g_unlock_in_battle && !InstallUnlock()) {
    LOG("menghuo: the unlock table does not match - he is there right away");
    g_unlock_in_battle = false;
  }
  LOG("menghuo: %s", g_unlock_in_battle ? "unlocked at Han Zhong" : "there right away");
}

}  // namespace dw6::game
