#include "game/guest_bullets.h"

#include <windows.h>

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iterator>
#include <vector>

#include "core/hooks.h"
#include "core/log.h"

// The layouts, the code read for this and the places that were looked at: docs/re/guest_bullets.md.

namespace dw6::game {
namespace {

constexpr uint32_t kRow = 0x60, kMaxRows = 64, kMaxGuests = 16;
constexpr uint32_t kStockRows = 256;
constexpr uint32_t kFirstOwn = kStockRows + 1;  // 256 means "weapon blow" in a hit and "none" elsewhere
constexpr uint32_t kEntry = 0x61D;              // BulletData.bin
constexpr uint32_t kArchive = 0x775808;

// ---- the file --------------------------------------------------------------------------------------------------
struct FileRow {
  uint8_t number, zero;
  uint16_t start;   // radius that the growth begins with; needs flag 3
  uint16_t effect;  // number of the effect, 0: what the row says
  uint16_t zero2;
  uint8_t data[kRow];
};
struct File {
  char magic[4];  // "DWBT"
  uint16_t version, count;
  FileRow rows[kMaxRows];
};
static_assert(sizeof(FileRow) == 0x68 && offsetof(File, rows) == 8);

constexpr struct { uint8_t at, lo, hi; } kSeen[] = {
#include "game/guest_bullets.inc"
};

// Places in a row that the game only calculates with; every other one must hold a value that its own data has there.
enum : uint32_t { kLife = 0x0E, kPower = 0x0F, kFlags = 0x40, kGrowth = 0x44, kSpeed = 0x49, kNext = 0x4E, kModel = 0x50, kEffect = 0x51,
                  kScale = 0x52, kPierce = 0x53 };
constexpr uint32_t kOnGround = 1u << 0, kGrows = 1u << 3, kNoHit = 1u << 4, kHasNext = 1u << 16, kEffectEnds = 1u << 18;
constexpr uint32_t kFirstEffect = 0x7C, kEffects = 0xA7, kMaxRadius = 2000;
constexpr uint8_t kInHand = 0xFE, kNoModel = 0xFF;  // at kModel: what he holds in his right hand flies, or nothing is seen
// Effect slots below 0x7C that the game never fills and never names.  A row of its own table cannot reach them; an own row
// has kEffects + the place in this list, and Hook_Effect makes the number of it.
constexpr int32_t kLowEffects[] = {99, 102, 105, 107, 112, 113,
                                    23, 27, 29, 31, 34, 40, 51, 52, 101, 106, 122};
constexpr uint32_t kLowCount = static_cast<uint32_t>(std::size(kLowEffects));

uint32_t U16(const uint8_t* p) { return p[0] | p[1] << 8; }
uint32_t U32(const uint8_t* p) { return U16(p) | U16(p + 2) << 16; }

bool GoodRow(const uint8_t* r) {
  for (uint32_t at = 0; at < kRow; ++at) {
    bool rule = false, good = false;
    for (const auto& s : kSeen)
      if (s.at == at) rule = true, good |= r[at] >= s.lo && r[at] <= s.hi;
    if (rule && !good) return false;
  }
  return r[kLife] >= 1 && r[kLife] <= 254 &&  // 0 could start the following bullet without end, 255 is 10,000 frames
         !(U32(r + kFlags) >> 22) && U16(r + kGrowth) <= kMaxRadius && U16(r + kGrowth + 2) <= kMaxRadius && r[kScale] >= 1 &&
         (r[kModel] == kNoModel || r[kModel] == kInHand) &&  // the models of the game's bullets are not there in every battle
         (r[kEffect] < kEffects || r[kEffect] == 0xFF);
}

const char* Load(const std::wstring& path, File* f) {
  std::ifstream in(path, std::ios::binary);
  if (!in) return "cannot be read";
  std::memset(f, 0, sizeof *f);
  in.read(reinterpret_cast<char*>(f), sizeof *f);
  const auto size = static_cast<uint32_t>(in.gcount());
  if (size < offsetof(File, rows) || std::memcmp(f->magic, "DWBT", 4) || f->version != 1) return "is not a bullet file";
  if (f->count < 1 || f->count > kMaxRows || size != offsetof(File, rows) + f->count * sizeof(FileRow) ||
      in.peek() != std::ifstream::traits_type::eof())
    return "does not have the size it should have";
  int place[kStockRows];
  std::fill(std::begin(place), std::end(place), -1);
  for (int i = 0; i < f->count; ++i) {
    FileRow& r = f->rows[i];
    if (r.number == 0xFF || r.zero || r.zero2 || (i && r.number <= f->rows[i - 1].number))
      return "has wrong row numbers";
    if (!GoodRow(r.data)) return "has a row with values that the game does not know";
    if (r.start > kMaxRadius || (r.start && !(U32(r.data + kFlags) & kGrows))) return "has a start radius that is not possible";
    if (r.effect) {
      const auto low = static_cast<uint32_t>(std::find(kLowEffects, std::end(kLowEffects), r.effect) - kLowEffects);
      if (low == kLowCount && (r.effect < kFirstEffect || r.effect >= kFirstEffect + kEffects))
        return "names an effect that does not exist";
      r.data[kEffect] = static_cast<uint8_t>(low < kLowCount ? kEffects + low : r.effect - kFirstEffect);
    }
    place[r.number] = i;
  }
  for (int i = 0; i < f->count; ++i)
    for (int at = i, steps = 0; at >= 0 && (U32(f->rows[at].data + kFlags) & kHasNext); at = place[f->rows[at].data[kNext]])
      if (++steps > f->count) return "has rows that follow each other without end";
  return nullptr;
}

// ---- the rows ----------------------------------------------------------------------------------------------------
struct Guest {
  int motion_set;
  int16_t own[kStockRows];  // number in the attack -> index in g_rows, or -1
};
struct OwnRow {
  uint8_t data[kRow];
};
Guest g_guests[kMaxGuests];
int g_guest_count = 0;
std::vector<OwnRow> g_rows;
std::vector<uint8_t> g_owner;   // of each row, index in g_guests
std::vector<uint16_t> g_start;  // of each row, start radius
std::vector<bool> g_in_hand;    // of each row, kInHand in the file; the row itself holds kNoModel until somebody throws

// The tables of ours that the game may still have.  The game's objects hold one each, two at the most.
struct Table {
  const uint8_t* data;
  uint32_t first, count;  // number and count of the own rows in it
};
Table g_tables[4];
int g_next_table = 0;

uint8_t* Resources() {
  const uint32_t a = *reinterpret_cast<const uint32_t*>(0x75C4BC), b = *reinterpret_cast<const uint32_t*>(0x75C4D0);
  const uint32_t manager = a ? a : b;
  return manager ? *reinterpret_cast<uint8_t**>(manager + 4) : nullptr;
}

const Table* CurrentTable() {
  const uint8_t* res = Resources();
  const uint8_t* data = res ? *reinterpret_cast<uint8_t* const*>(res + 0xA0) : nullptr;
  if (!data) return nullptr;
  for (const Table& t : g_tables)
    if (t.data == data) return &t;
  return nullptr;
}

int Number(const Table& t, const Guest& g, int byte) {
  const int i = g.own[byte];
  return i >= 0 && static_cast<uint32_t>(i) < t.count ? static_cast<int>(t.first) + i : byte;
}

// The guest whose motion data `actor` uses at the moment.  Not by actor+0xC: the set there and the data can differ.
const Guest* GuestOf(void* actor) {
  const auto motion = reinterpret_cast<uint32_t(__fastcall*)(void*)>(0x4E1D40)(actor);
  const uint8_t* res = Resources();
  if (!motion || !res) return nullptr;
  const int count = *reinterpret_cast<const int*>(res + 0x2C);
  const auto* bank = *reinterpret_cast<const uint32_t* const*>(res + 0x34);
  if (!bank) return nullptr;
  for (int i = 0; i < count; ++i, bank += 3) {
    if (bank[0] != motion) continue;
    for (int g = 0; g < g_guest_count; ++g)
      if (g_guests[g].motion_set == static_cast<int>(bank[1])) return &g_guests[g];
    return nullptr;
  }
  return nullptr;
}

// The number of the model in the right hand of `actor`.  It is loaded, because he holds it.
uint8_t ModelInHand(const void* actor) {
  const uint8_t* weapon = *reinterpret_cast<uint8_t* const*>(static_cast<const uint8_t*>(actor) + 0x264);
  if (!weapon || !*reinterpret_cast<const uint32_t*>(weapon + 4)) return kNoModel;  // empty hand, or a model that was not found
  const uint8_t model = weapon[10];
  // As bullets the game treats these in a way of their own (0x507295, 0x57FE90); from 0xC0 on a number has several models.
  for (const int special : {0xA2, 0xAE, 0xB1, 0xBA, 0xBD})
    if (model == special) return kNoModel;
  return model < 0xC0 ? model : kNoModel;
}

// An attack of `actor` names row `byte`: the number of the row to use.
int __fastcall Translate(void* actor, int byte) {
  const Table* t = CurrentTable();
  const Guest* g = t ? GuestOf(actor) : nullptr;
  if (!g) return byte;
  const int number = Number(*t, *g, byte);
  // The game looks at the row when the bullet is seen for the first time, one or two frames from now, and then keeps the model.
  if (number >= static_cast<int>(t->first) && g_in_hand[number - t->first])
    const_cast<uint8_t*>(t->data)[number * kRow + kModel] = ModelInHand(actor);
  return number;
}

// The bullet of row `number` ends; `byte` is the row that follows, 0x100 = none.  -1 = none.
int __fastcall Follow(int number, int byte) {
  if (byte < 0 || byte >= static_cast<int>(kStockRows)) return -1;
  const Table* t = CurrentTable();
  if (!t || number < static_cast<int>(t->first) || number >= static_cast<int>(t->first + t->count)) return byte;
  return Number(*t, g_guests[g_owner[number - t->first]], byte);
}

// Start radius of row `number`, 0 for the game's.
int __fastcall StartRadius(int number) {
  const Table* t = CurrentTable();
  if (!t || number < static_cast<int>(t->first) || number >= static_cast<int>(t->first + t->count)) return 0;
  return g_start[number - t->first];
}

// An own row that lies still, hits nobody and carries its effect is only a picture.  If the officer still has one of the same row, that
// one lives on from the beginning at his present place, and no new one is made: a picture that he renews in time goes on
// without a restart.  `args`: those of the maker; nobody uses what it returns.
constexpr int kOfficers = 0x96;
bool __fastcall Renew(const uint32_t* args, int number) {
  const uint8_t* list = reinterpret_cast<const uint8_t*>(args[0]);
  const int officer = static_cast<int16_t>(args[3]);
  const Table* t = CurrentTable();
  if (!t || officer < 0 || officer >= kOfficers || number < static_cast<int>(t->first) || number >= static_cast<int>(t->first + t->count))
    return false;
  const uint8_t* row = t->data + number * kRow;
  if ((U32(row + kFlags) & (kNoHit | kEffectEnds)) != (kNoHit | kEffectEnds)) return false;
  if (row[kSpeed]) return false;  // it flies away: each attack sends its own, in its own direction
  auto* const* active = reinterpret_cast<uint8_t* const*>(list + 0x3CF4);
  for (int i = 0; i < 100 && active[i]; ++i) {
    uint8_t* b = active[i];
    if (*reinterpret_cast<uint16_t*>(b + 0x74) != number || *reinterpret_cast<int16_t*>(b + 0x78) != officer) continue;
    *reinterpret_cast<uint32_t*>(b + 0x6C) = 0;  // its age, 0.0f
    for (int k : {0, 1, 2})
      if (k != 1 || !(U32(row + kFlags) & kOnGround))  // the game has put its height on the ground
        reinterpret_cast<uint32_t*>(b)[k] = args[12 + k];
    return true;
  }
  return false;
}

// ---- a picture that carries him while he runs ------------------------------------------------------------------------
// The records of the run cannot name a bullet: only attacks have a record for that.  If a guest has a row with this number, his
// feet get it in every frame of the actions below while they are off the ground, and Renew makes one picture of all of them.
// It stays behind when he leaps off or lands, for as long as the life of the row.  docs/re/guest_bullets.md
constexpr int kRunPicture = 254;
constexpr float kLowest = 28.0f, kHighest = 76.0f;  // of the lower ankle above the officer's place on the ground; 12 when he stands

void __fastcall RunPicture(const uint8_t* actor, uint8_t* body, const uint8_t* hits) {
  const int action = *reinterpret_cast<const int16_t*>(actor + 0x58);
  if (!((action >= 1 && action <= 6) || action == 0x15D || action == 0x15E || action == 0x160 || action == 0x161)) return;
  const int officer = *reinterpret_cast<const int16_t*>(actor + 0x38);
  if (officer < 0 || officer >= kOfficers) return;  // Renew would not find his picture again: one more in every frame
  const Table* t = CurrentTable();
  const Guest* g = t ? GuestOf(const_cast<uint8_t*>(actor)) : nullptr;
  if (!g || g->own[kRunPicture] < 0) return;
  const auto joint = reinterpret_cast<const float*(__fastcall*)(int, void*)>(0x413CB0);  // matrix in the world, place at [12]
  const float *a = joint(15, body), *b = joint(16, body), *at = reinterpret_cast<const float*>(actor + 0x14);
  const float low = a[13] < b[13] ? a[13] : b[13], over = low - at[1];
  if (!(over >= kLowest && over <= kHighest)) return;
  const float place[4] = {(a[12] + b[12]) * 0.5f, low, (a[14] + b[14]) * 0.5f, 1.0f}, ahead[4] = {0.0f, 0.0f, 1.0f, 1.0f};
  uint32_t args[28] = {};  // as FUN_0051f600 fills them, for a bullet that hits nobody
  const uint8_t* holder = *reinterpret_cast<uint8_t* const*>(hits + 0x10);
  args[0] = *reinterpret_cast<const uint32_t*>(holder + 0x10);
  args[1] = static_cast<uint32_t>(Number(*t, *g, kRunPicture));
  args[3] = static_cast<uint32_t>(officer);
  args[5] = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(actor + 0x3B));
  args[6] = 3, args[8] = ~0u;
  std::memcpy(args + 12, place, 16);
  std::memcpy(args + 16, at, 16);
  std::memcpy(args + 20, ahead, 16);
  __asm {
    lea esi, args
    sub esp, 0x60  // FUN_004fae90 takes 24 of them and removes them itself
    mov edi, esp
    mov ecx, 24
    cld
    rep movsd
    mov eax, 0x4FAE90
    call eax
  }
}

// ---- the table -----------------------------------------------------------------------------------------------------
__declspec(naked) void* __fastcall HeapAlloc16(uint32_t /*size*/) {  // the game's heap, 0 = no room
  __asm {
    push ebx
    push esi
    push edi
    mov edi, ecx
    mov eax, 0x403120
    call eax
    mov ecx, eax
    push 16
    mov eax, edi
    mov edx, 0x402F50
    call edx
    pop edi
    pop esi
    pop ebx
    ret
  }
}

using ReadEntry = uint8_t*(__fastcall*)(void* archive, void*, uint32_t id, void* to, uint32_t offset, uint32_t max);

uint8_t* LongTable(void* archive, ReadEntry read) {
  const uint32_t size = *reinterpret_cast<const uint32_t*>(kArchive + 0x240 + kEntry * 0x14);  // of the loose file, too
  const auto count = static_cast<uint32_t>(g_rows.size());
  const uint32_t first = (std::max)(kFirstOwn, size / kRow + (size % kRow != 0));
  if (!size || first + count > 0x7FFF) return nullptr;  // the game holds the number in 16 bits with a sign
  auto* data = static_cast<uint8_t*>(HeapAlloc16((first + count) * kRow));
  if (!data) return nullptr;
  std::memset(data, 0, (first + count) * kRow);
  if (!read(archive, nullptr, kEntry, data, 0, 0)) {
    reinterpret_cast<void(__cdecl*)(void*)>(0x4E7BA0)(data);
    return nullptr;
  }
  std::memcpy(data + first * kRow, g_rows.data(), count * kRow);
  for (Table& t : g_tables)
    if (t.data == data) t = {};
  g_tables[g_next_table] = {data, first, count};
  g_next_table = (g_next_table + 1) % static_cast<int>(std::size(g_tables));
  return data;
}

// In place of the archive read in FUN_004ef6d0; the game frees the block like its own.
uint8_t* __fastcall LoadTable(void* archive, void*, uint32_t id, void* to, uint32_t offset, uint32_t max) {
  const auto read = reinterpret_cast<ReadEntry>(0x402270);
  if (uint8_t* data = LongTable(archive, read)) return data;
  LOG("guest bullets: the own rows could not be loaded, the game's rows are used in this battle");
  uint8_t* data = read(archive, nullptr, id, to, offset, max);
  for (Table& t : g_tables)
    if (t.data == data) t = {};
  return data;
}

// ---- hooks -------------------------------------------------------------------------------------------------------
// The hooks keep the general registers only: CMakeLists.txt keeps SSE out of the C++ of this file.  Only RunPicture calculates
// with floats, at a call where the coprocessor holds nothing.
const uint32_t kBackA = 0x51E39C, kBackB = 0x51F692, kBackBHorse = 0x51F68D, kFollowGo = 0x4FB172, kFollowNone = 0x4FB28F,
               kBackRadius = 0x4FB4CE, kMake = 0x4FBFD0, kEffectGo = 0x4FC1D5, kEffectNone = 0x4FC226;

// FUN_0051e240: EBX = actor, AL = row of the attack; ECX = row, EAX = [esp+0x54]
__declspec(naked) void Hook_SpawnA() {
  __asm {
    pushad
    movzx edx, al
    mov ecx, ebx
    call Translate
    mov [esp + 0x18], eax  // ecx
    popad
    mov eax, [esp + 0x54]
    jmp dword ptr [kBackA]
  }
}

// FUN_0051f600: ESI = actor, AL = row of the attack, DL bit 0 = on a horse; EBP = row
__declspec(naked) void Hook_SpawnB() {
  __asm {
    pushad
    movzx edx, al
    mov ecx, esi
    call Translate
    mov [esp + 8], eax  // ebp
    popad
    test dl, 1
    jne horse
    jmp dword ptr [kBackB]
  horse:
    jmp dword ptr [kBackBHorse]
  }
}

// FUN_004fb0e0: EBX = bullet that ends, EDI = row that follows
__declspec(naked) void Hook_Follow() {
  __asm {
    pushad
    movzx ecx, word ptr [ebx + 0x74]
    mov edx, edi
    call Follow
    test eax, eax
    jl none
    mov [esp], eax  // edi
    popad
    jmp dword ptr [kFollowGo]
  none:
    popad
    jmp dword ptr [kFollowNone]
  }
}

// FUN_004fb460, the hit test, only for rows with flag 3: EBX = bullet, XMM0 = age x growth (double); XMM3 = [esp+0x1C] =
// radius.  Nothing else is alive in the registers of the coprocessor and SSE here.
__declspec(naked) void Hook_Radius() {
  __asm {
    cvtpd2ps xmm3, xmm0
    movss [esp + 0x1C], xmm3
    pushad
    movzx ecx, word ptr [ebx + 0x74]
    call StartRadius
    movss xmm3, [esp + 0x3C]
    test eax, eax
    je done
    cvtsi2ss xmm0, eax
    addss xmm3, xmm0
    movss [esp + 0x3C], xmm3
  done:
    popad
    jmp dword ptr [kBackRadius]
  }
}

// FUN_004fae90, the call of the maker FUN_004fbfd0: EDI = row; 28 arguments, 1 = list, 4 = officer, 13-16 = place
__declspec(naked) void Hook_Make() {
  __asm {
    pushad
    lea ecx, [esp + 0x24]
    mov edx, edi
    call Renew
    test al, al
    popad
    jne renewed
    jmp dword ptr [kMake]
  renewed:
    ret 0x70
  }
}

// FUN_0051c060, once for each officer and tick, in place of its two calls of FUN_0051ff50: EAX = ESI = actor, ECX = EDI = body,
// EBX = the hits of this tick
const uint32_t kChannels = 0x51FF50;
__declspec(naked) void Hook_Run() {
  __asm {
    pushad
    push ebx
    mov ecx, esi
    mov edx, edi
    call RunPicture
    popad
    jmp dword ptr [kChannels]
  }
}

// FUN_004fc1b0, a new bullet gets its effect: EAX = row; ECX = effect - 0x7C, EDX is free
__declspec(naked) void Hook_Effect() {
  __asm {
    movzx ecx, byte ptr [eax + 0x51]
    cmp ecx, kEffects
    jb go
    sub ecx, kEffects
    cmp ecx, kLowCount
    jae none
    mov ecx, dword ptr [kLowEffects + ecx * 4]
    sub ecx, kFirstEffect
  go:
    jmp dword ptr [kEffectGo]
  none:
    jmp dword ptr [kEffectNone]
  }
}

// FUN_0050c090: `cmp ax,0x100; jge` lets only bullets below 256 through; now everything but 256 itself.
const uint8_t kNotWeapon = 0x74;

struct Patch {
  uint32_t va;
  uint8_t old[20];
  uint32_t check, len;  // bytes compared, bytes replaced
  void* fn;             // null: kNotWeapon
  uint8_t code;
};
const Patch kPatches[] = {
    {0x4EF73F, {0xE8, 0x2C, 0x2B, 0xF1, 0xFF}, 5, 5, reinterpret_cast<void*>(LoadTable), 0xE8},
    {0x51E395, {0x0F, 0xB6, 0xC8, 0x8B, 0x44, 0x24, 0x54}, 7, 7, reinterpret_cast<void*>(Hook_SpawnA), 0xE9},
    {0x51F688, {0x0F, 0xB6, 0xE8, 0x74, 0x05}, 5, 5, reinterpret_cast<void*>(Hook_SpawnB), 0xE9},
    {0x4FB15E,
     {0x85, 0xFF, 0x0F, 0x8C, 0x29, 0x01, 0, 0, 0x81, 0xFF, 0, 0x01, 0, 0, 0x0F, 0x8D, 0x1D, 0x01, 0, 0},
     20, 8, reinterpret_cast<void*>(Hook_Follow), 0xE9},
    {0x50C2B8, {0x7D, 0x73}, 2, 1, nullptr, kNotWeapon},
};
// By itself: without it the rows grow from 0.
const Patch kRadius = {0x4FB4C4, {0x66, 0x0F, 0x5A, 0xD8, 0xF3, 0x0F, 0x11, 0x5C, 0x24, 0x1C}, 10, 10,
                       reinterpret_cast<void*>(Hook_Radius), 0xE9};
// By itself, too: without it each picture is a new one.
const Patch kPicture = {0x4FB0D1, {0xE8, 0xFA, 0x0E, 0x00, 0x00}, 5, 5, reinterpret_cast<void*>(Hook_Make), 0xE8};
// By itself, too: without it the effects of the low slots do not show.
const Patch kLow = {0x4FC1C9, {0x0F, 0xB6, 0x48, 0x51, 0x81, 0xF9, 0xA7, 0, 0, 0, 0x7D, 0x51}, 12, 10,
                    reinterpret_cast<void*>(Hook_Effect), 0xE9};
// By themselves, too: without them nothing carries him.  The bytes in front of the calls are compared as well.
const Patch kRun[] = {{0x51C17B, {0xE8, 0xD0, 0x3D, 0x00, 0x00, 0xF3, 0x0F, 0x10, 0x05}, 9, 5, reinterpret_cast<void*>(Hook_Run), 0xE8},
                      {0x51C222, {0xE8, 0x29, 0x3D, 0x00, 0x00, 0x8B, 0x7F, 0x6C}, 8, 5, reinterpret_cast<void*>(Hook_Run), 0xE8}};
bool g_hooked = false;

bool KnownGame() {
  if (g_hooked) return true;
  static const uint8_t kCompare[] = {0x66, 0x3D, 0x00, 0x01, 0xBE, 0x98, 0xFC, 0x71, 0x00};
  bool ok = hooks::Matches(0x50C2AF, kCompare, sizeof kCompare);
  for (const Patch& p : kPatches) ok &= hooks::Matches(p.va, p.old, p.check);
  return ok;
}

bool Write(const Patch& p) {
  uint8_t code[20];
  std::memset(code, 0x90, sizeof code);
  code[0] = p.code;
  if (p.fn) {
    const uint32_t rel = static_cast<uint32_t>(reinterpret_cast<uintptr_t>(p.fn)) - (p.va + 5);
    std::memcpy(code + 1, &rel, 4);
  }
  return hooks::WriteMemory(reinterpret_cast<void*>(static_cast<uintptr_t>(p.va)), code, p.len);
}

bool Hook() {
  if (g_hooked) return true;
  if (!KnownGame()) return false;
  bool ok = true;
  for (const Patch& p : kPatches) ok = ok && Write(p);
  if (!ok)  // all or nothing
    for (const Patch& p : kPatches) hooks::WriteMemory(reinterpret_cast<void*>(static_cast<uintptr_t>(p.va)), p.old, p.len);
  if (ok && (!hooks::Matches(kRadius.va, kRadius.old, kRadius.check) || !Write(kRadius)))
    LOG("guest bullets: 0x%X does not match - growing rows begin with radius 0", static_cast<unsigned>(kRadius.va));
  if (ok && (!hooks::Matches(kPicture.va, kPicture.old, kPicture.check) || !Write(kPicture)))
    LOG("guest bullets: 0x%X does not match - long pictures restart", static_cast<unsigned>(kPicture.va));
  if (ok && (!hooks::Matches(kLow.va, kLow.old, kLow.check) || !Write(kLow)))
    LOG("guest bullets: 0x%X does not match - some effects do not show", static_cast<unsigned>(kLow.va));
  static const uint8_t kBefore[] = {0x8B, 0xCF, 0x8B, 0xC6};  // mov ecx,edi; mov eax,esi
  for (const Patch& p : kRun)
    if (ok && (!hooks::Matches(p.va, p.old, p.check) || !hooks::Matches(p.va - 4, kBefore, sizeof kBefore) || !Write(p)))
      LOG("guest bullets: 0x%X does not match - no picture under a guest who runs", static_cast<unsigned>(p.va));
  return g_hooked = ok;
}

}  // namespace

const char* CheckGuestBullets(const std::wstring& path, bool needed) {
  if (GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) return needed ? "is missing" : nullptr;
  static File f;
  if (const char* why = Load(path, &f)) return why;
  return KnownGame() ? nullptr : "does not go with this version of the game";
}

bool AddGuestBullets(int motion_set, const std::wstring& path) {
  if (GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) return true;
  static File f;
  const char* why = Load(path, &f);
  if (!why && g_guest_count == static_cast<int>(kMaxGuests)) why = "is one too many";
  if (!why && !Hook()) why = "does not go with this version of the game";
  if (why) {
    LOG("guest bullets: %ls %s", path.c_str(), why);
    return false;
  }
  Guest& g = g_guests[g_guest_count];
  g.motion_set = motion_set;
  std::fill(std::begin(g.own), std::end(g.own), static_cast<int16_t>(-1));
  for (int i = 0; i < f.count; ++i) {
    g.own[f.rows[i].number] = static_cast<int16_t>(g_rows.size());
    OwnRow row;
    std::memcpy(row.data, f.rows[i].data, kRow);
    g_rows.push_back(row);
    g_owner.push_back(static_cast<uint8_t>(g_guest_count));
    g_start.push_back(f.rows[i].start);
    g_in_hand.push_back(row.data[kModel] == kInHand);
    if (g_in_hand.back()) g_rows.back().data[kModel] = kNoModel;
  }
  ++g_guest_count;
  LOG("guest bullets: motion set %d has %d own rows", motion_set, f.count);
  return true;
}

}  // namespace dw6::game
