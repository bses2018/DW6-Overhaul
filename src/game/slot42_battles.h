#pragma once
// Part of slot42_content.cpp: the game's own unit types behind the added officers (its rows 41, 42, ... of
// unittype.bin are officers without a face of their own: 41 Yi Ji, 42 and up in many battles).
//
// Yi Ji moves to row 331 for good, which is empty (two scenarios use its number as a mark that the game replaces). There are no more empty rows, so the others borrow one per battle: the
// lowest row of 57-325 whose number the scenario file does not hold anywhere. The row and its name are copies of the
// original's, its name picture is the original's cell, and the file's own mentions are changed to it.
//
// The interim save (save.dat, kImage) stores unit types. It gets the stock numbers, so that it does not matter
// whether it is resumed with the same added officers. Only an added officer who is played keeps his number, and
// the one who had it before then keeps the borrowed one: such a save is resumed with that officer or not at all
// (slot42.cpp hides it otherwise), and which row is borrowed follows from the scenario file alone.

constexpr int kYiJi = 331;
constexpr int kUnitTypes = 467, kNameCount = 394;
constexpr int kFirstLoan = 57, kLastLoan = 325;
constexpr uintptr_t kUnitTable = 0x0076AC28;  // int32[467][18], filled by FUN_00423f10
constexpr uintptr_t kNames = 0x0074F3C8;      // char*[394], by unit type name
using UnitRow = int32_t[18];                  // name, kingdom, voice group, model, motion set, weapon group, values

UnitRow g_stock_units[kMaxGuests];  // rows 41, 42, ... as the file has them
uint16_t g_moved[kMaxGuests];       // where the stock unit type 41 + i is in this battle, 0 = not in it
struct Loan {
  UnitRow row;
  const char* name;
} g_loans[kMaxGuests];              // what the borrowed row held

constexpr int kPictures = 0x14C;    // what FUN_005581a0 accepts
uint16_t g_name_pictures[kPictures];

UnitRow* Units() { return reinterpret_cast<UnitRow*>(kUnitTable); }
const char** Names() { return reinterpret_cast<const char**>(kNames); }

bool InPlay(int officer) {  // the officer of player 1 or 2, in the flow object
  const auto* flow = reinterpret_cast<const uint32_t*>(0x00775018 + 0x69C);
  return flow[0] == static_cast<uint32_t>(officer) || flow[1] == static_cast<uint32_t>(officer);
}
uint32_t __cdecl ToStockType(uint32_t type) {
  for (int i = 0; i < g_count; ++i)
    if (g_moved[i] && type == g_moved[i] && !InPlay(OfficerOf(i))) return OfficerOf(i);
  return type;
}
uint32_t __cdecl FromStockType(uint32_t type) {
  const uint32_t i = type - kStockOfficers;
  return i < static_cast<uint32_t>(g_count) && g_moved[i] && !InPlay(type) ? g_moved[i] : type;
}

void ReturnLoans() {
  for (int i = 1; i < kMaxGuests; ++i) {
    const int r = g_moved[i];
    if (!r) continue;
    std::memcpy(Units()[r], g_loans[i].row, sizeof(UnitRow));
    Names()[r] = g_loans[i].name;
    g_name_pictures[r] = static_cast<uint16_t>(r);
    g_moved[i] = 0;
  }
}
void Lend(int i, int r) {
  std::memcpy(g_loans[i].row, Units()[r], sizeof(UnitRow));
  g_loans[i].name = Names()[r];
  std::memcpy(Units()[r], g_stock_units[i], sizeof(UnitRow));
  Units()[r][0] = r;  // the number his name and picture are looked up by
  Names()[r] = g_stock_names[i];
  g_name_pictures[r] = static_cast<uint16_t>(OfficerOf(i));
  g_moved[i] = static_cast<uint16_t>(r);
}

// ---- scenario files ----------------------------------------------------------
// Section 1 lists 36 unit groups of 32 dwords with unit types at dwords 12, 14, ... 30; section 2 is one list of 25;
// section 5 is the event script (tools/scenario/scnfmt.py), where four actions name a unit type.
constexpr uint8_t kActionSize[][2] = {  // operation / 10, dwords
    {0, 2},   {1, 3},   {2, 6},   {3, 3},   {4, 3},  {5, 2},  {6, 2},  {7, 2},  {9, 2},  {10, 2}, {11, 2}, {12, 3},
    {13, 3},  {14, 3},  {15, 2},  {16, 2},  {17, 2}, {19, 2}, {20, 2}, {21, 4}, {22, 12}, {23, 4}, {24, 2}, {25, 3},
    {26, 4},  {27, 3},  {28, 3},  {29, 3},  {30, 5}, {31, 4}, {32, 9}, {33, 3}, {34, 4}, {35, 3}, {38, 2}, {39, 4},
    {40, 3},  {41, 2},  {42, 2},  {43, 5},  {44, 3}, {45, 3}, {46, 3}, {47, 3}, {48, 3}, {49, 3}, {50, 3}, {51, 3},
    {52, 3},  {53, 2},  {54, 2},  {55, 2},  {56, 3}, {57, 2}, {58, 1}, {59, 3}, {60, 3},
    // PS2 battles
    {62, 3},  {63, 3},  {64, 2},  {65, 4},  {66, 12}, {67, 4}, {68, 5}, {69, 4}, {70, 3}, {71, 3}, {72, 3}, {73, 2},
    {74, 2}};
uint32_t ActionSize(uint32_t op) {
  static constexpr uint8_t kLate[] = {8, 5, 4, 4, 5};  // 10000-10004
  if (op >= 10000 && op < 10005) return kLate[op - 10000];
  if (op % 10 == 0)
    for (const auto& a : kActionSize)
      if (a[0] == op / 10) return a[1];
  return 0;
}

// Calls `f` for every unit type of the event script. False if the script could not be followed to its end.
template <class F>
bool ForEventUnits(uint32_t* script, uint32_t dwords, F f) {
  if (!dwords || script[0] >= dwords) return dwords == 0;
  bool whole = true;
  for (uint32_t e = 0; e < script[0]; ++e) {
    const uint32_t at = script[1 + e] / 4;
    if (at + 8 > dwords) return false;
    for (int list = 4; list <= 6; list += 2) {  // {count, offset} of the two action lists
      uint32_t p = script[at + list + 1] / 4;
      for (uint32_t n = script[at + list]; n; --n) {
        const uint32_t op = p < dwords ? script[p] : ~0u, size = ActionSize(op);
        if (!size || p + size > dwords) {
          whole = false;
          break;
        }
        if (op == 280 || op == 460 || op == 470 || op == 590) f(script[p + 1]);
        p += size;
      }
    }
  }
  return whole;
}

void MoveUnitTypes(uint8_t* file) {
  auto* head = reinterpret_cast<const uint32_t*>(file);
  if (head[0] != 11 || head[4] != 36 * 128 || head[6] != 100) {
    LOG("slot42: unexpected scenario layout (%u sections) - unit types not moved", head[0]);
    return;
  }
  ReturnLoans();
  auto* groups = reinterpret_cast<uint32_t*>(file + head[3]);
  auto* list = reinterpret_cast<uint32_t*>(file + head[5]);
  auto* script = reinterpret_cast<uint32_t*>(file + head[11]);
  const uint32_t script_size = head[12] / 4;
  const auto each = [&](auto f) {
    for (int g = 0; g < 36; ++g)
      for (int k = 12; k <= 30; k += 2) f(groups[g * 32 + k]);
    for (int i = 0; i < 25; ++i) f(list[i]);
    return ForEventUnits(script, script_size, f);
  };

  uint32_t uses[kMaxGuests] = {};
  if (!each([&](uint32_t v) {
        if (v - kStockOfficers < kMaxGuests) ++uses[v - kStockOfficers];
      }))
    LOG("slot42: this battle's events could not be read to the end");
  bool taken[kYiJi + 1] = {};
  const auto note = [&](const uint32_t* p, uint32_t n) {
    for (; n; --n, ++p)
      if (*p <= kYiJi) taken[*p] = true;
  };
  note(groups, 36 * 32), note(list, 25), note(script, script_size);
  g_moved[0] = uses[0] ? kYiJi : 0;
  int r = kFirstLoan;
  for (int i = 1; i < g_count; ++i) {
    if (!uses[i]) continue;
    while (r <= kLastLoan && taken[r]) ++r;
    if (r > kLastLoan) {
      LOG("slot42: no unit type is free for %d", OfficerOf(i));
      break;
    }
    Lend(i, r++);
  }
  each([&](uint32_t& v) {
    const uint32_t i = v - kStockOfficers;
    if (i < static_cast<uint32_t>(g_count) && g_moved[i]) v = g_moved[i];
  });
  for (int i = 0; i < g_count; ++i)
    if (uses[i]) LOG("slot42: this battle has %s, unit type %d (%u entries moved to %d)", g_stock_names[i], OfficerOf(i), uses[i], g_moved[i]);
}

// ---- interim save --------------------------------------------------------------
void __cdecl ImageToStock(uint8_t* image) {  // FUN_00528a90 has filled it
  const auto fix = [](uint8_t* p) {
    auto& v = *reinterpret_cast<uint16_t*>(p);
    v = static_cast<uint16_t>(ToStockType(v));
  };
  for (int i = 0; i < 80; ++i) fix(image + 0x5400 + i * 0x68 + 0x1C), fix(image + 0x5400 + i * 0x68 + 0x1E);  // armies
  for (int i = 0; i < 300; ++i) fix(image + 0x7480 + i * 0x64 + 0x16);   // units
  for (int i = 0; i < 150; ++i) fix(image + 0xE9B0 + i * 0x1C + 0x14);   // persons
  for (int p = 0; p < 2; ++p)                                            // the officers each player has beaten
    for (int i = 0; i < 50; ++i) fix(image + 0xFA18 + p * 0x90 + 8 + 2 * i);
}
void Restore(uint8_t* p) {
  auto& v = *reinterpret_cast<uint32_t*>(p);
  v = FromStockType(v);
}
void __cdecl ArmyRestored(uint8_t* army) { Restore(army + 0x44), Restore(army + 0x48); }
void __cdecl UnitRestored(uint8_t* unit) { Restore(unit + 0x30); }
void __cdecl PlayerRestored(uint8_t* player) {
  auto* beaten = *reinterpret_cast<uint16_t**>(player + 0x6C);
  for (uint32_t i = 0; i < *reinterpret_cast<uint32_t*>(player + 0x74); ++i)
    beaten[i] = static_cast<uint16_t>(FromStockType(beaten[i]));
}

uintptr_t g_make_image = 0x528A90, g_restore_army = 0x425000, g_restore_unit = 0x42E820, g_restore_player = 0x430D90;
NAKED Hook_SNAPSHOT() {  // call FUN_00528a90(image)
  __asm {
    push dword ptr [esp + 4]
    call dword ptr [g_make_image]
    pushad
    push dword ptr [esp + 0x24]  // the argument again, above pushad and the return address
    call ImageToStock
    add esp, 4
    popad
    ret 4
  }
}
NAKED Hook_ARMYBACK() {  // call FUN_00425000 (EAX = army, ECX = its image)
  __asm {
    call dword ptr [g_restore_army]
    pushad
    push eax
    call ArmyRestored
    add esp, 4
    popad
    ret
  }
}
NAKED Hook_UNITBACK() {  // call FUN_0042e820 (EAX = EDI = unit, ECX = its image)
  __asm {
    call dword ptr [g_restore_unit]
    pushad
    push edi
    call UnitRestored
    add esp, 4
    popad
    ret
  }
}
NAKED Hook_PLAYERBACK() {  // call FUN_00430d90 (EAX = player, ECX = his image)
  __asm {
    call dword ptr [g_restore_player]
    pushad
    push eax
    call PlayerRestored
    add esp, 4
    popad
    ret
  }
}
NAKED Hook_PERSONBACK() {  // movzx ebx,word[esi+0x14]; imul eax,eax,0x268: a person's unit type from the image
  __asm {
    push eax
    push ecx
    push edx
    movzx ecx, word ptr [esi + 0x14]
    push ecx
    call FromStockType
    add esp, 4
    mov ebx, eax
    pop edx
    pop ecx
    pop eax
    imul eax, eax, 0x268
    ret
  }
}

NAKED Hook_NAMEPIC() {  // mov edi,eax; cmp edi,0x14B (then ja: no picture): name number -> cell of name_e.lzp
  __asm {
    mov edi, eax
    cmp edi, 0x14B
    ja done
    movzx edi, word ptr g_name_pictures[edi * 2]
  done:
    ret
  }
}
