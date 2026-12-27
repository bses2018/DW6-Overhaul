// Part 5 of slot42_test.cpp: the added officers behind Meng Huo (Orochi, 42, and with DW6OV_TEST_GUESTS up to 56),
// with and without him, their files, their save records, and the unit types and the interim save of a battle.

using dw6::game::kGuests;
using dw6::game::kGuestTable;
static int g_nobody = 42;
#ifdef DW6OV_TEST_GUESTS
static bool g_only_orochi = false;  // the build with the made-up officers: all of them at once
#else
static bool g_only_orochi = true;
#endif
constexpr int kReal = 10;           // rows of the table that are not made up
static uint32_t g_guests;           // a bit per added officer who is on in this run
static int g_top;                   // the last of them, counted from 1; the engine counts up to him
static bool On(int g) { return g_guests >> g & 1; }
static std::vector<std::string> g_old_names;  // of the unit types, before anything was changed
struct Changed { uint32_t bytes, places; } g_result;
static std::vector<uint8_t> g_units;  // unittype.bin
// Folder with Orochi's real files, the one with those of the others, extracted\pc, mods\ps2\scenario
static std::wstring g_kit, g_new, g_data, g_ps2_battles;

static void Put(const std::wstring& to, const std::vector<uint8_t>& b) {
  std::ofstream(g_dir + L"mods\\" + to, std::ios::binary).write(reinterpret_cast<const char*>(b.data()), b.size());
}
static const wchar_t* const kKitFiles[] = {L"body.g1m",   L"costume_a.g1t", L"costume_b.g1t", L"moves.bin",    L"preview.bin2",
                                           L"skill.bin",  L"weapon.g1m",    L"weapon.g1t",   L"weapon_b.g1m",
                                           L"weapon_b.g1t", L"weapon_c.g1m", L"weapon_c.g1t", L"bullets.bin"};
// bullets.bin, the last one, only for who has rows of his own.
static std::vector<const wchar_t*> FilesOf(int g) {
  return {std::begin(kKitFiles), std::end(kKitFiles) - (kGuestTable[g].moves & dw6::game::kMovesOwnBullets ? 0 : 1)};
}
// The weapon he must have: that of weapon.bin in his kit (read here once more, from its format), else that of his row.
constexpr const wchar_t* kWeaponFile = L"weapon.bin";
struct Expected {
  bool left, two_ends, fans;
  uint32_t style;
  float box[8];
  std::string names[4];
};
static std::wstring FolderOf(int g);
static std::wstring WeaponFolderOf(int g);
static bool g_set_lubu = false, g_set_fourth = false;  // moveset sets are chosen, made of the fourth's kit
static Expected WeaponOf(int g) {
  const auto& who = kGuestTable[g];
  Expected e = {who.weapon.left, false, who.stand_in == 39 && g > 0, who.weapon.style, {}, {}};
  std::copy(std::begin(who.weapon.box), std::end(who.weapon.box), e.box);
  for (int i = 0; i < 4; ++i) if (who.weapon_names[i]) e.names[i] = who.weapon_names[i];
  const auto f = Load((g_dir + L"mods\\" + WeaponFolderOf(g) + kWeaponFile).c_str());
  if (f.empty() || g == 0) return e;
  CHECK(f.size() == 168);
  e.left = f[8] & 1, e.two_ends = f[8] & 2, e.fans = f[8] & 4, e.style = f[12];
  std::memcpy(e.box, &f[16], 24);
  for (int i = 0; i < 4; ++i) e.names[i] = reinterpret_cast<const char*>(&f[40 + 32 * i]);
  return e;
}
static std::wstring FolderOf(int g) { return std::wstring(L"guests\\") + kGuestTable[g].folder + L"\\"; }
static std::wstring WeaponFolderOf(int g) { return g == 3 && g_set_fourth ? L"movesets\\daqiao\\staff\\" : FolderOf(g); }
static void InstallFiles(int g) {
  const std::wstring to = g_dir + L"mods\\" + FolderOf(g), pack = kGuestTable[g].ui_pack;
  std::wstring from = (g == 1 ? g_kit : g_new + L"\\" + kGuestTable[g].folder + L"\\mods") + L"\\" + FolderOf(g);
  if (GetFileAttributesW((from + L"body.g1m").c_str()) == INVALID_FILE_ATTRIBUTES) {  // not made yet: Orochi's will do
    CHECK(g > 3);
    from = g_kit + L"\\guests\\orochi\\";
  }
  CreateDirectoryW(to.c_str(), nullptr);
  for (const wchar_t* f : FilesOf(g)) CHECK(CopyFileW((from + f).c_str(), (to + f).c_str(), FALSE));
  CopyFileW((from + kWeaponFile).c_str(), (to + kWeaponFile).c_str(), FALSE);
  if (!CopyFileW((from + pack).c_str(), (to + pack).c_str(), FALSE))  // no pictures yet: some pack will do
    CHECK(CopyFileW((g_kit + L"\\guests\\orochi\\chara42.lzp").c_str(), (to + pack).c_str(), FALSE));
}
static void InstallKit(bool menghuo) {
  if (menghuo) MakeDummyFiles();
  for (const wchar_t* d : {L"mods", L"mods\\guests", L"mods\\ui"}) CreateDirectoryW((g_dir + d).c_str(), nullptr);
  for (int g = 1; g < kReal; ++g) if (g == 1 || !g_new.empty()) InstallFiles(g);
  auto tree = Load((g_kit + L"\\ui\\skill_tree.bin").c_str());
  CHECK(tree.size() >= 43u * 392);
  tree.resize(static_cast<size_t>(41 + kGuests) * 392, 1);
  Put(L"ui\\skill_tree.bin", tree);
}
// The sets: the fourth's own files once more, and a weapon.bin with one end.
static std::vector<uint8_t> SetWeapon() {
  std::vector<uint8_t> f(168);
  std::memcpy(f.data(), "DW6W\1\0\0\0\0\0\0\0\4", 13);
  const float box[6] = {-40, -5, -20, 260, 10, 40};
  std::memcpy(&f[16], box, sizeof box);
  for (int i = 0; i < 4; ++i) f[40 + 32 * i] = static_cast<uint8_t>('P' + i);
  return f;
}
static bool InSet(int officer, const wchar_t* file, std::vector<uint8_t>* bytes = nullptr) {
  const std::wstring at = g_dir + (officer == 16 ? L"mods\\movesets\\lubu\\halberd\\" : L"mods\\movesets\\daqiao\\staff\\") + file;
  if (bytes) *bytes = Load(at.c_str());
  return GetFileAttributesW(at.c_str()) != INVALID_FILE_ATTRIBUTES;
}
static void InstallSets() {
  const std::wstring ini = g_dir + L"dw6overhaul.ini", from = g_new + L"\\daqiao\\mods\\guests\\daqiao\\";
  DeleteFileW(ini.c_str());
  for (const wchar_t* who : {L"lubu", L"daqiao"}) {
    if (who[0] == L'l' ? !g_set_lubu : !g_set_fourth) continue;
    const std::wstring key = who[0] == L'l' ? L"halberd" : L"staff", at = std::wstring(L"movesets\\") + who + L"\\" + key + L"\\";
    for (const std::wstring& d : {std::wstring(L"movesets"), std::wstring(L"movesets\\") + who, at}) CreateDirectoryW((g_dir + L"mods\\" + d).c_str(), nullptr);
    for (const wchar_t* f : {L"moves.bin", L"preview.bin2", L"bullets.bin", L"weapon.g1m", L"weapon.g1t", L"weapon_b.g1m", L"weapon_b.g1t"})
      CHECK(CopyFileW((from + f).c_str(), (g_dir + L"mods\\" + at + f).c_str(), FALSE));
    CHECK(CopyFileW((from + L"weapon_c.g1m").c_str(), (g_dir + L"mods\\" + at + L"weapon_d.g1m").c_str(), FALSE));
    CHECK(CopyFileW((from + L"weapon_c.g1t").c_str(), (g_dir + L"mods\\" + at + L"weapon_d.g1t").c_str(), FALSE));
    Put(at + kWeaponFile, SetWeapon());
    const char text[] = "\xEF\xBB\xBF[Set]\r\nname=Test\r\nversion=1\r\n";
    Put(at + L"set.ini", std::vector<uint8_t>(text, text + sizeof text - 1));
    // DW6_REAL_SETS=<a mods folder>: with the files of kit.py instead
    wchar_t real[MAX_PATH];
    if (GetEnvironmentVariableW(L"DW6_REAL_SETS", real, MAX_PATH)) {
      WIN32_FIND_DATAW found;
      const HANDLE h = FindFirstFileW((std::wstring(real) + L"\\" + at + L"*").c_str(), &found);
      CHECK(h != INVALID_HANDLE_VALUE);
      do {
        if (!(found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY))
          CHECK(CopyFileW((std::wstring(real) + L"\\" + at + found.cFileName).c_str(), (g_dir + L"mods\\" + at + found.cFileName).c_str(), FALSE));
      } while (FindNextFileW(h, &found));
      FindClose(h);
    }
    WritePrivateProfileStringW(L"Movesets", who, key.c_str(), ini.c_str());
  }
}
// No set, or one that cannot be used: InstallMovesets changes nothing and says why.
static void BadSetsTest() {
  using namespace dw6::game;
  const std::wstring ini = g_dir + L"dw6overhaul.ini", at = L"movesets\\lubu\\halberd\\", dir = g_dir + L"mods\\" + at;
  const auto* image = reinterpret_cast<const uint8_t*>(0x401000);
  std::vector<uint8_t> before(image, image + 0x3F0000);
  int n = 0;
  const auto nothing = [&](const char* what) {
    ++n;
    std::printf(" %s\n", what);
    InstallMovesets();
    InstallWeaponKinds();
    if (AnyMoveset() || std::memcmp(image, before.data(), before.size()) || !g_when_opened42.empty()) ++g_fail, std::printf("FAIL with %s\n", what);
  };
  const auto choose = [&](const wchar_t* who, const wchar_t* key) {
    WritePrivateProfileStringW(L"Movesets", nullptr, nullptr, ini.c_str());
    WritePrivateProfileStringW(L"Movesets", who, key, ini.c_str());
  };
  DeleteFileW(ini.c_str());
  nothing("no ini");
  for (const wchar_t* key : {L"", L"stock", L"Stock ", L"nosuchset", L"..\\lubu\\halberd", L"halberd\\", L"*"}) choose(L"lubu", key), nothing("a wrong key");
  choose(L"lubuu", L"halberd"), nothing("a wrong officer");
  choose(L"lubu", L"halberd");
  for (const wchar_t* f : {L"set.ini", L"moves.bin", L"preview.bin2", L"bullets.bin", L"weapon.g1m", L"weapon.g1t", L"weapon_b.g1m", L"weapon_d.g1t", L"weapon.bin"}) {
    const auto good = Load((dir + f).c_str());
    auto b = good;
    b.resize(f[0] == L's' ? 12 : good.size() - 1);
    Put(at + f, b), nothing("a file cut short");
    if (f[0] != L's') b = good, b[0] ^= 0x55, Put(at + f, b), nothing("a file with another start");
    if (f[0] != L'b' && std::wcscmp(f, L"weapon.g1m")) DeleteFileW((dir + f).c_str()), nothing("a file missing");
    Put(at + f, good);
  }
  // Officers whose weapon is a chain or a whip in the exe
  CreateDirectoryW((g_dir + L"mods\\movesets\\zhenji").c_str(), nullptr), CreateDirectoryW((g_dir + L"mods\\movesets\\zhenji\\halberd").c_str(), nullptr);
  for (const wchar_t* f : {L"set.ini", L"weapon.g1m", L"weapon.g1t", L"weapon.bin"}) CopyFileW((dir + f).c_str(), (g_dir + L"mods\\movesets\\zhenji\\halberd\\" + f).c_str(), FALSE);
  // With another exe, that code is not the expected one: no weapon for them. (With this one: weapon_kinds_test.cpp.)
  for (const uint32_t va : {0x4E2343u, 0x506C3Cu, 0x520120u, 0x51D4D0u, 0x58B3F2u}) {
    auto* code = reinterpret_cast<uint8_t*>(va);
    code[1] ^= 1, before[va - 0x401000 + 1] ^= 1;
    choose(L"zhenji", L"halberd"), nothing("a weapon for Zhen Ji, but other code");
    code[1] ^= 1, before[va - 0x401000 + 1] ^= 1;
  }
  choose(L"zhenji", L"halberd"), nothing("a weapon for Zhen Ji without moves");
  g_settings.test_orochi_chain = 1;
  choose(L"lubu", L"halberd"), nothing("the test on Lu Bu");
  g_settings.test_orochi_chain = 0;
  std::printf("moveset sets: %d ways to have none, nothing of the game changed\n", n);
}
// DW6_REAL_SETS=<a mods folder>: every set in it for an officer of the game or Meng Huo (tools/newchars/kit.py set) is taken by the DLL,
// all at once: his moves, preview and menu pack instead of the game's, names, models and row of his weapons.
static void LoadWeaponTables();
static std::vector<uint8_t> g_weapon_rows, g_weapon_boxes;
// Which files the game's own code asks for when it loads this weapon model: FUN_004ef2c0, model then texture.
static uint32_t g_weapon_entry[2];
static int g_weapon_asks;
static void* __cdecl AskedEntry(uint32_t entry, int, int, int) {
  if (g_weapon_asks < 2) g_weapon_entry[g_weapon_asks] = entry;
  return ++g_weapon_asks, nullptr;
}
static std::wstring FileOfModel(int number, int which) {
  static uint8_t bank[0x100];
  auto* code = reinterpret_cast<uint8_t*>(0x4026A0);
  uint8_t was[5];
  std::memcpy(was, code, 5);
  code[0] = 0xE9, *reinterpret_cast<uint32_t*>(code + 1) = reinterpret_cast<uint32_t>(&AskedEntry) - 0x4026A5;
  g_weapon_asks = 0;
  reinterpret_cast<void(__stdcall*)(void*, int, int)>(0x4EF2C0)(bank, number, 0);
  std::memcpy(code, was, 5);
  CHECK(g_weapon_asks == 2);
  const uint32_t* e = reinterpret_cast<const uint32_t*>(0x775A48 + g_weapon_entry[which] * 20);
  const uint32_t id = e[1] / 0x10000u - 1;
  return id < dw6::game::g_paths42.size() && e[0] == 100u + id ? dw6::game::g_paths42[id] : L"";
}
static void RealSetsTest(const std::wstring& real) {
  using namespace dw6::game;
  const std::wstring ini = g_dir + L"dw6overhaul.ini", from = real + L"\\movesets\\";
  constexpr const wchar_t* kWho[] = {L"xiahoudun", L"dianwei", L"simayi", L"zhangliao", L"caocao", L"zhouyu", L"luxun", L"sunshangxiang", L"ganning",
      L"sunjian", L"zhaoyun", L"guanyu", L"zhangfei", L"zhugeliang", L"liubei", L"diaochan", L"lubu", L"xuzhu", L"xiahouyuan", L"xuhuang", L"zhanghe",
      L"caoren", L"caopi", L"taishici", L"lumeng", L"huanggai", L"zhoutai", L"lingtong", L"sunce", L"sunquan", L"machao", L"huangzhong", L"weiyan",
      L"guanping", L"pangtong", L"dongzhuo", L"yuanshao", L"zhangjiao", L"zhenji", L"xiaoqiao", L"yueying", L"menghuo"};
  constexpr int kLast = 41;  // Meng Huo: his files are not in the archive, and his weapons are those of group 48
  std::wstring dirs[kLast + 1];
  DeleteFileW(ini.c_str());
  CreateDirectoryW((g_dir + L"mods").c_str(), nullptr), CreateDirectoryW((g_dir + L"mods\\movesets").c_str(), nullptr);
  int n = 0;
  for (int o = 0; o <= kLast; ++o) {
    WIN32_FIND_DATAW found;
    const HANDLE h = FindFirstFileW((from + kWho[o] + L"\\*").c_str(), &found);
    if (h == INVALID_HANDLE_VALUE) continue;
    std::wstring key;
    do if (found.cFileName[0] != L'.') key = found.cFileName; while (FindNextFileW(h, &found));
    FindClose(h);
    if (key.empty()) continue;
    const std::wstring at = std::wstring(kWho[o]) + L"\\" + key + L"\\", to = g_dir + L"mods\\movesets\\" + at;
    CreateDirectoryW((g_dir + L"mods\\movesets\\" + kWho[o]).c_str(), nullptr), CreateDirectoryW(to.c_str(), nullptr);
    const HANDLE files = FindFirstFileW((from + at + L"*").c_str(), &found);
    do if (!(found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) CHECK(CopyFileW((from + at + found.cFileName).c_str(), (to + found.cFileName).c_str(), FALSE));
    while (FindNextFileW(files, &found));
    FindClose(files);
    WritePrivateProfileStringW(L"Movesets", kWho[o], key.c_str(), ini.c_str());
    dirs[o] = to, ++n;
  }
  CHECK(n > 0);
  // First each of them alone with a file missing or cut short: he keeps his own moves, and nothing of the game changes
  const auto lines = Load(ini.c_str());
  const auto* image = reinterpret_cast<const uint8_t*>(0x401000);
  const std::vector<uint8_t> before(image, image + 0x3F0000);
  int bad = 0;
  const auto nothing = [&](int o, const wchar_t* f, const char* what) {
    ++bad;
    InstallMovesets();
    InstallWeaponKinds();
    if (AnyMoveset() || std::memcmp(image, before.data(), before.size()) || !g_when_opened42.empty()) ++g_fail, std::printf("FAIL: %ls, %ls %s\n", kWho[o], f, what);
  };
  for (int o = 0; o <= kLast; ++o) {
    if (dirs[o].empty()) continue;
    WritePrivateProfileStringW(L"Movesets", nullptr, nullptr, ini.c_str());
    nothing(o, L"the set", "is not chosen");
    WritePrivateProfileStringW(L"Movesets", kWho[o], L"notthere", ini.c_str());
    nothing(o, L"the folder", "is missing");
    const size_t end = dirs[o].size() - 1, start = dirs[o].find_last_of(L'\\', end - 1) + 1;
    WritePrivateProfileStringW(L"Movesets", kWho[o], dirs[o].substr(start, end - start).c_str(), ini.c_str());
    for (const wchar_t* f : {L"set.ini", L"moves.bin", L"preview.bin2", L"weapon.g1t", L"weapon_b.g1m", L"weapon_d.g1t", L"weapon.bin"}) {
      const std::wstring path = dirs[o] + f;
      const auto good = Load(path.c_str());
      if (good.empty()) continue;  // a set may have moves alone, or weapons alone
      DeleteFileW(path.c_str()), nothing(o, f, "missing");
      Put(path.substr(g_dir.size() + 5), std::vector<uint8_t>(good.begin(), good.begin() + (f[0] == L's' ? 12 : good.size() - 1))), nothing(o, f, "cut short");
      Put(path.substr(g_dir.size() + 5), good);
    }
  }
  std::printf("real moveset sets: %d ways to have one that cannot be used, nothing of the game changed\n", bad);
  Put(L"..\\dw6overhaul.ini", lines);
  InstallMovesets();
  // The sounds of a set: its file is handed over; one that is missing though set.ini asks for it gets a line in the log
  for (int o = 0; o <= kLast; ++o) {
    if (dirs[o].empty()) continue;
    static std::vector<std::wstring> given;
    const auto ask = [] { given.clear(), dw6::log::g_last[0] = 0, InstallMovesetSounds([](const char*, const std::wstring& path) { given.push_back(path); return true; }); };
    const std::wstring path = dirs[o] + L"sounds.bin";
    ask();
    if (GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES) {
      CHECK(std::find(given.begin(), given.end(), path) == given.end());
      continue;
    }
    CHECK(std::find(given.begin(), given.end(), path) != given.end() && !dw6::log::g_last[0]);
    const size_t all = given.size();
    CHECK(MoveFileW(path.c_str(), (path + L"_").c_str()));
    ask();
    CHECK(given.size() == all - 1 && std::strstr(dw6::log::g_last, "there is no sounds.bin"));
    CHECK(MoveFileW((path + L"_").c_str(), path.c_str()));
    std::printf("%ls: sounds.bin is used, and missed when it is not there\n", kWho[o]);
  }
  for (void (*call)() : g_when_opened42) call();
  LoadWeaponTables();  // the game's own function: one model for both hands or for the right one, as weapon.bin says
  int owner[256];  // of a number: the group whose rows have it, -1 none
  std::fill(std::begin(owner), std::end(owner), -1);
  const int rows = static_cast<int>(g_weapon_rows.size() / 16);
  for (int row = 0; row < rows; ++row)  // a number is in the rows of one group only; the arrow of the game is in several
    for (int h = 0; h < 2; ++h)
      if (const uint8_t m = g_weapon_rows[row * 16 + h]; m != 0xFF && m != 162) {
        CHECK(owner[m] < 0 || owner[m] == row / 3);
        owner[m] = row / 3;
      }
  int numbers = 0;
  for (int o = 0; o <= kLast; ++o) {
    const bool set = !dirs[o].empty();
    const int group = o < kLast ? o : kGuestTable[0].weapon_group;
    CHECK((ActiveMoveset(o) != nullptr) == set);
    for (const auto& [first, file] : {std::pair{0x4A7u, L"moves.bin"}, std::pair{0x4E8u, L"preview.bin2"}, std::pair{0x72u, L"cards.lzp"}})
      if (o == kLast) CHECK(MovesetFile(o, file) == (set ? dirs[o] + file : L""));
      else CHECK((EntryWithoutSet(first + o) != first + o) == (set && GetFileAttributesW((dirs[o] + file).c_str()) != INVALID_FILE_ATTRIBUTES));
    if (!set) continue;
    CHECK(MovesetMoves(o < kLast ? o : kFirstMotionSet) != 0);
    const auto names = Load((dirs[o] + kWeaponFile).c_str());
    const bool bow = names.size() == 168 && names[8] & 8, pair = names.size() == 192;  // another weapon in each hand
    CHECK((names.size() == 168 || pair) && !(names[8] & 16) == !pair);
    if (names.size() != 168 && !pair) continue;
    for (int rank = 0; rank < 3; ++rank) {
      const uint8_t* r = &g_weapon_rows[(3 * group + rank) * 16];
      CHECK(r[2] == names[12]);
      if (bow || pair) CHECK(r[0] < 0xC0 && r[0] != r[1] && !std::memcmp(&g_weapon_boxes[r[0] * 32], &names[16], 24));
      else CHECK(r[0] == (names[8] & 1 ? r[1] : 0xFF));
      if (bow) CHECK(r[1] == 162);
      else CHECK(r[1] < 0xC0 && !std::memcmp(&g_weapon_boxes[r[1] * 32], &names[pair ? 168 : 16], 24));
      std::printf(" %ls %d: left %d, right %d\n", kWho[o], rank, r[0], r[1]);
      for (int h = 0; h < 2; ++h) {
        if (r[h] == 0xFF || (h && (bow || r[1] == r[0]))) continue;
        ++numbers;
        for (int which = 0; which < 2; ++which) {
          std::wstring want;
          for (int k = rank; k >= 0 && want.empty(); --k) {  // a rank without a file of its own has the one before
            const std::wstring name = std::wstring(L"weapon") + (k == 0 ? L"" : k == 1 ? L"_b" : L"_c") + (pair && h ? L"2" : L"") + (which ? L".g1t" : L".g1m");
            if (GetFileAttributesW((dirs[o] + name).c_str()) != INVALID_FILE_ATTRIBUTES) want = dirs[o] + name;
          }
          CHECK(!want.empty() && FileOfModel(r[h], which) == want);
        }
      }
    }
    for (int rank = 0; rank < 4; ++rank) {
      WeaponLook look;
      CHECK(LookUpWeapon(o, rank, &look) && look.row == 3 * group + (rank < 3 ? rank : 0) && !std::strcmp(look.name, reinterpret_cast<const char*>(&names[40 + 32 * rank])));
      if (rank == 3) CHECK(!look.card.empty());
      std::printf(" %ls %d: %s\n", kWho[o], rank, look.name);
    }
  }
  std::printf("real moveset sets: %d taken, %d weapon models, %d numbers left\n", n, numbers, FreeWeaponModels());
  DeleteFileW(ini.c_str());
}
static void RemoveKit() {
  for (int g = 1; g < kReal; ++g) {
    for (const wchar_t* f : kKitFiles) DeleteFileW((g_dir + L"mods\\" + FolderOf(g) + f).c_str());
    DeleteFileW((g_dir + L"mods\\" + FolderOf(g) + kGuestTable[g].ui_pack).c_str());
    DeleteFileW((g_dir + L"mods\\" + FolderOf(g) + kWeaponFile).c_str());
  }
  for (const wchar_t* f : {L"body.g1m", L"costume_a.g1t"}) DeleteFileW((g_dir + L"mods\\guests\\menghuo\\" + f).c_str());
}
static void NewSaves() {
  *reinterpret_cast<uint8_t**>(0x75C600) = live;
  for (uint8_t* s : {staging, live}) {
    reinterpret_cast<void(__stdcall*)(void*)>(0x60E330)(s);
    Slot42OnNewSave(s);
  }
}
static uint8_t* LiveRecord(int officer) { return const_cast<uint8_t*>(Slot42Records()) + officer * 0xA8; }

// What today's released version writes for an officer it does not know: checked against a real file in main.
static std::vector<uint8_t> OldFresh(int officer) {
  std::vector<uint8_t> r(0xA8);
  for (uint32_t o = 0x18; o < 0x88; o += 0x10) U32(r.data(), o) = 174;
  for (uint32_t o = 0x10; o < 0x88; o += 0x10) U32(r.data(), o) = 3;
  U32(r.data(), 8) = 144 + 3 * (officer - 41);
  U32(r.data(), 0x88) = officer;
  return r;
}

#include "slot42_lists_test.inc"

// ---- files that are missing, cut short or something else ----------------------------------------------------
static void DamageTest() {
  using dw6::game::Slot42GuestsInstalled;
  uint32_t all = g_new.empty() ? 3 : (1u << kReal) - 1;
  for (uint32_t m = 0; m <= all; ++m) CHECK(Slot42GuestsInstalled(m) == m);
  int refused = 0;
  for (int g = 1; g < kReal; ++g) {
    if (!(all >> g & 1)) continue;
    std::vector<std::wstring> files;
    for (const wchar_t* f : FilesOf(g)) files.push_back(f);
    files.push_back(kGuestTable[g].ui_pack);
    for (const std::wstring& f : files) {
      const std::wstring at = FolderOf(g) + f, full = g_dir + L"mods\\" + at;
      const auto good = Load(full.c_str());
      const bool needed = f.rfind(L"weapon_", 0) && f != kGuestTable[g].ui_pack;
      const auto expect = [&](const char* what) {  // only he is refused, whoever else is there
        const uint32_t there = Slot42GuestsInstalled(all);
        if (there != (needed ? all & ~(1u << g) : all)) ++g_fail, std::printf("FAIL %ls %s\n", at.c_str(), what);
        refused += there != all;
      };
      auto b = good;
      b.resize(good.size() - 1);
      Put(at, b), expect("one byte short");
      b.resize(good.size() / 2);
      Put(at, b), expect("half");
      Put(at, {}), expect("empty");
      if (f != L"skill.bin") {
        b = good;
        b[0] ^= 0xFF;
        Put(at, b), expect("another start");
      }
      DeleteFileW(full.c_str());
      expect("missing");
      Put(at, good);
    }
  }
  // weapon.bin: may be missing, but not wrong. Each byte that has only some values is changed once.
  for (int g = 1; g < kReal; ++g) {
    if (!(all >> g & 1)) continue;
    const std::wstring at = FolderOf(g) + kWeaponFile;
    const auto was = Load((g_dir + L"mods\\" + at).c_str());
    std::vector<uint8_t> good(168);
    std::memcpy(good.data(), "DW6W\1\0\0\0\2\0\0\0\1", 13);
    for (int i = 0; i < 4; ++i) good[40 + 32 * i] = 'A';
    const auto wrong = [&](const char* what, std::vector<uint8_t> b) {
      Put(at, b);
      if (Slot42GuestsInstalled(all) != (all & ~(1u << g))) ++g_fail, std::printf("FAIL %ls %s\n", at.c_str(), what);
      ++refused;
    };
    const auto with = [&](size_t offset, uint8_t v) { auto b = good; b[offset] = v; return b; };
    Put(at, good);
    CHECK(Slot42GuestsInstalled(all) == all);
    auto b = good;
    b.pop_back(), wrong("one byte short", b);
    b.resize(169), wrong("one byte long", b);
    wrong("empty", {});
    wrong("another start", with(0, 'd')), wrong("another version", with(4, 2)), wrong("bow", with(8, 8)), wrong("unknown flag", with(8, 32));
    wrong("no style", with(12, 0)), wrong("style", with(12, 6)), wrong("style", with(13, 1));
    wrong("no number", [&] { auto x = good; x[18] = 0xC0, x[19] = 0x7F; return x; }());
    wrong("negative size", [&] { auto x = good; x[30] = 0x80, x[31] = 0xBF; return x; }());
    wrong("no name", with(40 + 96, 0));
    wrong("name without an end", [&] { auto x = good; std::fill(&x[72], &x[72] + 32, uint8_t{'B'}); return x; }());
    DeleteFileW((g_dir + L"mods\\" + at).c_str());
    if (!was.empty()) Put(at, was);
  }
  const auto tree = Load((g_dir + L"mods\\ui\\skill_tree.bin").c_str());
  for (int rows = 41; rows <= 41 + kGuests; ++rows) {
    Put(L"ui\\skill_tree.bin", std::vector<uint8_t>(rows * 392));
    CHECK(Slot42GuestsInstalled(all) == (all & ((1u << (rows - 41)) - 1)));
  }
  Put(L"ui\\skill_tree.bin", std::vector<uint8_t>(43 * 392 - 1));
  CHECK(Slot42GuestsInstalled(all) == 0);
  Put(L"ui\\skill_tree.bin", tree);
  CHECK(Slot42GuestsInstalled(all) == all);
  std::printf("files: %d ways to miss or damage one, only that officer is refused each time\n", refused);
}

// ---- officer 42 and up ----------------------------------------------------------------------------------------
static uint32_t* EntryAt(uint32_t number) { return reinterpret_cast<uint32_t*>(0x775A48 + number * 20); }

// Runs the game's archive loader with that number; its file reader and its heap are replaced.
static uint32_t g_read_offset, g_read_size;
static uint8_t g_heap[0x2000];
static void PrepareLoader() {
  static uint8_t zeros[0x500];
  const auto put = [](uint32_t va, std::initializer_list<uint8_t> b) { std::memcpy(reinterpret_cast<void*>(va), b.begin(), b.size()); };
  const auto pointer = [&](uint32_t va, void* p) {  // mov eax,p; ret
    put(va, {0xB8, 0, 0, 0, 0, 0xC3});
    *reinterpret_cast<void**>(va + 1) = p;
  };
  put(0x402B70, {0x32, 0xC0, 0xC3});  // xor al,al; ret
  pointer(0x407820, zeros), pointer(0x4035B0, zeros), pointer(0x403120, g_heap);
  put(0x402F50, {0xB8, 0, 0, 0, 0, 0xC2, 4, 0});
  *reinterpret_cast<void**>(0x402F51) = g_heap;
  static uint8_t* read = g_code + 0x800;  // mov edx,[esp+4]; mov [offset],edx; mov edx,[esp+12]; mov [size],edx; mov al,1; ret 16
  const uint8_t code[] = {0x8B, 0x54, 0x24, 4, 0x89, 0x15, 0, 0, 0, 0, 0x8B, 0x54, 0x24, 12, 0x89, 0x15, 0, 0, 0, 0, 0xB0, 1, 0xC2, 16, 0};
  std::memcpy(read, code, sizeof(code));
  *reinterpret_cast<uint32_t**>(read + 6) = &g_read_offset;
  *reinterpret_cast<uint32_t**>(read + 16) = &g_read_size;
  Jump(reinterpret_cast<uint8_t*>(0x401290), read);
  uint8_t* sleep = g_code + 0x840;
  sleep[0] = 0xC2, sleep[1] = 4, sleep[2] = 0;
  *reinterpret_cast<void**>(0x6E3014) = sleep;
  *reinterpret_cast<uint32_t*>(0x75C3E4) = 0x775808;  // the archive object
}
static bool Loads(uint32_t number, uint32_t offset, uint32_t size) {
  g_read_offset = g_read_size = 0;
  void* got;
  uint32_t asked;
  __asm {
    push 0
    push 0
    push 0
    push number
    mov ecx, 0x775808
    mov eax, 0x402270
    call eax
    mov got, eax
    mov esi, number  // FUN_00402700: the size of an entry
    mov eax, 0x402700
    call eax
    mov asked, eax
  }
  return got == g_heap && g_read_offset == offset && g_read_size == size && asked == size;
}

static uint32_t WeaponEntryStock(int model, bool texture) {
  uint32_t r;
  __asm {
    mov eax, model
    movzx ecx, texture
    mov edx, 0x4EF760
    test ecx, ecx
    je go
    mov edx, 0x4EF7D0
  go:
    call edx
    mov r, eax
  }
  return r;
}
static float* Portrait(int officer) {  // the row at the reference inside FUN_005a8860
  return reinterpret_cast<float*>(*reinterpret_cast<uint32_t*>(0x5A8AA0) + officer * 16);
}

static void OfficerTest() {
  const bool menghuo = On(0);
  const int last = 40 + g_top;
  static uint8_t area[0x200];
  const uint32_t at = reinterpret_cast<uint32_t>(area);
  const auto names = reinterpret_cast<const char* const*>(0x74F3C8);
  CHECK(!std::strcmp(names[41], menghuo ? "Meng Huo" : "Yi Ji") && !std::strcmp(names[331], "Yi Ji"));
  for (int g = 1; g < g_top; ++g) CHECK(names[41 + g] == (On(g) ? kGuestTable[g].name : g_old_names[41 + g]));

  // Every "nobody" site and every byte that grows with the officers.
  {
    enum { kNone, kRecord };
    static const struct { uint32_t va; int kind; uint32_t off, len; const char* bytes; } sites[] = {
#include "game/slot42_sites.inc"
    };
    int none = 0;
    for (const auto& s : sites) {
      const auto* p = reinterpret_cast<const uint8_t*>(s.va);
      if (s.kind == kNone) CHECK(!std::memcmp(p, s.bytes, s.off) && p[s.off] == g_nobody && ++none);
      else CHECK(!std::memcmp(p, s.bytes, s.off));
    }
    CHECK(none == 153);
    static const struct { uint32_t va; uint8_t was, now, grow; } bytes[] = {
#define BYTE_EDIT(va, off, was, now, grow) {(va) + (off), was, now, grow},
#include "game/slot42_content.inc"
#undef BYTE_EDIT
    };
    for (const auto& b : bytes) CHECK(*reinterpret_cast<const uint8_t*>(b.va) == b.now + b.grow * (g_top - 1));
  }

  PrepareLoader();
  int first = 0;
  for (int g = 1; g < g_top; ++g) {
    if (!On(g)) continue;
    const auto& who = kGuestTable[g];
    const int lends = who.stand_in == 39 ? 47 : who.stand_in;  // his motion set
    const int officer = 41 + g, model = 73 + g, set = 65 + g, tex = 200 + 2 * g;
    // Files: the archive number leads the game's loader to a record of ours, wherever this program is in memory.
    const auto number = [&](const char* site, uint32_t v) {
      const Regs out = RunSite(SiteOf(site), false, {1, 2, v, 4, 5, 6, 7, 0});
      CHECK(out.eax == 7 && out.ecx == 6 && out.edx == 5 && out.ebx == 4 && out.edi == 1 && out.ebp == v);
      return out.esi;
    };
    std::vector<uint32_t> all = {number("BODY", model), number("TEX", tex), number("TEX", tex + 1), number("MOTION", set), number("PREVIEW", set)};
    for (const char* site : {"UIPACK1", "UIPACK2"}) {
      ResetStack();
      g_stack[0] = 0x72 + officer;
      static uint32_t got;
      uint8_t* c = reinterpret_cast<uint8_t*>(0x572D30);  // mov eax,[esp+4]; mov [got],eax; ret
      const uint8_t head[] = {0x8B, 0x44, 0x24, 4, 0xA3, 0, 0, 0, 0, 0xC3};
      std::memcpy(c, head, sizeof(head));
      *reinterpret_cast<uint32_t**>(c + 5) = &got;
      RunSite(SiteOf(site), false, {});
      all.push_back(got);
    }
    for (int k = 0; k < 6; ++k) {
      Regs in = {1, 2, 3, 4, 5, 6, who.weapon_model[k / 2], 0};
      const Regs out = RunSite(SiteOf(k & 1 ? "WEAPONG1T" : "WEAPONG1M"), false, in);
      CHECK(out.edi == 1 && out.esi == 2 && out.ebp == 3 && out.ebx == 4 && out.eax >> 31);
      all.push_back(out.eax);
    }
    for (const uint32_t n : all) {
      const uint32_t* e = EntryAt(n);
      CHECK(static_cast<int32_t>(n) < 0 && n != ~0u && (e[1] & 0xFFFF) == 0 && e[0] == 100 + e[1] / 0x10000 - 1 && !e[2] && !e[3]);
      CHECK(Loads(n, e[1], e[0]));
    }
    CHECK(all[5] == all[6]);
    if (!first++) std::printf("archive numbers of %s: body %08X at %p\n", who.name, all[0], static_cast<void*>(EntryAt(all[0])));

    // Tables
    CHECK(map_tex(model, 0) == tex && map_tex(model, 1) == tex + 1);
    {
      const uint16_t row[8] = {who.portrait[0], who.portrait[1], who.portrait[2], who.portrait[3], 680, 512, 2048, 1024};
      CHECK(!std::memcmp(Portrait(officer), row, 16));
      if (g < 4) CHECK(row[1] == 43 + g && row[2] == 680 * (g - 1) && row[3] == 0);
    }
    const auto table = [](uint32_t va) { return *reinterpret_cast<const uint8_t* const*>(va); };
    for (uint32_t va : {0x4FF0FBu, 0x43060Cu, 0x430633u, 0x43065Bu})
      for (int c = 0; c < 41; ++c) CHECK(table(va)[c] == reinterpret_cast<const uint8_t*>(va == 0x4FF0FB ? 0x70E9F4 : va == 0x43060C ? 0x716E24 : va == 0x430633 ? 0x716F20 : 0x716F4C)[c]);
    for (uint32_t va : {0x4FF0FBu, 0x43060Cu, 0x430633u, 0x43065Bu}) CHECK(table(va)[officer] == table(va)[who.stand_in]);
    CHECK(table(0x4FF0FB)[41] == 1 && table(0x43060C)[41] == 11 && table(0x430633)[41] == 4 && table(0x43065B)[41] == 0);
    for (int w = 0; w < 174; ++w) CHECK(table(0x43139F)[w] == reinterpret_cast<const uint8_t*>(0x716F78)[w]);
    const auto* weapon_names = *reinterpret_cast<const char* const* const*>(0x5692A3);
    for (int w = 0; w < 3; ++w) {
      CHECK(table(0x43139F)[who.weapon_group * 3 + w] == table(0x43139F)[who.stand_in * 3 + w]);
      CHECK(WeaponOf(g).names[w] == weapon_names[who.weapon_group * 3 + w]);
    }
    CHECK((*reinterpret_cast<const float* const*>(0x4E27F6))[model] == (*reinterpret_cast<const float* const*>(0x4E27F6))[who.stand_in]);
    CHECK((*reinterpret_cast<const uint32_t* const*>(0x4E2817))[set] == static_cast<uint32_t>(model));

    // Which officer / model / motion set
    *reinterpret_cast<int*>(area + 0xAC) = officer;
    CHECK(RunSite(SiteOf("UNITMODEL"), false, {0, 0, 0, 0, 0, at, 0x20, 0}).ebx == static_cast<uint32_t>(model));
    static uint32_t rows[90];
    for (uint32_t i = 0; i < 90; ++i) rows[i] = i * 7;
    ResetStack();
    g_stack[3] = set;
    CHECK(RunSite(SiteOf("GENERIC"), false, {reinterpret_cast<uint32_t>(rows), 0, 0, 0, 0, 0, 0, 0}).ecx == rows[lends + 1]);
    CHECK(RunSite(SiteOf("SORTKEY"), false, {0, 0, 0, static_cast<uint32_t>(model), 0, 0, 0, 0}).edi == static_cast<uint32_t>(model));
    for (const char* site : {"GATE1", "GATE2", "GATE7", "GATE9", "KILLCAM"}) {
      area[0x0A] = static_cast<uint8_t>(model);
      const Regs r = RunSite(SiteOf(site), false, {0, at, at, at, 0, at, 0, 0});
      CHECK(Be(r) && r.eax == static_cast<uint32_t>(model));
    }
    CHECK(Ze(RunSite(SiteOf("HORSE"), false, {0, 0, 0, 0, 0, 0, static_cast<uint32_t>(set), 0})));
    ResetStack();
    CHECK((RunSite(SiteOf("MOTIONMEM"), false, {0, 0, 0, 0, static_cast<uint32_t>(set), at, 0, 0}), g_stack[2] >> 24) == 1);
    ResetStack();
    for (int w = 0; w < 3; ++w) {
      const uint32_t row = who.weapon_group * 3 + w;
      Regs r = {};
      r.edx = r.eax = static_cast<uint32_t>((0x55555556ull * row) >> 32);
      CHECK(RunSite(SiteOf("WEAPONLOD"), false, r).eax == static_cast<uint32_t>(model));
    }
    *reinterpret_cast<int*>(area + 12) = officer;
    CHECK(RunSite(SiteOf("STRIP"), false, {at - 0x7C0, 0, 0, 0, 0, 0, 3, 0}).eax == (who.strip == 0x80 ? 0x80u + g : who.strip));
    const auto skill = reinterpret_cast<const uint32_t*(__cdecl*)(int)>(0x423C10);
    const auto nodes = Load((g_dir + L"mods\\" + FolderOf(g) + L"skill.bin").c_str());
    for (int i = 0; i < 49; ++i) CHECK(skill(officer)[i] == nodes[i]);

    // A fresh record, by the game's own function: the start weapon is his.
    uint8_t record[0xA8];
    __asm {
      lea eax, record
      mov edi, officer
      mov ecx, 0x60DD30
      call ecx
    }
    CHECK(U32(record, 8) == who.weapon_group * 3u && U32(record, 0x88) == static_cast<uint32_t>(officer));
    CHECK(who.moves == dw6::game::GuestMoves(set));
    // Outside the 38 entries of the trail table (then: one trail) and not the two-ended family 16. See EndsTest.
    CHECK(who.weapon_group - 1 > 0x25 && *reinterpret_cast<const uint8_t*>(0x58B4F4 + 15) == 4);
  }
  for (int v = 0; v < 0x60; ++v) if (v < 65 || v > 65 + kGuests - 1) CHECK(!dw6::game::GuestMoves(v));

  // Nobody else notices: the hooks against the stock instructions, for every number that is not an added officer's.
  g_span = g_top;
  const auto ebp = [](Regs& r, int v) { r.ebp = v; };
  Same("BODY", 0, 90, 73, false, ebp);
  Same("MOTION", 0, 90, 65, false, ebp);
  Same("PREVIEW", 0, 90, 65, false, ebp);
  Same("UNITMODEL", 0, 60, 41, false, [&](Regs& r, int v) { r.ecx = at; r.eax = 0x20; *reinterpret_cast<int*>(area + 0xAC) = v; });
  Same("SORTKEY", 0, 72, 73, false, [](Regs& r, int v) { r.ebx = v; });
  Same("STARTWEAPON", 0, 60, 41, true, [](Regs& r, int v) { r.edi = v; r.esi = 174; });
  Same("STRIP", 0, 80, 41, false, [&](Regs& r, int v) { r.edi = at - 0x7C0; r.eax = 3; *reinterpret_cast<int*>(area + 12) = v; });
  for (const char* site : {"GATE1", "GATE2", "GATE7", "GATE9", "KILLCAM"})
    Same(site, 0, 255, 73, true, [&](Regs& r, int v) { r.esi = r.ebp = r.ebx = r.ecx = at; area[0x0A] = static_cast<uint8_t>(v); });
  Same("MOTIONMEM", 0, 90, 65, false, [&](Regs& r, int v) { r.edx = v; r.ecx = at; });
  g_span = 2 * g_top;
  Same("TEX", 0, 250, 200, false, ebp);
  g_span = 1;
  std::vector<int> models_used;  // weapon models of the added rows
  for (int g = 1; g < g_top; ++g) if (On(g)) models_used.insert(models_used.end(), std::begin(kGuestTable[g].weapon_model), std::end(kGuestTable[g].weapon_model));
  for (int m = 54; m < 0xD8; ++m)
    if (std::find(models_used.begin(), models_used.end(), m) == models_used.end())
      for (int t = 0; t < 2; ++t) {
        const Regs r = RunSite(SiteOf(t ? "WEAPONG1T" : "WEAPONG1M"), false, {1, 2, 3, 4, 5, 6, static_cast<uint32_t>(m), 0});
        CHECK(r.eax == WeaponEntryStock(m, t == 1) && r.edi == 1 && r.esi == 2 && r.ebp == 3 && r.ebx == 4);
      }
  std::vector<int> seen;
  Regs r = {};
  do seen.push_back(r.ebx), r = RunSite(SiteOf("TEXFLAGS"), false, r);
  while (seen.size() < 300 && static_cast<int>(r.ebx) <= 201 + 2 * (g_top - 1));
  CHECK(seen.size() == 162u + 2 * g_top && seen[161] == 161 && seen[162] == 200 && seen.back() == 201 + 2 * (g_top - 1));
  // Both players' numbers in the two banks
  static uint8_t game[0x400], bank[0x80];
  *reinterpret_cast<uint8_t**>(0x75C434) = game;
  for (int a = 0; a <= last; ++a) {
    U32(game, 0x1F0) = 2;
    U32(game, 0x8C) = a;
    U32(game, 0x8C + 0xF8) = last - a;
    std::memset(bank, 0xFF, sizeof(bank));
    for (uint32_t fn : {0x4F0A10u, 0x4F02B0u}) __asm {
      push edi
      mov edi, offset bank
      mov eax, fn
      call eax
      pop edi
    }
    for (int p = 0; p < 2; ++p) {
      const int o = p ? last - a : a;
      CHECK(bank[0x10 + p] == (o > 40 ? o + 32 : o) && bank[0x45 + p] == (o > 40 ? o + 24 : o));
    }
  }

  // Weapon rows. The tests that changed: the same answer for every stock row and "no weapon" (174), and a weapon for
  // the added rows. Then the game's own reader of the attack value over all of them.
  static const struct { uint32_t va, was, now; } edits[] = {
#define BYTE_EDIT_2(va, off, was, now) {(va) + (off), was, now},
#include "game/slot42_content.inc"
#undef BYTE_EDIT_2
  };
  const auto taken = [](uint32_t op, int row, int limit) {
    switch (op) {
      case 0x7D: case 0x8D: return row >= limit;
      case 0x7C: return row < limit;
      case 0x7F: return row > limit;
      case 0x74: case 0x84: return row == limit;
      case 0x75: return row != limit;
      default: return false;  // nop
    }
  };
  int row_tests = 0;
  for (const auto& e : edits) {
    CHECK(*reinterpret_cast<const uint8_t*>(e.va) == e.now);
    if (e.was == 0x3A || e.was == 0x06) continue;  // the group limits, the second half of the removed jump
    ++row_tests;
    for (int row = -1; row < 255; ++row)
      if (row <= 174) CHECK(taken(e.was, row, 174) == taken(e.now, row, 174));
      else if (row >= 177) CHECK(taken(e.now, row, 174) == taken(e.was, 0, 174));
  }
  CHECK(row_tests == 15);

  // The two weapon tables, as FUN_004ef5d0 leaves them.
  const auto data = Load((g_data + L"\\action\\weapon\\model\\WeaponData.bin").c_str());
  const auto models = Load((g_data + L"\\action\\weapon\\model\\WeaponModelData.bin").c_str());
  CHECK(data.size() == 174 * 16 && models.size() >= 0xC0 * 32);
  EntryAt(0x603)[0] = static_cast<uint32_t>(data.size());
  EntryAt(0x604)[0] = static_cast<uint32_t>(models.size());
  static uint32_t freed;
  uint8_t* gone = reinterpret_cast<uint8_t*>(0x402FA0);  // mov [freed],ecx; ret
  gone[0] = 0x89, gone[1] = 0x0D, *reinterpret_cast<uint32_t**>(gone + 2) = &freed, gone[6] = 0xC3;
  static uint8_t weapon_bank[0x100];
  for (int pass = 0; pass < 2; ++pass) {  // the second time without memory
    auto d = data, m = models;
    if (pass) std::memcpy(reinterpret_cast<void*>(0x402F50), "\x33\xC0\xC2\x04\x00", 5);
    std::memset(g_heap, 0xEE, sizeof(g_heap));
    U32(weapon_bank, 0x98) = reinterpret_cast<uint32_t>(d.data());
    freed = 0;
    const Regs in = {reinterpret_cast<uint32_t>(weapon_bank), 2, 3, 4, 5, 6, reinterpret_cast<uint32_t>(m.data()), 0};
    const Regs out = RunSite(SiteOf("WEAPONDATA"), false, in);
    CHECK(!std::memcmp(&in, &out, 28) && U32(weapon_bank, 0x9C) == in.eax && d == data);
    const uint8_t* now = reinterpret_cast<const uint8_t*>(U32(weapon_bank, 0x98));
    if (pass) {
      CHECK(now == d.data() && !freed && m == models);
      break;
    }
    CHECK(now == g_heap && freed == reinterpret_cast<uint32_t>(d.data()) && g_heap[255 * 16] == 0xEE);
    CHECK(!std::memcmp(now, data.data(), data.size()));
    for (int row = 174; row < 255; ++row) {
      const int g = row / 3 == 58 ? 0 : row / 3 - 58;
      const bool his = g > 0 && g < g_top && On(g);
      CHECK(now[row * 16] == (his ? WeaponOf(g).left ? kGuestTable[g].weapon_model[row % 3] : 0xFF : 0) && now[row * 16 + 1] == (his ? kGuestTable[g].weapon_model[row % 3] : 0));
      if (!his) continue;
      // The rest as in the stand-in's row of that rank; of the real officers also the hands.
      const uint8_t* lender = &data[(kGuestTable[g].stand_in * 3 + row % 3) * 16];
      const bool own = !Load((g_dir + L"mods\\" + WeaponFolderOf(g) + kWeaponFile).c_str()).empty();
      CHECK(now[row * 16 + 2] == WeaponOf(g).style);
      if (g < 4 && !own) CHECK(now[row * 16 + 2] == lender[2] && (g == 1 || (now[row * 16] == 0xFF) == (lender[0] == 0xFF)));  // Orochi: one hand
      CHECK(!std::memcmp(now + row * 16 + 3, lender + 3, 13));
    }
    for (size_t i = 0; i < models.size(); ++i)
      if (std::find(models_used.begin(), models_used.end(), static_cast<int>(i / 32)) == models_used.end()) CHECK(m[i] == models[i]);
    static const struct { int g; const char* box; } boxes[] = {  // docs/re/import_orochi.md, new_characters.md section 5
        {1, "\x00\x00\x40\xC2\x00\x00\x80\xC0\x00\x00\x70\xC1\x00\x00\x7F\x43\x00\x00\x00\x41\x00\x00\xB4\x42\0\0\0\0\0\0\0"},
        {2, "\x00\x00\x48\xC2\x00\x00\x88\xC1\x00\x00\x90\xC1\x00\x00\x96\x43\x00\x00\x08\x42\x00\x00\x10\x42\0\0\0\0\0\0\0"},
        {3, "\x00\x00\x00\x00\x00\x00\x80\xC0\x00\x00\x5C\xC2\x00\x00\x68\x42\x00\x00\x00\x41\x00\x00\xDC\x42\0\0\0\0\0\0\0"}};
    for (const auto& b : boxes)
      for (int w = 0; w < 3; ++w)
        if (On(b.g)) CHECK(!std::memcmp(&m[kGuestTable[b.g].weapon_model[w] * 32], Load((g_dir + L"mods\\" + WeaponFolderOf(b.g) + kWeaponFile).c_str()).empty() ? static_cast<const void*>(b.box) : WeaponOf(b.g).box, 32));
  }
}

// ---- pictures and the host's own effects ---------------------------------------------------------------------
// The three functions for icon, face and plate run up to the end; FUN_00566ba0 is replaced by one that notes its
// arguments. With a station_e.lzp that has the sheets, with one that has not, and the strip the same.
static struct { uint32_t cell, texture, size; } g_drawn;
static void PictureTest() {
  static struct { uint32_t f[8]; } pack, *packs = &pack;  // [2]: count, [4]: textures
  static uint32_t textures[64];
  for (uint32_t i = 0; i < 64; ++i) textures[i] = 0x1000 + i;
  pack.f[4] = reinterpret_cast<uint32_t>(textures);
  static uint8_t* note = g_code + 0xA00;
  const uint8_t code[] = {0x50, 0x8B, 0x44, 0x24, 0x10, 0xA3, 0, 0, 0, 0, 0x0F, 0xB7, 0x01, 0xA3, 0, 0, 0, 0,  // cell, [ecx]
                          0x8B, 0x41, 0x0C, 0xA3, 0, 0, 0, 0, 0x58, 0xC2, 12, 0};                            // [ecx+12]
  std::memcpy(note, code, sizeof(code));
  *reinterpret_cast<uint32_t**>(note + 6) = &g_drawn.cell;
  *reinterpret_cast<uint32_t**>(note + 14) = &g_drawn.texture;
  *reinterpret_cast<uint32_t**>(note + 22) = &g_drawn.size;
  Jump(reinterpret_cast<uint8_t*>(0x566BA0), note);
  const struct { uint32_t fn, back, texture, own, size; } kinds[] = {
      {0x570D90, 0x5C2D14, 29, 41, 0x04000400}, {0x570E40, 0x5AD5A2, 30, 42, 0x08000400}, {0x570EE0, 0x5C2D14, 35, 44, 0x08000400}};
  int own_sheets = 0;
  for (const uint32_t count : {39u, 41u, 44u, 45u, 60u}) {
    pack.f[2] = count;
    for (const auto& k : kinds)
      for (int v = 0; v < 100; ++v) {
        const bool plate = k.fn == 0x570EE0;
        const int g = v >= 73 && !plate ? v - 73 : v - 41;
        const bool his = g >= 0 && g < g_top && On(g);
        if (!his && v > 40) continue;  // the others beyond 40: ContentTest
        Jump(reinterpret_cast<uint8_t*>(k.back), &ToExit);
        static float pos[2] = {10, 20}, size[2] = {3, 4};
        static uint32_t sprite[16];
        sprite[1] = 0;
        ResetStack();
        g_stack[0] = k.back;
        g_stack[1] = reinterpret_cast<uint32_t>(&packs);
        g_stack[2] = reinterpret_cast<uint32_t>(size);
        g_drawn = {999, 999, 0};
        g_io = {reinterpret_cast<uint32_t>(pos), 2, 3, 4, 5, reinterpret_cast<uint32_t>(sprite), static_cast<uint32_t>(v), 0};
        g_target = k.fn;
        Run();
        const auto& who = kGuestTable[his ? g : 0];
        const bool separate = his && (plate ? g >= 2 : who.icon == 0x80), own = separate && count > 44;
        const uint32_t cell = !his ? v : own ? g - 2 : separate ? who.stand_in : plate ? 41 + g : who.icon;
        if (g_drawn.cell != cell || g_drawn.texture != (own ? k.own : k.texture) || g_drawn.size != k.size)
          if (++g_fail < 20) std::printf("FAIL picture %X, number %d, %u textures: cell %u of %u\n", k.fn, v, count, g_drawn.cell, g_drawn.texture);
        CHECK(!(sprite[1] & 0x80) && g_io.edi == reinterpret_cast<uint32_t>(pos) && g_io.esi == 2 && g_io.ebp == 3 && g_io.ebx == 4);
        CHECK(g_out_esp == g_saved_esp - 128 + 4 + (k.fn == 0x570D90 ? 12 : 8));
        own_sheets += own;
      }
    // The strip: EDX = textures of the pack at [[0x75C588]].
    *reinterpret_cast<void**>(0x75C588) = &packs;
    for (uint32_t cell = 0; cell < 0x80u + g_top; ++cell) {
      const int g = cell < 0x80 ? -1 : static_cast<int>(cell - 0x80);
      if (g < 0 ? cell > 60 : g < 2 || !On(g) || kGuestTable[g].strip != 0x80) continue;
      const Regs in = {1, 2, 3, 4, reinterpret_cast<uint32_t>(textures), 6, cell, 0};
      const Regs out = RunSite(SiteOf("STRIPSHEET"), false, in);
      const bool own = g >= 0 && count > 44;
      CHECK(out.edx == (own ? 0x1000u + 43 : 0x1000u + 33) && out.eax == (g < 0 ? cell : own ? g - 2 : kGuestTable[g].stand_in));
      CHECK(out.edi == 1 && out.esi == 2 && out.ebp == 3 && out.ebx == 4 && out.ecx == 6 && g_out_esp == g_saved_esp - 128);
    }
  }
  CHECK((own_sheets > 0) == (g_top > 2));
  std::printf("pictures: %d draws from the added sheets\n", own_sheets);
  if (g_top <= 2) return;  // the call is the game's own then
  // The portrait: his row if charasel_e.lzp has its texture, his stand-in's with fewer.
  static uint32_t row;
  uint8_t* c = reinterpret_cast<uint8_t*>(0x566A20);  // mov [row],eax; ret 4
  c[0] = 0xA3, *reinterpret_cast<uint32_t**>(c + 1) = &row, c[5] = 0xC2, c[6] = 4, c[7] = 0;
  for (const uint32_t count : {9u, 10u, 11u})
    for (int officer = 0; officer < 41 + g_top; ++officer) {
      if (officer > 40 && !On(officer - 41)) continue;
      pack.f[2] = count;
      ResetStack();
      g_stack[0] = reinterpret_cast<uint32_t>(&pack);
      const uint32_t his = reinterpret_cast<uint32_t>(Portrait(officer));
      const Regs out = RunSite(SiteOf("PORTRAIT"), false, {static_cast<uint32_t>(officer), 2, 3, 4, 5, 6, his, 0});
      CHECK(row == (officer > 41 && count <= kGuestTable[officer - 41].portrait[0] ? reinterpret_cast<uint32_t>(Portrait(kGuestTable[officer - 41].stand_in)) : his));
      CHECK(out.edi == static_cast<uint32_t>(officer) && out.esi == 2 && out.ebx == 4 && out.ecx == 6 && g_out_esp == g_saved_esp - 128 + 4);
    }
}

// Xiao Qiao's motion set (47) and weapon group (39) mean the same for whoever has fans.
static void FanTest() {
  bool any = false, wide_any = false;
  for (int g = 0; g < g_top; ++g) any |= On(g) && kGuestTable[g].stand_in == 39, wide_any |= On(g) && WeaponOf(g).fans;
  for (const char* site : {"FANEFFECT1", "FANEFFECT2", "FANTRAIL"}) {
    const Site42& s = SiteOf(site);
    CHECK(!std::memcmp(reinterpret_cast<void*>(s.va), s.bytes, s.len) == !(site[3] == 'T' ? wide_any : any));
  }
  if (!any) return;
  static uint8_t area[0x40];
  const uint32_t at = reinterpret_cast<uint32_t>(area);
  for (uint32_t v = 0; v < 256; ++v) {
    const int by_set = static_cast<int>(v) - 65, by_group = static_cast<int>(v) - 59 + 1;
    const auto wide = [](int g) { return g > 0 && g < g_top && On(g) && WeaponOf(g).fans; };
    area[0x0C] = static_cast<uint8_t>(v), area[0x0D] = 0x77;
    ResetStack();
    g_stack[0] = 0xABCD;
    const Regs a = RunSite(SiteOf("FANEFFECT1"), false, {1, at, 3, 4, 5, 6, 7, 0});
    CHECK(Ze(a) == (v == 47 || wide(by_set)) && a.esi == 0xABCD && a.eax == 7 && a.ecx == 6 && a.edx == 5 && g_out_esp == g_saved_esp - 128 + 4);
    const Regs b = RunSite(SiteOf("FANEFFECT2"), false, {1, 2, 3, 4, 5, 6, at, 0});
    CHECK((b.eax & 0xFF) == (v == 47 || wide(by_set) ? 1u : 0u) && b.eax >> 8 == at >> 8 && b.ecx == 6 && b.edx == 5 && b.esi == 2);
    if (v == 47 || !wide(by_set)) {  // both ways round for everyone else
      const Regs c = RunSite(SiteOf("FANEFFECT2"), true, {1, 2, 3, 4, 5, 6, at, 0});
      CHECK(!std::memcmp(&b, &c, 28));
    }
    const Regs t = RunSite(SiteOf("FANTRAIL"), false, {0, 2, 3, 4, 5, 6, v, 0});
    CHECK(t.edi == (v == 39 || wide(by_group) ? 2u : 0u) && t.eax == v && t.ecx == 6 && t.edx == 5 && t.esi == 2);
  }
}

// Lu Bu's weapon group (16) means the same for whoever has a weapon with two ends: trail and extra reach.
static void EndsTest() {
  bool any = g_set_lubu;
  for (int g = 1; g < g_top; ++g) any |= On(g) && WeaponOf(g).two_ends;
  const auto ends = [](int group) { return (group == 16 && !g_set_lubu) || (group > 58 && group - 58 < g_top && On(group - 58) && WeaponOf(group - 58).two_ends); };
  // Said to have one end: past the table of the trails (0x25), whatever the number of the group.
  const auto plain = [](int group) { return (group == 16 && g_set_lubu) || (group > 58 && group - 58 < g_top && On(group - 58) && WeaponOf(group - 58).fans); };
  for (const char* name : {"TRAILKIND", "REACHUNITS", "REACHOBJECTS"}) {
    const Site42& s = SiteOf(name);
    CHECK(!std::memcmp(reinterpret_cast<void*>(s.va), s.bytes, s.len) == !any);
    const bool trail = name[0] == 'T';
    const uint32_t other = trail ? 0 : static_cast<uint8_t>(s.bytes[4]);
    if (!trail) {  // where the others go on: mov edi,0x99; and out
      uint8_t* to = g_code + s.len + other;
      to[0] = 0xBF, *reinterpret_cast<uint32_t*>(to + 1) = 0x99;
      Jump(to + 5, &ToExit);
    }
    for (uint32_t v = 0; v < 256; ++v)
      for (const bool stock : {true, false}) {
        const Regs in = {1, 2, 3, 4, trail ? v : 5, 6, trail ? 0 : v, 0};
        ResetStack();
        const Regs r = RunSite(s, stock, in);
        CHECK(g_out_esp == g_saved_esp - 128 && r.esi == 2 && r.ebp == 3 && r.ebx == 4 && r.edx == in.edx && r.ecx == 6);
        const bool two = stock ? v == 16 : ends(static_cast<int>(v));
        if (trail)
          CHECK(r.eax == (!stock && any && plain(static_cast<int>(v)) ? 0x7E : (two ? 16 : v) - 1) && ((r.flags & 0x41) == 0) == (r.eax > 0x25) && r.edi == 1);
        else
          CHECK(r.eax == v && r.edi == (two ? 1u : 0x99u));
      }
  }
}

// Lu Bu with a set: his entries, rows, names and models are the set's, everybody else's are the game's. Orochi, who
// borrows from him, gets what he had before. The fourth's files are slot42_content's work (OfficerTest saw them).
static uint32_t g_kept[3];
__declspec(naked) static void __cdecl LoadTables(uint8_t* /*bank*/) {
  __asm {
    push ebx
    push esi
    push edi
    mov ebx, 11
    mov esi, 22
    mov edi, 33
    mov eax, [esp + 16]
    mov ecx, 0x4EF5D0
    call ecx
    mov g_kept[0], ebx
    mov g_kept[4], esi
    mov g_kept[8], edi
    pop edi
    pop esi
    pop ebx
    ret
  }
}
static void LoadWeaponTables() {
  // The game's own function loads the tables; what reads the archive hands out copies.
  const auto data = Load((g_data + L"\\action\\weapon\\model\\WeaponData.bin").c_str());
  const auto models = Load((g_data + L"\\action\\weapon\\model\\WeaponModelData.bin").c_str());
  g_weapon_rows = data, g_weapon_boxes = models;
  EntryAt(0x603)[0] = static_cast<uint32_t>(data.size()), EntryAt(0x604)[0] = static_cast<uint32_t>(models.size());
  static uint8_t *to_rows, *to_boxes;
  to_rows = g_weapon_rows.data(), to_boxes = g_weapon_boxes.data();
  uint8_t* read = reinterpret_cast<uint8_t*>(0x402270);  // cmp [esp+4],0x603; mov eax,[rows]; je; mov eax,[boxes]; ret 16
  const uint8_t code[] = {0x81, 0x7C, 0x24, 4, 3, 6, 0, 0, 0xA1, 0, 0, 0, 0, 0x74, 5, 0xA1, 0, 0, 0, 0, 0xC2, 16, 0};
  uint8_t was[sizeof code];
  std::memcpy(was, read, sizeof code), std::memcpy(read, code, sizeof code);
  *reinterpret_cast<uint8_t***>(read + 9) = &to_rows, *reinterpret_cast<uint8_t***>(read + 16) = &to_boxes;
  *reinterpret_cast<uint32_t*>(0x75C3E4) = 0x775808;
  // Without slot42's own hook in there, which has its test (OfficerTest).
  uint8_t hook[6];
  std::memcpy(hook, reinterpret_cast<void*>(0x4EF66F), 6), std::memcpy(reinterpret_cast<void*>(0x4EF66F), "\x89\x87\x9C\0\0\0", 6);
  static uint8_t bank[0x100];
  std::memset(bank, 0, sizeof bank);
  LoadTables(bank);
  std::memcpy(read, was, sizeof code), std::memcpy(reinterpret_cast<void*>(0x4EF66F), hook, 6);
  CHECK(g_kept[0] == 11 && g_kept[1] == 22 && g_kept[2] == 33);
  CHECK(U32(bank, 0x98) == reinterpret_cast<uint32_t>(g_weapon_rows.data()) && U32(bank, 0x9C) == reinterpret_cast<uint32_t>(g_weapon_boxes.data()));
}
static void SetsTest() {
  using namespace dw6::game;
  WeaponLook look;
  CHECK(!LookUpWeapon(-1, 0, &look) && !LookUpWeapon(0, 4, &look) && !LookUpWeapon(41 + kGuests, 0, &look));
  const auto* names = reinterpret_cast<const char* const*>(0x750558);
  for (int o = 0; o < 41 + kGuests; ++o)
    for (int rank = 0; rank < 4; ++rank) {
      const bool set = o == 16 ? g_set_lubu : o == 44 && g_set_fourth;
      const int row = 3 * (o < 41 ? o : kGuestTable[o - 41].weapon_group) + (rank < 3 ? rank : 0);
      CHECK(LookUpWeapon(o, rank, &look) && look.row == row && look.name && look.card.empty() == !(set && rank == 3 && InSet(o, L"card_d.dds")));
      CHECK((ActiveMoveset(o) != nullptr) == set);
      std::vector<uint8_t> file;
      if (set) CHECK(InSet(o, kWeaponFile, &file) && !std::strcmp(look.name, reinterpret_cast<const char*>(&file[40 + 32 * rank])));
      else if (o < 41) CHECK(look.name == names[row]);
      else if (On(o - 41) && rank < 3) CHECK(WeaponOf(o - 41).names[rank] == look.name);
    }
  const auto* entries = ArchiveEntries();
  const bool pack = g_set_lubu && InSet(16, L"cards.lzp");  // only the real set has one
  for (const uint32_t e : {0x4A7u + 16, 0x4E8u + 16, 0x72u + 16}) {
    const bool moved = e == 0x72 + 16 ? pack : g_set_lubu;
    CHECK((EntryWithoutSet(e) != e) == moved && (entries[e].size != 0) == moved);
    if (moved) CHECK(static_cast<int32_t>(EntryWithoutSet(e)) < 0 && EntryAt(EntryWithoutSet(e))[0] == 0);
  }
  for (uint32_t e = 0; e < 0x624; ++e)
    if (e != 0x4A7 + 16 && e != 0x4E8 + 16 && !(pack && e == 0x72 + 16)) CHECK(EntryWithoutSet(e) == e);
  for (int set = 0; set < 100; ++set) CHECK((MovesetMoves(set) != 0) == ((set == 16 && g_set_lubu) || (set == 68 && g_set_fourth)));
  if (!g_set_lubu) {
    CHECK(MovesetTextureFolders().empty());
    CHECK(*reinterpret_cast<uint8_t*>(0x4EF5D0) == 0x51 && *reinterpret_cast<uint8_t*>(0x4EF760) == 0x8D && *reinterpret_cast<uint8_t*>(0x4EF7D0) == 0x8D);
    return;
  }

  LoadWeaponTables();
  const auto data = Load((g_data + L"\\action\\weapon\\model\\WeaponData.bin").c_str());
  const auto models = Load((g_data + L"\\action\\weapon\\model\\WeaponModelData.bin").c_str());
  auto &s_rows = g_weapon_rows, &s_boxes = g_weapon_boxes;
  std::vector<int> used;
  for (size_t i = 0; i < data.size(); ++i) {
    if (i / 16 >= 48 && i / 16 < 51 && i % 16 < 3) continue;
    CHECK(s_rows[i] == data[i]);
  }
  for (int rank = 0; rank < 3; ++rank) {
    const uint8_t* r = &s_rows[(48 + rank) * 16];
    CHECK(r[0] == 0xFF && r[1] < 0xC0 && r[2] == 4);
    used.push_back(r[1]);
  }
  CHECK(used[0] != used[1] && (used[2] == used[1]) == !InSet(16, L"weapon_c.g1m"));  // without weapon_c: the last one before it
  for (size_t i = 0; i < used.size(); ++i) {
    const int m = used[i];
    std::vector<uint8_t> file;
    CHECK(InSet(16, kWeaponFile, &file));
    CHECK(std::find_if(data.begin(), data.end(), [&](const uint8_t& b) { const auto at = &b - data.data(); return at % 16 < 2 && b == m && (at < 48 * 16 || at >= 51 * 16); }) == data.end());  // his own ones are free now
    CHECK(!(m >= 3 && m <= 5) && !(m >= 48 && m <= 50) && !(m >= 117 && m <= 119));
    for (int g = 1; g < kGuests; ++g) for (const int his : kGuestTable[g].weapon_model) CHECK(his != m);
    CHECK(!std::memcmp(&s_boxes[m * 32], &file[16], 24) && !U32(&s_boxes[m * 32], 24) && !U32(&s_boxes[m * 32], 28));
    for (int t = 0; t < 2; ++t) {
      const uint32_t n = WeaponEntryStock(m, t == 1);
      CHECK(static_cast<int32_t>(n) < 0 && EntryAt(n)[0] > 100 - 1 && !EntryAt(n)[2]);
      if (g_top > 1) CHECK(RunSite(SiteOf(t ? "WEAPONG1T" : "WEAPONG1M"), false, {1, 2, 3, 4, 5, 6, static_cast<uint32_t>(m), 0}).eax == n);
    }
  }
  for (size_t i = 0; i < models.size(); ++i)
    if (std::find(used.begin(), used.end(), static_cast<int>(i / 32)) == used.end()) CHECK(s_boxes[i] == models[i]);
  std::printf("moveset sets: Lu Bu's models %d %d %d\n", used[0], used[1], used[2]);
}

// ---- unit types and battles -------------------------------------------------------------------------------------
using Row = int32_t[18];
static int UnitName(uint32_t picture) {  // the cell of name_e.lzp that the game would draw, -1 = none
  const Regs r = RunSite(SiteOf("NAMEPIC"), false, {0, 2, 3, 4, 5, 6, picture, 0});
  CHECK(r.eax == picture && r.ecx == 6 && r.edx == 5 && r.esi == 2);
  return (r.flags & 0x41) ? static_cast<int>(r.edi) : -1;  // ja: no picture
}
struct BattleFile {
  std::vector<uint8_t> b;
  uint32_t head(int i) { return U32(b.data(), 4 * i); }
  std::vector<uint32_t> units() {  // where the file names a unit type, read from its format
    std::vector<uint32_t> at;
    for (uint32_t g = 0; g < 36; ++g) for (uint32_t f = 12; f <= 30; f += 2) at.push_back(head(3) + g * 128 + f * 4);
    for (uint32_t i = 0; i < 25; ++i) at.push_back(head(5) + i * 4);
    // events: every dword behind one of the four operations. Too many places, but none of them may be missed.
    for (uint32_t p = head(11); p + 8 <= head(11) + head(12); p += 4)
      for (uint32_t op : {280u, 460u, 470u, 590u}) if (U32(b.data(), p) == op) at.push_back(p + 4);
    return at;
  }
};
static void Players(int one, int two) { U32(flow, 0x69C) = one, U32(flow, 0x6A0) = two; }

static void BattleTest() {
  const bool menghuo = On(0);
  auto* table = reinterpret_cast<Row*>(0x76AC28);
  const auto* was = reinterpret_cast<const Row*>(g_units.data());
  const char** names = reinterpret_cast<const char**>(0x74F3C8);
  std::memcpy(table, g_units.data(), g_units.size());
  *reinterpret_cast<uint8_t*>(0x423F10) = 0xC3;
  for (int pass = 0; pass < 2; ++pass) RunSite(SiteOf("UNITTABLE"), false, {});
  bool others = false;  // somebody behind Meng Huo has a voice of his own
  for (int g = 1; g < g_top; ++g) others |= On(g) && kGuestTable[g].moves & dw6::game::kMovesOwnVoice;
  const auto stock_row = [&](int r) {  // the voice groups of the added officers are taken from who has them
    for (int c = 0; c < 18; ++c) {
      const bool taken = c == 2 && others && (was[r][c] == 52 || was[r][c] == 53);
      if (table[r][c] != (taken ? 51 : was[r][c]) && !(menghuo && r == 332 && c == 2)) return false;
    }
    return true;
  };
  for (int r = 0; r < 467; ++r) if ((r < 41 || r > 40 + g_top) && r != 331) CHECK(stock_row(r));
  CHECK(table[331][0] == 331 && !std::memcmp(&table[331][1], &was[41][1], 68));
  CHECK(menghuo ? table[41][3] == 73 && table[41][4] == 65 && table[41][6] == 296 : stock_row(41));
  for (int g = 1; g < g_top; ++g) {
    if (!On(g)) { CHECK(stock_row(41 + g)); continue; }
    const auto& who = kGuestTable[g];
    const int32_t* his = table[41 + g];
    CHECK(his[0] == 41 + g && his[1] == who.kingdom && his[2] == (who.moves & dw6::game::kMovesOwnVoice ? dw6::game::VoiceGroupOf(g) : was[who.stand_in][2]) && his[3] == 73 + g && his[4] == 65 + g && his[5] == who.weapon_group);
    CHECK(!std::memcmp(his + 6, was[who.stand_in] + 6, 48));
  }
  std::vector<int> start;
  for (int id = 0; id < 0x200; ++id) {
    start.push_back(UnitName(id));
    if (id < 41 || (id > 40 + g_top && id < 331)) CHECK(start[id] == id);
    if (id > 331) CHECK(start[id] == -1);
  }
  CHECK(start[331] == (menghuo ? 331 : 41));
  for (int g = 1; g < g_top; ++g) CHECK(start[41 + g] == (!On(g) ? 41 + g : g < 4 ? 331 + g : kGuestTable[g].name_picture));

  int files = 0, loans = 0, most = 0, last = 0;
  for (const std::wstring& folder : {g_data + L"\\scenario", g_ps2_battles})
    for (int s = 0; s < 70; ++s) {
      wchar_t name[40];
      swprintf_s(name, L"\\%02dsn_e.bin", s);
      BattleFile old{Load((folder + name).c_str())};
      if (old.b.empty()) continue;
      BattleFile now = old;
      dw6::game::Slot42FixScenario(now.b.data());
      ++files;
      const auto places = old.units();
      std::vector<int> moved(41 + g_top, 0);  // stock unit type -> where it is now
      size_t changed = 0;
      for (const uint32_t at : places) {
        const uint32_t a = U32(old.b.data(), at), b = U32(now.b.data(), at);
        if (a < 41 || a > 40u + g_top) { CHECK(a == b); continue; }
        CHECK(b != a && (!moved[a] || moved[a] == static_cast<int>(b)));
        moved[a] = b;
      }
      for (size_t i = 0; i + 4 <= old.b.size(); i += 4) {
        if (U32(old.b.data(), i) == U32(now.b.data(), i)) continue;
        ++changed;
        CHECK(std::find(places.begin(), places.end(), i) != places.end());
      }
      int here = 0;
      for (int u = 41; u <= 40 + g_top; ++u) {
        const int r = moved[u];
        if (!r) continue;
        ++here;
        CHECK(u == 41 ? r == 331 : r >= 57 && r <= 325);
        // Everything that belongs to the officer who was there: his row (kingdom, voice, body, moves, weapon, values), his
        // name and the picture of it.
        CHECK(table[r][0] == r && !std::memcmp(&table[r][1], &was[u][1], 68));
        CHECK(!std::strcmp(names[r], u == 41 ? "Yi Ji" : g_old_names[u].c_str()));
        CHECK(UnitName(r) == (u == 41 ? start[331] : u));
        if (u > 41)
          for (int sec : {3, 5, 11})  // the number was free in this battle
            for (uint32_t p = old.head(sec); p + 4 <= old.head(sec) + old.head(sec + 1); p += 4) CHECK(U32(old.b.data(), p) != static_cast<uint32_t>(r));
      }
      loans += here - (moved[41] != 0);
      most = std::max(most, here);
      // Everybody else's row, name and picture: as before, also the rows that the last battle had borrowed.
      for (int r = 0; r < 467; ++r) {
        if ((r >= 41 && r <= 40 + g_top) || r == 331 || std::find(moved.begin(), moved.end(), r) != moved.end()) continue;
        CHECK(stock_row(r) && (r >= 0x14C || UnitName(r) == start[r]) && (r >= 394 || names[r] == g_old_names[r]));
      }
      if (s == 32 || s == 43) {
        std::printf("scenario %d:", s);
        for (int u = 41; u <= 40 + g_top; ++u) if (moved[u]) std::printf(" %d (%s) -> %d, name cell %d;", u, names[moved[u]], moved[u], UnitName(moved[u]));
        std::printf(" %zu entries\n", changed);
      }

      // The interim save in this battle: FUN_00528a90 has written the unit types of the moment. For every pair of players.
      static uint8_t image[0x10000];
      const auto place = [&](int kind, int i) {
        const uint32_t base[] = {0x5400 + 0x1C, 0x5400 + 0x1E, 0x7480 + 0x16, 0xE9B0 + 0x14, 0xFA18 + 8, 0xFAA8 + 8};
        const uint32_t step[] = {0x68, 0x68, 0x64, 0x1C, 2, 2};
        return reinterpret_cast<uint16_t*>(image + base[kind] + i * step[kind]);
      };
      const int count[] = {80, 80, 300, 150, 50, 50};
      for (const auto& [one, two] : {std::pair{10, g_nobody}, {41, g_nobody}, {40 + g_top, g_nobody}, {10, 40 + g_top}, {40 + g_top, 41}, {42, 3}}) {
        if ((!menghuo && (one == 41 || two == 41)) || (!On(1) && one == 42)) continue;
        Players(one, two);
        std::vector<int> kinds = {one};
        if (two != g_nobody) kinds.push_back(two);
        for (const uint32_t at : places) if (U32(now.b.data(), at) < 467) kinds.push_back(U32(now.b.data(), at));
        kinds.push_back(0x1D3);
        std::memset(image, 0xEE, sizeof(image));
        size_t k = 0;
        for (int kind = 0; kind < 6; ++kind) for (int i = 0; i < count[kind]; ++i) *place(kind, i) = static_cast<uint16_t>(kinds[k++ % kinds.size()]);
        const std::vector<uint8_t> before(image, image + sizeof(image));
        uint8_t* fn = reinterpret_cast<uint8_t*>(0x528A90);
        fn[0] = 0xC2, fn[1] = 4, fn[2] = 0;
        ResetStack();
        g_stack[0] = reinterpret_cast<uint32_t>(image);
        const Regs regs = RunSite(SiteOf("SNAPSHOT"), false, {1, 2, 3, 4, 5, 6, 7, 0});
        CHECK(regs.edi == 1 && regs.esi == 2 && regs.ebp == 3 && regs.ebx == 4 && g_out_esp == g_saved_esp - 128 + 4);
        const auto stock_of = [&](int type) {
          for (int u = 41; u <= 40 + g_top; ++u) if (moved[u] && moved[u] == type && u != one && u != two) return u;
          return type;
        };
        size_t touched = 0;
        k = 0;
        for (int kind = 0; kind < 6; ++kind) for (int i = 0; i < count[kind]; ++i, ++k) {
          const int type = kinds[k % kinds.size()], stored = *place(kind, i);
          if (stored != stock_of(type) && ++g_fail < 20) std::printf("FAIL scenario %d, players %d %d: type %d stored as %d\n", s, one, two, type, stored);
          touched += stored != type;
        }
        size_t differ = 0;
        for (size_t i = 0; i < sizeof(image); i += 2) differ += std::memcmp(image + i, &before[i], 2) != 0;
        CHECK(differ == touched);  // nothing else in the image

        // Back, by the game's own functions where they only copy; into the objects that each hook gets.
        static uint8_t object[0x300];
        static uint16_t beaten[60];
        for (int i = 0; i < 80; ++i) {
          std::memset(object, 0, sizeof(object));
          RunSite(SiteOf("ARMYBACK"), false, {1, 2, 3, 4, 5, reinterpret_cast<uint32_t>(image) + 0x5400 + i * 0x68, reinterpret_cast<uint32_t>(object), 0});
          CHECK(U32(object, 0x44) == static_cast<uint32_t>(*reinterpret_cast<const uint16_t*>(&before[0x541C + i * 0x68])) &&
                U32(object, 0x48) == static_cast<uint32_t>(*reinterpret_cast<const uint16_t*>(&before[0x541E + i * 0x68])));
        }
        for (int p = 0; p < 2; ++p) {
          std::memset(object, 0, sizeof(object));
          U32(object, 0x6C) = reinterpret_cast<uint32_t>(beaten);
          U32(object, 0x70) = 50;
          const Regs b = RunSite(SiteOf("PLAYERBACK"), false, {1, 2, 3, 4, 5, reinterpret_cast<uint32_t>(image) + 0xFA18 + p * 0x90, reinterpret_cast<uint32_t>(object), 0});
          CHECK(b.eax == reinterpret_cast<uint32_t>(object) && b.edi == 1 && b.esi == 2);
          uint32_t n = 0;
          for (int i = 0; i < 50; ++i) {
            const uint16_t v = *reinterpret_cast<const uint16_t*>(&before[0xFA18 + p * 0x90 + 8 + 2 * i]);
            if (v == 0x1D3) break;
            CHECK(beaten[i] == v);
            ++n;
          }
          CHECK(n && U32(object, 0x74) >= n);
        }
        uint8_t* unit = reinterpret_cast<uint8_t*>(0x42E820);  // as its two lines for this field: movzx edx,[ecx+16h]; mov [eax+30h],edx
        std::memcpy(unit, "\x0F\xB7\x51\x16\x89\x50\x30\xC3", 8);
        for (int i = 0; i < 300; ++i) {
          const uint32_t o = reinterpret_cast<uint32_t>(object);
          RunSite(SiteOf("UNITBACK"), false, {o, 2, 3, 4, 5, reinterpret_cast<uint32_t>(image) + 0x7480 + i * 0x64, o, 0});
          CHECK(U32(object, 0x30) == *reinterpret_cast<const uint16_t*>(&before[0x7496 + i * 0x64]));
        }
        for (int i = 0; i < 150; ++i) {
          const Regs b = RunSite(SiteOf("PERSONBACK"), false, {1, reinterpret_cast<uint32_t>(image) + 0xE9B0 + i * 0x1C, 3, 4, 5, 6, 7, 0});
          CHECK(b.ebx == *reinterpret_cast<const uint16_t*>(&before[0xE9C4 + i * 0x1C]) && b.eax == 7 * 0x268 && b.ecx == 6 && b.edx == 5);
        }
      }
      // An interim save of today's version, with Meng Huo there: Yi Ji is 331 in it, the others have their stock number.
      Players(10, g_nobody);
      const auto person = [&](uint32_t type) {
        U32(image, 0x14) = type;
        return RunSite(SiteOf("PERSONBACK"), false, {1, reinterpret_cast<uint32_t>(image), 3, 4, 5, 6, 7, 0}).ebx;
      };
      CHECK(person(331) == 331 && person(41) == (moved[41] ? 331u : 41u));
      for (int u = 42; u <= 40 + g_top; ++u) CHECK(person(u) == static_cast<uint32_t>(moved[u] ? moved[u] : u));
      last = s;
    }
  std::printf("battles: %d files, %d unit types borrowed a row, at most %d moved in one, last %d\n", files, loans, most, last);
  CHECK(files >= 50);
}

// ---- save files --------------------------------------------------------------------------------------------------
static void ReadAndLoad() {
  ReadSave();
  DoLoad();
}
static void StoreAndWrite() {
  DoStore();
  WriteSave();
}
static std::vector<uint8_t> Staging() { return {staging, staging + kSize}; }

static void SecondFileTest(const std::vector<uint8_t>& save);

static void SaveTest(const std::vector<uint8_t>& save, const wchar_t* real_guests) {
  const bool menghuo = On(0);
  // The officer this is about: the last one of the first file who is on, or Orochi in the build with the made-up ones.
  int he = g_only_orochi ? (std::min)(40 + g_top, 48) : 42;
  while (he > 41 && !On(he - 41)) --he;
  DeleteFileW((g_dir + L"save_guests2.dat").c_str());
  const uint32_t weapon = kGuestTable[he - 41].weapon_group * 3u, slot = 0x4C + (he - 41) * 0xA8, old_weapon = 144 + 3 * (he - 41);
  NewSaves();
  CHECK(U32(live, 0x334C) == static_cast<uint32_t>(g_nobody) && U32(staging, 0x334C) == 41);
  for (int c = 0; c < g_nobody; ++c) CHECK(RecordOf(c) == LiveRecord(c));
  CHECK(RecordOf(g_nobody) == LiveRecord(0));
  for (int g = 0; g < g_top; ++g) CHECK((LiveRecord(41 + g)[0xA4] != 0) == On(g) && U32(LiveRecord(41 + g), 8) == kGuestTable[g].weapon_group * 3u);

  if (he == 41) return SecondFileTest(save);  // only officers of the second file are on

  // Records in a file of the version before the added officers.
  struct Case { const char* what; uint32_t at, value; bool open, played; } cases[] = {
      {"fresh", 8, old_weapon, false, false}, {"fresh, open", 8, old_weapon, true, false}, {"one skill", 0, 1, false, true},
      {"last weapon", 8, 48, false, true}, {"title", 0x90, 1, false, true}, {"level", 0x94, 1, false, true},
      {"experience", 0x98, 7, false, true}, {"points", 0x9C, 1, false, true}, {"outfit", 0x8C, 1, false, true},
      {"a weapon found", 0x18, 146, false, true}, {"count at +A0", 0xA0, 1, false, true}};
  for (const Case& c : cases) {
    auto g = MakeGuests(0x305, 0, 40, 12, 5000, 3, true);
    auto r = OldFresh(he);
    U32(r.data(), c.at) = c.value;
    r[0xA4] = c.open;
    for (int i = 1; i < 8; ++i) std::memcpy(g.record() + i * 0xA8, 41 + i == he ? r.data() : OldFresh(41 + i).data(), 0xA8);
    g.Write();
    std::memcpy(staging, save.data(), kSize);
    ReadAndLoad();
    auto want = r;
    if (!c.played) U32(want.data(), 8) = weapon;
    want[0xA4] = 1;
    if (std::memcmp(LiveRecord(he), want.data(), 0xA8)) ++g_fail, std::printf("FAIL record %d, %s\n", he, c.what);
    CHECK(!std::memcmp(LiveRecord(41), g.record(), 0xA4) && (LiveRecord(41)[0xA4] != 0) == menghuo);
    StoreAndWrite();
    CHECK(Staging() == save);  // stock, to the byte
    const auto disk = GuestsOnDisk();
    CHECK(disk.size() == 1424 && !std::memcmp(&disk[0x4C], g.record(), 0xA8) && !std::memcmp(&disk[slot], want.data(), 0xA8));
    for (int i = 1; i < 8; ++i)  // whoever is off or missing: his record goes through unchanged
      if (i >= g_top || !On(i)) CHECK(!std::memcmp(&disk[0x4C + i * 0xA8], g.record() + i * 0xA8, 0xA8));
  }
  if (real_guests) {
    CHECK(CopyFileW(real_guests, (g_dir + L"save_guests.dat").c_str(), FALSE));
    const auto was = GuestsOnDisk();
    // From the released version (nobody behind Meng Huo known yet) or from a later one, where some have been played.
    bool untouched[8] = {};
    for (int i = 1; i < 8; ++i) untouched[i] = !std::memcmp(&was[0x4C + i * 0xA8], OldFresh(41 + i).data(), 0xA8);
    for (int pass = 0; pass < 2; ++pass) {
      std::memcpy(staging, save.data(), kSize);
      ReadAndLoad();
      CHECK((!untouched[he - 41] || U32(LiveRecord(he), 8) == weapon) && !std::memcmp(LiveRecord(0), save.data() + 0xB58, 41 * 0xA8));
      CHECK(!std::memcmp(LiveRecord(41), &was[0x4C], 0xA4));
      StoreAndWrite();
      const auto now = GuestsOnDisk();
      CHECK(Staging() == save && now.size() == was.size() && !std::memcmp(&now[0x4C], &was[0x4C], 0xA8));
      int differ = 0;
      for (size_t i = 0; i < 1420; ++i) differ += now[i] != was[i];
      if (!pass) std::printf("the given files: save.dat as it was, save_guests.dat differs in %d bytes, none of them Meng Huo's\n", differ);
      int fresh = 0;
      for (int g = 1; g < 8; ++g) {
        if (untouched[g]) fresh += g < g_top && On(g);
        else CHECK(!std::memcmp(&now[0x4C + g * 0xA8], &was[0x4C + g * 0xA8], 0xA8));  // what he has earned stays
      }
      if (g_only_orochi) CHECK(differ == 2 * fresh);  // of each his first weapon and "open"
    }
  }

  // He plays, is suspended, and stands in the ranking.
  std::memcpy(staging, save.data(), kSize);
  ReadAndLoad();
  U32(live, 0x335C) = he;
  U32(live, 0x3360) = 5;
  live[0x33D08] = 1;
  live[0x2BF6 + 2] = static_cast<uint8_t>(he);
  U32(LiveRecord(he), 0x98) = 777;
  StoreAndWrite();
  auto disk = Staging();
  CHECK(U32(staging, 0x335C) == 41 && U32(staging, 0x3360) == 5 && staging[0x2BF8] == 41 && staging[0x33D08] == 0);
  for (uint32_t o : {0x334Cu, 0x335Cu, 0x3360u}) CHECK(U32(staging, o) <= 41);
  for (int i = 0; i < 50; ++i) CHECK(staging[0x2BF8 + 4 * i] <= 41);
  std::memset(live, 0, kSize);
  ReadAndLoad();
  CHECK(U32(live, 0x335C) == static_cast<uint32_t>(he) && U32(live, 0x3360) == 5 && live[0x2BF8] == he && live[0x33D08] == 1 && U32(LiveRecord(he), 0x98) == 777);
  // The next result screen deletes it, as in the original.
  live[0x33D08] = 0;
  StoreAndWrite();
  CHECK(staging[0x33D08] == 0 && GuestsOnDisk()[8 + 12 + 53] == 0);
  ReadAndLoad();
  CHECK(live[0x33D08] == 0);
  // Another save.dat: his progress stays, the interim save in it is that file's own business.
  std::memcpy(staging, disk.data(), kSize);
  WriteSave();
  std::memcpy(staging, save.data(), kSize);
  staging[0x100] ^= 1;
  ReadAndLoad();
  CHECK(U32(LiveRecord(he), 0x98) == 777 && live[0x33D08] == save[0x33D08]);

  // For the runs without him: his interim save, and one of Meng Huo's.
  for (int officer : {he, 41}) {
    if (officer == 41 && (!menghuo || he != 42)) continue;
    std::memcpy(staging, save.data(), kSize);
    ReadAndLoad();
    U32(live, 0x335C) = officer;
    U32(live, 0x3360) = g_nobody;
    live[0x33D08] = 1;
    live[0x2BF8] = static_cast<uint8_t>(he);
    StoreAndWrite();
    const std::wstring to = g_dir + (officer == 41 ? L"menghuo" : he == 42 ? L"orochi" : L"later");
    std::ofstream(to + L".save", std::ios::binary).write(reinterpret_cast<char*>(staging), kSize);
    CHECK(CopyFileW((g_dir + L"save_guests.dat").c_str(), (to + L".guests").c_str(), FALSE));
  }

  SecondFileTest(save);
}

// The second file: only there with an officer behind 48 who is on, with the same layout and its own checksum.
static void SecondFileTest(const std::vector<uint8_t>& save) {
  if (g_top > 8) {  // written once, as every save does
    std::memcpy(staging, save.data(), kSize);
    ReadAndLoad();
    StoreAndWrite();
  }
  const std::wstring second = g_dir + L"save_guests2.dat";
  CHECK((GetFileAttributesW(second.c_str()) != INVALID_FILE_ATTRIBUTES) == (g_top > 8));
  if (g_top > 8) {
    const int late = g_only_orochi ? 40 + g_top : 50, at = late - 49;  // the last one, and 49 beside him
    std::memcpy(staging, save.data(), kSize);
    ReadAndLoad();
    const bool both = late > 49 && On(8);
    if (both) U32(LiveRecord(49), 0x98) = 4949;
    U32(LiveRecord(late), 0x98) = 5050;
    U32(LiveRecord(44), 0x98) = 4444;
    live[0x2BF8] = static_cast<uint8_t>(late), live[0x2BFC] = 44;
    const int early = On(3) ? 44 : g_nobody;
    StoreAndWrite();
    auto two = Load(second.c_str());
    const auto one = GuestsOnDisk();
    CHECK(two.size() == 1424 && U32(two.data(), 0x4C + at * 0xA8 + 0x98) == 5050 && two[20 + 3] == late && one[20 + 3] == 0 && one[20 + 4] == 44);
    CHECK(U32(two.data(), 16) == SaveCrc32(staging, kSize) && !std::memcmp(two.data(), one.data(), 20));
    ReadAndLoad();
    CHECK(live[0x2BF8] == late && live[0x2BFC] == early && U32(LiveRecord(late), 0x98) == 5050 && U32(LiveRecord(44), 0x98) == 4444);
    if (both) CHECK(U32(two.data(), 0x4C + 0x98) == 4949 && U32(LiveRecord(49), 0x98) == 4949);
    // It belongs to another save.dat: its numbers are dropped, the first file's are not.
    U32(two.data(), 16) ^= 1;
    U32(two.data(), 1420) = SaveCrc32(two.data(), 1420);
    std::ofstream(second, std::ios::binary).write(reinterpret_cast<char*>(two.data()), 1424);
    ReadAndLoad();
    CHECK(live[0x2BF8] == g_nobody && live[0x2BFC] == early && U32(LiveRecord(late), 0x98) == 5050);
    // It is missing: officers 49-56 start fresh, the others stay.
    DeleteFileW(second.c_str());
    ReadAndLoad();
    CHECK(U32(LiveRecord(late), 0x98) == 0 && U32(LiveRecord(44), 0x98) == 4444 && LiveRecord(late)[0xA4] == 1);
    // So it is after an old backup without it.  The next save makes it again, whole and with what he has earned since.
    U32(LiveRecord(late), 0x98) = 60;
    StoreAndWrite();
    two = Load(second.c_str());
    CHECK(two.size() == 1424 && U32(two.data(), 0x4C + at * 0xA8 + 0x98) == 60 && U32(two.data(), 16) == SaveCrc32(staging, kSize));
    ReadAndLoad();
    CHECK(U32(LiveRecord(late), 0x98) == 60 && U32(LiveRecord(44), 0x98) == 4444);
    // Damaged, cut short, empty: as if it were missing, nobody else loses anything, and the next save repairs it.
    for (size_t size : {1424u, 1423u, 100u, 0u}) {
      auto bad = two;
      bad[0x4C + at * 0xA8 + 0x98] ^= 1;
      std::ofstream(second, std::ios::binary).write(reinterpret_cast<char*>(bad.data()), size);
      ReadAndLoad();
      CHECK(U32(LiveRecord(late), 0x98) == 0 && U32(LiveRecord(44), 0x98) == 4444 && LiveRecord(late)[0xA4] == 1);
      StoreAndWrite();
      auto now = Load(second.c_str());
      CHECK(now.size() == 1424 && U32(now.data(), 1420) == SaveCrc32(now.data(), 1420) && U32(now.data(), 0x4C + at * 0xA8 + 0x98) == 0);
    }
    std::printf("save_guests2.dat: made, read again, foreign, missing, damaged - as it must be\n");
  } else if (kGuests > 8 && g_only_orochi) {
    // His file is there, but he is switched off: what he has earned goes through unchanged, and the file stays with its save.dat.
    auto two = GuestsOnDisk();
    for (int i = 0; i < 8; ++i) U32(&two[0x4C + i * 0xA8], 0x98) = 5050 + i;
    U32(two.data(), 1420) = SaveCrc32(two.data(), 1420);
    std::ofstream(second, std::ios::binary).write(reinterpret_cast<char*>(two.data()), 1424);
    std::memcpy(staging, save.data(), kSize);
    ReadAndLoad();
    StoreAndWrite();
    auto now = Load(second.c_str());
    CHECK(now.size() == 1424 && !std::memcmp(&now[0x4C], &two[0x4C], 8 * 0xA8) && U32(now.data(), 16) == SaveCrc32(staging, kSize));
    CHECK(Staging() == save && U32(now.data(), 1420) == SaveCrc32(now.data(), 1420));
    DeleteFileW(second.c_str());
  }
}

// ---- modes ---------------------------------------------------------------------------------------------------------
static LONG CALLBACK Crash(EXCEPTION_POINTERS* e) {
  std::printf("exception %08lX at %p, address %08X\n", e->ExceptionRecord->ExceptionCode, e->ExceptionRecord->ExceptionAddress,
              static_cast<unsigned>(e->ExceptionRecord->NumberParameters > 1 ? e->ExceptionRecord->ExceptionInformation[1] : 0));
  return EXCEPTION_CONTINUE_SEARCH;
}
// `guests`: who is switched on. The files of all of them are there, but not Meng Huo's without him.
static void GuestsTest(const std::vector<uint8_t>& save, uint32_t guests, const wchar_t* real_guests) {
  if (!g_only_orochi) guests |= (1u << kGuests) - 2;
  g_guests = guests;
  g_top = dw6::game::CountUpTo(guests);
  std::printf("added officers %X, up to %d\n", guests, 40 + g_top);
  AddVectoredExceptionHandler(1, Crash);
  g_code = static_cast<uint8_t*>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  RemoveKit();
  InstallKit(true);
  if (g_only_orochi && (guests == 3 || guests == (1u << kReal) - 1) && !g_set_lubu) DamageTest();
  InstallSets();
  if (g_set_lubu && !g_set_fourth) BadSetsTest();
  if (!On(0)) DeleteFileW((g_dir + L"mods\\guests\\menghuo\\body.g1m").c_str());
  std::vector<int> before;
  for (int c = 0; c < 41; ++c) before.push_back(Kingdom(c));
  for (int g = 0; g < kReal; ++g) g_settings.*kGuestTable[g].setting = On(g);
  InstallMovesets();
  InstallSlot42();
  g_nobody = 41 + g_top;
  for (void (*call)() : dw6::game::g_when_opened42) call();
  CHECK(dw6::game::g_when_opened42.empty() == !g_set_lubu);
  CHECK(Slot42Records() && dw6::game::Slot42LastOfficer() == 40 + g_top && !dw6::game::Slot42GuestActive(40));
  for (int g = 0; g < 17; ++g) CHECK(dw6::game::Slot42GuestActive(41 + g) == (g < g_top && On(g)));
  if (!Slot42Records()) return;
  for (int c = 0; c < 41; ++c) CHECK(Kingdom(c) == before[c]);
  SaveTest(save, real_guests);
  OfficerTest();
  PictureTest();
  FanTest();
  EndsTest();
  SetsTest();
  BattleTest();
  ListsTest();
}

// The voices of `guests`; those in `files` have theirs. His is Orochi's from his kit, else, and for the made-up
// officers, Meng Huo's: only its places matter here. `kind`: 'd' the file of who has none is there, but cut short.
// The voice language: 0 English, with both files there. 'j' Japanese, both there. 'e' Japanese, only the English file.
// 'k' English, only the Japanese file. 'x' Japanese, both there, the Japanese one cut short.
static void OwnVoicesTest(uint32_t guests, uint32_t files, const wchar_t* menghuo_voice, wchar_t kind) {
  const bool damaged = kind == L'd', japanese_there = kind != L'e' && !damaged, english_there = kind != L'k';
  const std::wstring used = kind == L'j' || kind == L'k' ? L"voice_jp.bin" : L"voice.bin";
  g_settings.voice_language = kind == L'j' || kind == L'e' || kind == L'x';
  using dw6::game::VoiceGroupOf;
  if (!g_only_orochi) guests |= (1u << kGuests) - 2, files |= files & 2 ? (1u << kGuests) - (1u << kReal) : 0;
  g_guests = guests;
  g_code = static_cast<uint8_t*>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  RemoveKit();
  InstallKit(true);
  if (!On(0)) DeleteFileW((g_dir + L"mods\\guests\\menghuo\\body.g1m").c_str());
  const auto stone = Load(menghuo_voice);
  auto own = Load((g_kit + L"\\guests\\orochi\\voice.bin").c_str());
  const bool real = g_only_orochi && !own.empty();
  if (!real) own = stone;
  for (int g = 0; g < kReal; ++g) {
    const auto& file = g ? own : stone;
    const std::vector<uint8_t> cut(file.begin(), file.end() - 20);  // the last clip
    for (const wchar_t* name : {L"voice.bin", L"voice_jp.bin"}) {
      const bool japanese = name[5] == L'_';
      DeleteFileW((g_dir + L"mods\\" + FolderOf(g) + name).c_str());
      if (files >> g & 1 && (japanese ? japanese_there : english_there))
        Put(FolderOf(g) + name, japanese && kind == L'x' ? cut : file);
      else if (damaged) Put(FolderOf(g) + name, cut);
    }
  }
  for (int g = 0; g < kGuests; ++g) {
    const bool file = files >> g & 1;
    if (On(g) && (file || (g && kGuestTable[g].moves & dw6::game::kMovesOwnVoice)))
      g_owners.push_back({g, file ? g ? own : stone : std::vector<uint8_t>(), 0}), g_wide |= g > 1;
  }
  std::printf("own voices: officers %X, files %X, %zu owners, %ls%s\n", guests, files, g_owners.size(), used.c_str(),
              real ? ", his real file" : "");
  auto* table = reinterpret_cast<int32_t(*)[18]>(0x76AC28);
  std::memcpy(table, g_units.data(), g_units.size());
  VoicePrepare();
  const auto stock = VoicePass();
  for (int g = 0; g < kReal; ++g) g_settings.*kGuestTable[g].setting = On(g);
  InstallMovesets();
  InstallSlot42();
  std::memcpy(table, g_units.data(), g_units.size());
  *reinterpret_cast<uint8_t*>(0x423F10) = 0xC3;
  for (int pass = 0; pass < 2; ++pass) RunSite(SiteOf("UNITTABLE"), false, {});
  const auto* entries = reinterpret_cast<const uint32_t(*)[5]>(0x775808 + 0x240);  // one covers all voice files
  uint32_t first = ~0u, end = 0;
  size_t next = 0;
  for (auto& o : g_owners) {
    if (o.file.empty()) continue;
    while (next < dw6::game::g_paths42.size() && dw6::game::g_paths42[next].find(L"\\voice") == std::wstring::npos) ++next;
    CHECK(next < dw6::game::g_paths42.size() && dw6::game::g_paths42[next].ends_with(FolderOf(o.guest) + used));
    o.base = Off(static_cast<int>(next));
    first = (std::min)(first, o.base), end = (std::max)(end, o.base + 100 + static_cast<uint32_t>(next));
    ++next;
  }
  for (auto& o : g_owners) if (!o.file.empty()) o.base -= first;
  if (end) CHECK(entries[0x46F][0] == end - first && entries[0x46F][1] == first && !entries[0x46F][2] && !entries[0x46F][3]);
  for (const auto& o : g_owners) CHECK(table[41 + o.guest][2] == VoiceGroupOf(o.guest));
  for (int g = 0; g < kGuests; ++g)  // the others have their stand-in's voice
    if (dw6::game::Slot42GuestActive(41 + g) && !OwnerOf(g)) CHECK(table[41 + g][2] == table[kGuestTable[g].stand_in][2]);
  for (int r = 57; r < 467; ++r) CHECK(table[r][2] < 52);
  VoiceCompare(stock, VoicePass());
  if (real && files & 2) TagTest(*OwnerOf(1));
}

// A save with an interim save and a ranking line of officer `he`, while he is off (or Meng Huo's, who is on).
static void SavesWithout(const wchar_t* who, int he) {
  const auto stored = Load((g_dir + who + L".save").c_str());
  CHECK(stored.size() == kSize && CopyFileW((g_dir + who + L".guests").c_str(), (g_dir + L"save_guests.dat").c_str(), FALSE));
  if (stored.size() != kSize) return;
  const auto guests = GuestsOnDisk();
  const bool off = !dw6::game::Slot42GuestActive(he);
  const auto nobody = static_cast<uint32_t>(g_nobody);
  std::memcpy(staging, stored.data(), kSize);
  ReadAndLoad();
  CHECK(U32(live, 0x335C) == (off ? nobody : he) && U32(live, 0x3360) == nobody && (live[0x33D08] != 0) == !off);
  CHECK(live[0x2BF8] == (off ? nobody : he == 41 ? nobody : he));
  if (off) CHECK(LiveRecord(he)[0xA4] == 0 && !std::memcmp(LiveRecord(he), &guests[0x4C + (he - 41) * 0xA8], 0xA4));
  StoreAndWrite();
  // The interim save comes back to the files unchanged; his place in the ranking is "nobody" from now on.
  CHECK(Staging() == stored);
  auto now = GuestsOnDisk();
  CHECK(now[20 + 3] == 0 && guests[20 + 3] >= 42 && now[20 + 1] == guests[20 + 1] && now[20 + 53] == guests[20 + 53] && (now[20 + 53] != 0) == off);
  now[20 + 3] = guests[20 + 3];
  if (g_only_orochi) CHECK(!std::memcmp(&now[0x4C + (he - 41) * 0xA8], &guests[0x4C + (he - 41) * 0xA8], 0xA8));
  CHECK(!std::memcmp(now.data(), guests.data(), 20 + 56));
  if (!off) return;
  std::ofstream(g_dir + L"back.save", std::ios::binary).write(reinterpret_cast<char*>(staging), kSize);
  CHECK(CopyFileW((g_dir + L"save_guests.dat").c_str(), (g_dir + L"back.guests").c_str(), FALSE));
  // Unless somebody makes a new one.
  live[0x33D08] = 1;
  U32(live, 0x335C) = 7;
  StoreAndWrite();
  now = GuestsOnDisk();
  CHECK(staging[0x33D08] == 1 && U32(staging, 0x335C) == 7 && now[20 + 1] == 0 && now[20 + 53] == 0);
}

// Da Qiao's interim save (from the run with all four) in a run without her, and then with her again.
static void OffOnTest(uint32_t guests, bool back) {
  std::printf("saves: added officers %X, %s\n", guests, back ? "she is back" : "she is off");
  g_code = static_cast<uint8_t*>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  RemoveKit();
  InstallKit(true);
  for (int g = 0; g < kReal; ++g) g_settings.*kGuestTable[g].setting = guests >> g & 1;
  if (!back && (guests & 8)) DeleteFileW((g_dir + L"mods\\" + FolderOf(3) + L"weapon.g1t").c_str());  // on, but damaged
  InstallMovesets();
  InstallSlot42();
  g_nobody = dw6::game::Slot42LastOfficer() + 1;
  CHECK(Slot42Records() && dw6::game::Slot42GuestActive(44) == back);
  *reinterpret_cast<uint8_t**>(0x75C600) = live;
  if (!back) return SavesWithout(L"later", 44);
  const auto stored = Load((g_dir + L"back.save").c_str()), was = Load((g_dir + L"later.guests").c_str());
  CHECK(CopyFileW((g_dir + L"back.guests").c_str(), (g_dir + L"save_guests.dat").c_str(), FALSE) && stored.size() == kSize);
  std::memcpy(staging, stored.data(), kSize);
  ReadAndLoad();
  CHECK(U32(live, 0x335C) == 44 && U32(live, 0x3360) == 45 && live[0x33D08] == 1 && live[0x2BF8] == 45);
  for (int g = 0; g < 4; ++g) CHECK(!std::memcmp(LiveRecord(41 + g), &was[0x4C + g * 0xA8], 0xA8));
  CHECK(U32(LiveRecord(44), 0x98) == 777);
}

// Orochi is switched on but not (completely) there, or was there when the save was written and is off now: the
// same exe bytes as with Meng Huo alone, and his numbers read as "nobody".
static void WithoutTest(bool menghuo, bool wanted) {
  std::printf("Orochi %s, Meng Huo %s\n", wanted ? "wanted, but damaged" : "off", menghuo ? "on" : "off");
  g_code = static_cast<uint8_t*>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  RemoveKit();
  InstallKit(true);
  Put(L"guests\\orochi\\moves.bin", std::vector<uint8_t>(5000, 1));
  auto* image = reinterpret_cast<uint8_t*>(0x401000);
  constexpr size_t kCode = 0x774000 - 0x401000;
  const std::vector<uint8_t> before(image, image + kCode);
  g_settings.menghuo = menghuo;
  g_settings.orochi = wanted;
  InstallMovesets();
  InstallSlot42();
  CHECK((Slot42Records() != nullptr) == menghuo && dw6::game::Slot42LastOfficer() == (menghuo ? 41 : 40) && !dw6::game::Slot42GuestActive(42));
  uint32_t bytes = 0, sum = 2166136261u;
  for (size_t i = 0; i < kCode; ++i)
    if (image[i] != before[i]) ++bytes, sum = (sum ^ static_cast<uint32_t>(i)) * 16777619u;
  std::printf("changed bytes of the exe: %u, places %08X\n", bytes, sum);  // main compares the runs
  g_result = {bytes, sum};
  CHECK(!std::strcmp(reinterpret_cast<const char* const*>(0x74F3C8)[42], g_old_names[42].c_str()));
  if (!menghuo) return;
  CHECK(Kingdom(42) == 4 && RecordOf(42) == LiveRecord(0));
  *reinterpret_cast<uint8_t**>(0x75C600) = live;
  SavesWithout(L"orochi", 42);
  SavesWithout(L"menghuo", 41);
}
