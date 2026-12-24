// Part 4 of slot42_test.cpp: the settings of Meng Huo (menghuo_level50, menghuo_unlock_in_battle), and the slot
// switched off. Each runs in a process of its own, because the settings are read once at the install.

// save_guests.dat written by hand, so that the layout of existing files is what gets tested.
struct GuestSave {
  std::vector<uint8_t> b = std::vector<uint8_t>(1424);
  uint8_t* record() { return &b[0x4C]; }
  void Write() {
    U32(b.data(), 1420) = SaveCrc32(b.data(), 1420);
    std::ofstream(g_dir + L"save_guests.dat", std::ios::binary).write(reinterpret_cast<char*>(b.data()), 1424);
  }
};
static GuestSave MakeGuests(uint32_t skills_lo, uint32_t skills_hi, uint32_t title, uint32_t level, uint32_t exp,
                            uint32_t points, bool open) {
  GuestSave g;
  std::memcpy(g.b.data(), "DW6GUEST", 8);
  U32(g.b.data(), 8) = 1;
  U32(g.b.data(), 12) = 1424;
  for (int i = 0; i < 0xA8; ++i) g.record()[i] = static_cast<uint8_t>(i * 7);  // everything else must survive too
  uint8_t* r = g.record();
  U32(r, 0) = skills_lo, U32(r, 4) = skills_hi, U32(r, 0x88) = 41;
  U32(r, 0x90) = title, U32(r, 0x94) = level, U32(r, 0x98) = exp, U32(r, 0x9C) = points, U32(r, 0xA4) = open;
  g.Write();
  return g;
}
static std::vector<uint8_t> GuestsOnDisk() { return Load((g_dir + L"save_guests.dat").c_str()); }
static bool Maxed(const uint8_t* r) {
  return *reinterpret_cast<const uint64_t*>(r) == 0x1FFFFFFFFFFFFull && r[0x90] == 153 && r[0x94] == 49 &&
         *reinterpret_cast<const uint32_t*>(r + 0x98) == 99999;
}

static void MakeDummyFiles() {
  for (const wchar_t* d : {L"mods", L"mods\\guests", L"mods\\guests\\menghuo", L"mods\\action", L"mods\\action\\weapon",
                           L"mods\\action\\weapon\\model", L"mods\\ui"})
    CreateDirectoryW((g_dir + d).c_str(), nullptr);
  for (const wchar_t* f : {L"guests\\menghuo\\body.g1m", L"guests\\menghuo\\costume_a.g1t", L"guests\\menghuo\\costume_b.g1t",
                           L"guests\\menghuo\\moves.bin", L"guests\\menghuo\\preview.bin2", L"guests\\menghuo\\chara41.lzp",
                           L"action\\weapon\\model\\W147_SoldierRapier0.g1m"})
    std::ofstream(g_dir + L"mods\\" + f, std::ios::binary) << "x";
  std::ofstream(g_dir + L"mods\\guests\\menghuo\\skill.bin", std::ios::binary) << std::string(49, '\1');
  std::ofstream(g_dir + L"mods\\ui\\skill_tree.bin", std::ios::binary) << std::string(42 * 392, '\1');
}

// The search in FUN_0042c540, over every scenario and target: which officer the result screen would unlock.
static std::vector<uint32_t> UnlockSearch() {
  static uint8_t target_state[0x6BE18 + 4 * 4], fake_flow[0x700], result[0x600];
  *reinterpret_cast<uint8_t**>(0x75C430) = target_state;
  std::vector<uint32_t> out;
  for (uint32_t scenario = 0; scenario < 52; ++scenario)
    for (uint32_t target = 0; target < 3; ++target) {
      for (uint32_t t = 0; t < 4; ++t) U32(target_state, 0x6BE18 + 4 * t) = t == target;
      U32(fake_flow, 0x6B0) = scenario;
      ResetStack();
      g_stack[5] = reinterpret_cast<uint32_t>(fake_flow);
      g_io = {0x7B2A88, reinterpret_cast<uint32_t>(result), 0, 0, 0, 0, 0, 0};
      g_target = 0x42C7EE;
      Run();
      out.push_back(U32(result, 0x4B8));
    }
  return out;
}

static void OptionsTest(const std::vector<uint8_t>& save, bool level50, bool in_battle, const wchar_t* real_guests) {
  std::printf("options: level 50 %d, unlock in battle %d\n", level50, in_battle);
  g_code = static_cast<uint8_t*>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  Jump(reinterpret_cast<uint8_t*>(0x42C855), &ToExit);
  for (int c = 17; c < 41; ++c) live[0xB58 + c * 0xA8 + 0xA4] = 0;
  const auto stock = UnlockSearch();
  MakeDummyFiles();
  g_settings.menghuo_level50 = level50;
  g_settings.menghuo_unlock_in_battle = in_battle;
  InstallSlot42();
  CHECK(dw6::game::Slot42ContentActive());
  if (!Slot42Records()) return;
  uint8_t* his = const_cast<uint8_t*>(Slot42Records()) + 41 * 0xA8;
  *reinterpret_cast<uint8_t**>(0x75C600) = live;
  const auto load = [&] {
    std::memcpy(staging, save.data(), kSize);
    Slot42OnSaveRead(staging);
    DoLoad();
    CHECK(!std::memcmp(Slot42Records(), save.data() + 0xB58, 41 * 0xA8));  // the others: never touched
  };
  const auto store = [&] {
    DoStore();
    CHECK(!std::memcmp(staging, save.data(), kSize));  // save.dat: never touched
    Slot42OnSaveWritten(staging);
    return GuestsOnDisk();
  };

  // No file yet: a new player.
  DeleteFileW((g_dir + L"save_guests.dat").c_str());
  for (uint8_t* s : {staging, live}) {
    reinterpret_cast<void(__stdcall*)(void*)>(0x60E330)(s);
    Slot42OnNewSave(s);
  }
  CHECK(his[0xA4] == !in_battle && Maxed(his) == level50);
  load();
  CHECK(his[0xA4] == !in_battle && Maxed(his) == level50);

  // An early record, locked: raised in memory only. What he earns elsewhere in the record is kept.
  auto g = MakeGuests(0x305, 0, 4, 0, 0, 3, false);
  load();
  CHECK(his[0xA4] == !in_battle && Maxed(his) == level50);
  if (!level50) CHECK(!std::memcmp(his, g.record(), 0xA4));
  his[0x20] = 0x99;
  auto disk = store();
  CHECK(disk.size() == 1424 && disk[0x4C + 0x20] == 0x99);
  disk[0x4C + 0x20] = g.record()[0x20];
  CHECK(!std::memcmp(&disk[0x4C], g.record(), 0xA4) && disk[0x4C + 0xA4] == !in_battle);

  // The same file says "unlocked", or shows that he has been played: he stays, whatever the setting.
  for (int k = 0; k < 2; ++k) {
    g = MakeGuests(0x305, 0, 40, k ? 12 : 0, k ? 5000 : 0, 3, k == 0);
    load();
    CHECK(his[0xA4] == 1 && Maxed(his) == level50);
    disk = store();
    CHECK(!std::memcmp(&disk[0x4C], g.record(), 0xA4) && disk[0x4C + 0xA4] == 1);
  }

  // A level 50 record is his own: not raised, not lowered, and points spent or won are saved.
  g = MakeGuests(0xFFFFFFFF, 0x1FFFF, 154, 49, 99999, 1557, true);
  load();
  CHECK(!std::memcmp(his, g.record(), 0xA8));
  U32(his, 0x9C) = 1600;
  disk = store();
  CHECK(U32(disk.data(), 0x4C + 0x9C) == 1600);
  U32(disk.data(), 0x4C + 0x9C) = 1557;
  CHECK(!std::memcmp(&disk[0x4C], g.record(), 0xA8));
  if (real_guests) {
    CHECK(CopyFileW(real_guests, (g_dir + L"save_guests.dat").c_str(), FALSE));
    const auto was = GuestsOnDisk();
    load();
    CHECK(his[0xA4] == 1 && !std::memcmp(his, &was[0x4C], 0xA8));
    disk = store();
    CHECK(!std::memcmp(&disk[0x4C], &was[0x4C], 0xA8));
    std::printf("the given save_guests.dat: level %u, %s\n", was[0x4C + 0x94] + 1, disk == was ? "written back the same" : "other bytes differ");
  }

  // A damaged file: his progress is gone, but he is not locked.
  {
    std::fstream f(g_dir + L"save_guests.dat", std::ios::in | std::ios::out | std::ios::binary);
    f.seekp(300);
    f.put('\x55');
  }
  load();
  CHECK(his[0xA4] == 1);

  // The search for a newly unlocked officer: his target only, and only while he is locked.
  uint8_t* w = const_cast<uint8_t*>(Slot42Records());
  for (int c = 17; c < 41; ++c) w[c * 0xA8 + 0xA4] = 0;
  for (int locked = 0; locked < 2; ++locked) {
    his[0xA4] = !locked;
    const auto now = UnlockSearch();
    int found = 0;
    for (size_t i = 0; i < now.size(); ++i) {
      if (i == 36 * 3 && in_battle && locked) {
        CHECK(now[i] == 41 && stock[i] == 41);  // stock 41 is "nobody" there, ours is him
        ++found;
      } else {
        CHECK(now[i] == (stock[i] == 41 ? 42 : stock[i]));
      }
    }
    CHECK(found == (in_battle && locked));
  }
  // ... the result screen writes the flag, and it is saved.
  if (in_battle) {
    MakeGuests(0x305, 0, 4, 0, 0, 3, false);
    load();
    CHECK(his[0xA4] == 0);
    static const uint8_t kGetFlow[] = {0xB8, 0x18, 0x50, 0x77, 0x00, 0xC3};
    static const uint8_t kEnd[] = {0x5F, 0x5E, 0x5D, 0x5B, 0x59, 0xC3};
    std::memcpy(reinterpret_cast<void*>(0x404110), kGetFlow, sizeof(kGetFlow));
    std::memcpy(reinterpret_cast<void*>(0x42CC94), kEnd, sizeof(kEnd));
    static uint8_t game[0x400], src[0x400], result[0x600], options[0x400];
    *reinterpret_cast<uint8_t**>(0x75C434) = game;
    U32(game, 0x1F0) = 1;
    std::memcpy(src, w + 3 * 0xA8, 0xA8);  // player 1 is officer 3
    U32(result, 0x4B8) = 41;
    Commit(src, result, options);
    CHECK(his[0xA4] == 1);
    DoStore();
    Slot42OnSaveWritten(staging);
    CHECK(GuestsOnDisk()[0x4C + 0xA4] == 1);
    load();
    CHECK(his[0xA4] == 1);
  }
}

// menghuo=0 with his files installed: only Yi Ji's name number changes. Without the files, nothing does.
static void SlotOffTest(const std::vector<uint8_t>& units) {
  std::printf("options: switched off\n");
  g_code = static_cast<uint8_t*>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  g_settings.menghuo = 0;
  auto* image = reinterpret_cast<uint8_t*>(0x401000);
  constexpr size_t kCode = 0x774000 - 0x401000;
  const std::vector<uint8_t> before(image, image + kCode);
  InstallSlot42();
  CHECK(!Slot42Records() && !std::memcmp(before.data(), image, kCode));
  MakeDummyFiles();
  InstallSlot42();
  CHECK(!Slot42Records() && !dw6::game::Slot42ContentActive());
  size_t changed = 0;
  for (size_t i = 0; i < kCode; ++i) {
    const uint32_t va = 0x401000 + static_cast<uint32_t>(i);
    if (image[i] == before[i]) continue;
    ++changed;
    CHECK((va >= 0x406738 && va < 0x40673D) || (va >= 0x74F3C8 + 4 * 331 && va < 0x74F3C8 + 4 * 332));
  }
  CHECK(changed);
  CHECK(!std::strcmp(reinterpret_cast<const char* const*>(0x74F3C8)[331], "Yi Ji"));
  auto* table = reinterpret_cast<int32_t(*)[18]>(0x76AC28);
  std::memcpy(table, units.data(), units.size());
  *reinterpret_cast<uint8_t*>(0x423F10) = 0xC3;
  RunSite(SiteOf("UNITTABLE"), false, {});
  const auto* was = reinterpret_cast<const int32_t(*)[18]>(units.data());
  for (int r = 0; r < 467; ++r)
    for (int c = 0; c < 18; ++c) CHECK(table[r][c] == (r == 41 && c == 0 ? 331 : was[r][c]));
}
