// Part of slot42_test.cpp, /DDW6OV_TEST_NO_PS2: the hooks of ps2content.cpp that the added officers get without the PS2 content.
//
// The save goes through the detoured functions and the five patched copies here, so every other part of the test uses them too.

// FUN_00610830 and FUN_00610880 read and write the real save.dat: here they only return a result.
static int g_save_result = 0;
static __declspec(naked) void SaveFileStub() {
  __asm {
    mov eax, g_save_result
    ret
  }
}
static bool SaveFileDetour(void* target, void* detour, void** original) {
  auto* at = static_cast<uint8_t*>(target);
  at[0] = 0xE9;
  *reinterpret_cast<uint32_t*>(at + 1) = reinterpret_cast<uint32_t>(detour) - reinterpret_cast<uint32_t>(at) - 5;
  *original = reinterpret_cast<void*>(&SaveFileStub);
  return true;
}
static int CallSaveFile(uint32_t function, int result) {
  if (*reinterpret_cast<uint8_t*>(static_cast<uintptr_t>(function)) != 0xE9) return 0;  // nobody is there, nothing is hooked
  g_save_result = result;
  return reinterpret_cast<int(__cdecl*)()>(static_cast<uintptr_t>(function))();
}

// What a `call` at `at` calls.
static uint32_t Target(uint32_t at) { return at + 5 + *reinterpret_cast<uint32_t*>(static_cast<uintptr_t>(at + 1)); }
// The live save to staging, by each of the five calls in turn.
constexpr uint32_t kStoreCalls[] = {0x5A5A69, 0x5ACC06, 0x5D0A0F, 0x5FBCBF, 0x60A445}, kStockCopy = 0x6AE490;
static void CopyAtSite(uint8_t* to, const uint8_t* from, size_t n) {
  static int turn = 0;
  const uint32_t copy = Target(kStoreCalls[turn++ % 5]);
  if (copy == kStockCopy) std::memcpy(to, from, n);  // not patched: that function needs nothing of ours
  else reinterpret_cast<void*(__cdecl*)(void*, const void*, size_t)>(static_cast<uintptr_t>(copy))(to, from, n);
}

static void SetSaveFolder() {  // where FUN_006103b0 leaves the path of save.dat
  const std::wstring path = g_dir + L"save.dat";
  char* to = reinterpret_cast<char*>(0x7E67B0);
  for (size_t i = 0; i <= path.size(); ++i) to[i] = static_cast<char>(path.c_str()[i]);
}

static uint32_t g_resume, g_esp;
static void ResumeAt(uint32_t at) {  // jmp dword ptr [g_resume]
  auto* p = reinterpret_cast<uint8_t*>(static_cast<uintptr_t>(at));
  p[0] = 0xFF, p[1] = 0x25;
  *reinterpret_cast<uint32_t*>(p + 2) = reinterpret_cast<uint32_t>(&g_resume);
}
// 0x422EC7: motion set -> camera. The 48 dwords of the game's own table at [esp+0xC] are given here.
static int CameraOf(int set, const uint32_t (&table)[48], const uint32_t* wlview) {
  static uint32_t frame[64], manager[0x300 / 4], actor[64];
  std::memcpy(&frame[3], table, sizeof(table));
  manager[0x2D0 / 4] = reinterpret_cast<uint32_t>(wlview);
  frame[0xD0 / 4] = reinterpret_cast<uint32_t>(manager);
  reinterpret_cast<uint8_t*>(actor)[0xC] = static_cast<uint8_t>(set);
  static uint32_t site;
  site = 0x422EC7;
  uint32_t got;
  __asm {
    pushad
    mov g_esp, esp
    mov g_resume, offset back
    mov eax, set
    lea ebx, actor
    sub esp, 0x200
    mov edi, esp
    lea esi, frame
    mov ecx, 64
    rep movsd
    cmp eax, 0x30
    jmp dword ptr [site]
  back:
    mov esp, g_esp
    mov [esp + 28], eax
    popad
    mov got, eax
  }
  return static_cast<int>(got);
}
// 0x428AA6: the list of unit types at [esp+0xC], EAX of them -> how many are left.
static uint32_t NamedOf(uint32_t (&list)[64], uint32_t n) {
  static uint32_t frame[67];
  std::memcpy(&frame[3], list, sizeof(list));
  static uint32_t site;
  site = 0x428AA6;
  uint32_t got;
  __asm {
    pushad
    mov g_esp, esp
    mov g_resume, offset back
    mov eax, n
    sub esp, 0x200
    mov edi, esp
    lea esi, frame
    mov ecx, 67
    rep movsd
    jmp dword ptr [site]
  back:
    mov eax, ebx
    lea esi, [esp + 0xC]
    mov edi, list
    mov ecx, 64
    rep movsd
    mov esp, g_esp
    mov [esp + 28], eax
    popad
    mov got, eax
  }
  return got;
}
static uint8_t* LoadAtSite(uint8_t* file) {  // 0x429D4A with a loader (FUN_00520e20) that has the file already
  static uint8_t* loaded;
  static uint32_t thunk;
  static const uint8_t kLoader[] = {0x31, 0xC0, 0xC2, 0x04, 0x00};  // xor eax,eax; ret 4
  std::memcpy(reinterpret_cast<void*>(0x520E20), kLoader, sizeof(kLoader));
  loaded = file;
  thunk = Target(0x429D4A);
  __asm {
    pushad
    lea esi, loaded
    push 0xC9 + 5
    call dword ptr [thunk]
    popad
  }
  return loaded;
}

// Last in every run: it writes into the game's code. With nobody there, all of it must still be the game's own.
static void SitesTest() {
  using namespace dw6::game;
  const bool on = Slot42Records() != nullptr;
  CHECK(!Ps2ContentActive() && (!on || InstallOfficerSites()));
  const auto ours = [](uint32_t to) { return to < 0x400000 || to >= 0x7F4000; };
  for (const uint32_t at : kStoreCalls) CHECK(ours(Target(at)) == on && (on || Target(at) == kStockCopy));
  for (const uint32_t at : {0x429D4Au, 0x4FDC7Du, 0x53072Eu, 0x422EC7u, 0x428AA6u, 0x52D290u, 0x4BB6FCu}) CHECK(ours(Target(at)) == on || !on);
  for (const uint32_t at : {0x610830u, 0x610880u}) CHECK((*reinterpret_cast<uint8_t*>(static_cast<uintptr_t>(at)) == 0xE9) == on);
  // Not one of the places that belong to the PS2 stories, battles, movies and music.
  static constexpr struct { uint32_t at; uint8_t was[4]; } kStock[] = {
      {0x404326, {0xB8, 0x79, 0x78, 0x78}}, {0x571EA2, {0x83, 0xFA, 0x33, 0x7C}}, {0x5B25E6, {0x3D, 0xC1, 0, 0}}, {0x5BA124, {0xB8, 0x18, 0, 0}},
      {0x59B8F2, {0x83, 0xFE, 0x27, 0x77}}, {0x609E9A, {0xE8, 0xC1, 0x2C, 0xE2}}, {0x5A3320, {0x83, 0xEC, 0x0C, 0x53}}, {0x60E8B0, {0x53, 0x55, 0x8B, 0x6C}}};
  for (const auto& s : kStock) CHECK(!std::memcmp(reinterpret_cast<void*>(static_cast<uintptr_t>(s.at)), s.was, 3));
  if (GetFileAttributesW((g_dir + L"save_ps2.dat").c_str()) != INVALID_FILE_ATTRIBUTES) CHECK(!"save_ps2.dat was written");
  if (!on) return;

  // A save that could not be read or written changes nothing.
  CHECK(CallSaveFile(0x610830, 1) == 1 && CallSaveFile(0x610880, 1) == 1);

  ResumeAt(0x422ED4);
  uint32_t table[48];
  for (uint32_t i = 0; i < 48; ++i) table[i] = i % 30;
  static const uint32_t stock_file[] = {56}, ps2_file[] = {68};
  for (int i = 0; i < 48; ++i) {
    const int stock = i % 30 <= 27 ? i % 30 : 0;
    CHECK(CameraOf(i, table, nullptr) == stock && CameraOf(i, table, stock_file) == stock);
  }
  CHECK(CameraOf(20, table, ps2_file) == 28);
  for (int g = 0; g < kGuests; ++g) {
    const int lends = StockMotionSetOf(kGuestTable[g].stand_in) % 30;
    CHECK(CameraOf(MotionSetOf(g), table, stock_file) == (lends <= 27 ? lends : 0));
  }
  CHECK(CameraOf(56, table, stock_file) == 0 && CameraOf(MotionSetOf(kGuests), table, stock_file) == 0);

  ResumeAt(0x428AAC);
  uint32_t list[64] = {3, 200, 41, 7, 300, static_cast<uint32_t>(Slot42LastOfficer()), static_cast<uint32_t>(Slot42LastOfficer()) + 1, 0};
  CHECK(NamedOf(list, 8) == (Slot42LastOfficer() == 40 ? 4u : 5u) && list[0] == 3);
  for (uint32_t i = 0; i < 64; ++i) list[i] = i < 20 ? i : 400;
  CHECK(NamedOf(list, 64) == 10 && list[9] == 9);

  static uint8_t none[0x100];  // a file that is no battle: looked at, reported and left alone
  CHECK(LoadAtSite(none) == none && LoadAtSite(nullptr) == nullptr);
  std::printf("without the PS2 content: the hooks for the added officers work, the rest of the game is as it was\n");
}
