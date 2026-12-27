// Part 2 of slot42_test.cpp: Meng Huo in slot 41 (game/slot42_content.cpp).
//
// Each inline hook runs next to the instructions it replaced, with the same registers and stack, over every
// value the tested register can have: all registers and the condition flags must agree for everyone but him.

struct Regs { uint32_t edi, esi, ebp, ebx, edx, ecx, eax, flags; };
static uint32_t g_stack[32];
static Regs g_io;
static uint32_t g_target, g_saved_esp;
static uint8_t* g_code;  // executable scratch
static uint32_t g_scratch[64];
static uint32_t g_scratch_top = reinterpret_cast<uint32_t>(g_scratch + 60);

__declspec(naked) static void Run() {  // runs g_target with g_io and a copy of g_stack; it leaves through ToExit
  __asm {
    pushad
    mov g_saved_esp, esp
    sub esp, 128
    mov esi, offset g_stack
    mov edi, esp
    mov ecx, 32
    rep movsd
    mov edi, g_io.edi
    mov esi, g_io.esi
    mov ebp, g_io.ebp
    mov ebx, g_io.ebx
    mov edx, g_io.edx
    mov ecx, g_io.ecx
    mov eax, g_io.eax
    jmp dword ptr [g_target]
  }
}
static uint32_t g_out_esp;
__declspec(naked) static void ToExit() {
  __asm {
    mov g_io.eax, eax
    mov g_out_esp, esp
    mov esp, g_scratch_top  // pushfd must not touch the stack under test
    pushfd
    pop eax
    mov g_io.flags, eax
    mov esp, g_out_esp
    mov g_io.edi, edi
    mov g_io.esi, esi
    mov g_io.ebp, ebp
    mov g_io.ebx, ebx
    mov g_io.edx, edx
    mov g_io.ecx, ecx
    mov esi, esp
    mov edi, offset g_stack
    mov ecx, 32
    cld
    rep movsd
    mov esp, g_saved_esp
    popad
    ret
  }
}
static void Jump(uint8_t* at, const void* to) {
  at[0] = 0xE9;
  *reinterpret_cast<uint32_t*>(at + 1) = reinterpret_cast<uint32_t>(to) - reinterpret_cast<uint32_t>(at) - 5;
}
struct Site42 { const char* name; uint32_t va, len; const char* bytes; };
static const Site42 kContentHooks[] = {
#define HOOK(name, va, len, bytes) {#name, va, len, bytes},
#include "game/slot42_content.inc"
#undef HOOK
#define HOOK_2(name, va, len, bytes) {#name, va, len, bytes},  // written only with an officer behind Meng Huo
#include "game/slot42_content.inc"
#undef HOOK_2
#define HOOK_SHEETS(name, va, len, bytes) {#name, va, len, bytes},  // from the third added officer on
#include "game/slot42_content.inc"
#undef HOOK_SHEETS
#define HOOK_FANS(name, va, len, bytes) {#name, va, len, bytes},    // with Xiao Qiao as a stand-in
#include "game/slot42_content.inc"
#undef HOOK_FANS
#define HOOK_ENDS(name, va, len, bytes) {#name, va, len, bytes},    // with a weapon that is held in the middle
#include "game/slot42_content.inc"
#undef HOOK_ENDS
#define HOOK_WIDE(name, va, len, bytes) {#name, va, len, bytes},    // with fans in another hand, or something else in hers
#include "game/slot42_content.inc"
#undef HOOK_WIDE
#define HOOK_JOINTS(name, va, len, bytes) {#name, va, len, bytes},  // with another weapon for one whose own has joints
#include "game/slot42_content.inc"
#undef HOOK_JOINTS
};
static const Site42 kListSites[] = {
#define HOOK_LISTS(name, va, len, bytes) {#name, va, len, bytes},   // with more than 13 officers in a kingdom
#include "game/slot42_content.inc"
#undef HOOK_LISTS
};
static const Site42& SiteOf(const char* name) {
  for (const auto& s : kContentHooks) if (!std::strcmp(s.name, name)) return s;
  std::printf("no site %s\n", name);
  std::exit(3);
}
// The instructions at a site, before (stock) or after, followed by a jump out.
static Regs RunSite(const Site42& s, bool stock, Regs in) {
  if (stock) {
    std::memcpy(g_code, s.bytes, s.len);
  } else {
    std::memcpy(g_code, reinterpret_cast<void*>(s.va), s.len);
    if (g_code[0] == 0xE8 || g_code[0] == 0xE9)
      *reinterpret_cast<uint32_t*>(g_code + 1) += s.va - reinterpret_cast<uint32_t>(g_code);
  }
  Jump(g_code + s.len, &ToExit);
  g_io = in;
  g_target = reinterpret_cast<uint32_t>(g_code);
  Run();
  return g_io;
}
static uint32_t Cond(const Regs& r) { return r.flags & 0xC1; }  // SF ZF CF
static void ResetStack() { for (int i = 0; i < 32; ++i) g_stack[i] = 0x1000 + i; }

// `set` puts the tested value where the site reads it; `his` is Meng Huo's, and g_span - 1 more officers follow him.
static int g_span = 1;
template <class Set>
static void Same(const char* name, int from, int to, int his, bool flags, Set set) {
  const Site42& s = SiteOf(name);
  int bad = 0;
  for (int v = from; v <= to; ++v) {
    if (his >= 0 && v >= his && v < his + (his == 200 && g_span == 1 ? 2 : g_span)) continue;
    Regs in = {0x11110000, 0x22220000, 0x33330000, 0x44440000, 0x55550000, 0x66660000, 0x77770000, 0};
    ResetStack();
    set(in, v);
    uint32_t keep[32], a_stack[32];
    std::memcpy(keep, g_stack, sizeof(keep));
    const Regs a = RunSite(s, true, in);
    std::memcpy(a_stack, g_stack, sizeof(a_stack));
    std::memcpy(g_stack, keep, sizeof(keep));
    const Regs b = RunSite(s, false, in);
    const uint32_t esp_a = g_out_esp;
    if (std::memcmp(&a, &b, 28) || (flags && Cond(a) != Cond(b)) || std::memcmp(a_stack, g_stack, sizeof(keep)) ||
        esp_a != g_saved_esp - 128)
      if (++bad <= 3) std::printf("%s differs for %d\n", name, v);
  }
  if (bad) ++g_fail;
}
static bool Be(const Regs& r) { return (r.flags & 0x41) != 0; }
static bool Ze(const Regs& r) { return (r.flags & 0x40) != 0; }

static int map_tex(int model, int costume) {  // FUN_004ef840
  int r;
  __asm {
    mov ecx, model
    mov edx, costume
    mov eax, 0x4EF840
    call eax
    mov r, eax
  }
  return r;
}
static uint32_t Off(int file) { return 0x10000u * (file + 1); }

#include "game/slot42_guests.h"
#include "game/slot42_voice.h"
#include "slot42_voice_test.inc"

static void ContentTest(const std::vector<uint8_t>& exe, const std::wstring& data, const wchar_t* voice_file) {
  using dw6::game::InstallSlot42Content;
  g_code = static_cast<uint8_t*>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
  int tex[73][4];
  for (int m = 0; m < 73; ++m) for (int c = 0; c < 4; ++c) tex[m][c] = map_tex(m, c);

  CHECK(!dw6::game::Slot42ContentActive() && Kingdom(41) == 4);
  for (const wchar_t* d : {L"mods", L"mods\\guests", L"mods\\guests\\menghuo", L"mods\\action", L"mods\\action\\weapon",
                           L"mods\\action\\weapon\\model", L"mods\\ui"})
    CreateDirectoryW((g_dir + d).c_str(), nullptr);
  for (const wchar_t* f : {L"guests\\menghuo\\body.g1m", L"guests\\menghuo\\costume_a.g1t", L"guests\\menghuo\\costume_b.g1t",
                           L"guests\\menghuo\\moves.bin", L"guests\\menghuo\\preview.bin2", L"guests\\menghuo\\chara41.lzp",
                           L"action\\weapon\\model\\W147_SoldierRapier0.g1m"})
    std::ofstream(g_dir + L"mods\\" + f, std::ios::binary) << "x";
  // The voice: first the stock code, over the stock unit types.
  auto* table = reinterpret_cast<int32_t(*)[18]>(0x76AC28);
  const auto units = Load((data + L"\\common\\unittype.bin").c_str());
  CHECK(units.size() == 467 * 72);
  std::memcpy(table, units.data(), units.size());
  const auto voice = Load(voice_file);
  g_owners = {{0, voice, 0}};
  VoicePrepare();
  const auto stock_voice = VoicePass();
  CHECK(CopyFileW(voice_file, (g_dir + L"mods\\guests\\menghuo\\voice.bin").c_str(), FALSE));

  const auto write = [](const wchar_t* f, size_t n) {
    std::ofstream o(g_dir + L"mods\\" + f, std::ios::binary);
    for (size_t i = 0; i < n; ++i) o.put(static_cast<char>(i + 1));
  };
  write(L"guests\\menghuo\\skill.bin", 49);
  write(L"ui\\skill_tree.bin", 41 * 392);
  CHECK(!InstallSlot42Content() && !dw6::game::Slot42ContentActive() && Kingdom(41) == 4);  // stock tree file
  write(L"ui\\skill_tree.bin", 42 * 392);
  if (!InstallSlot42Content()) { ++g_fail; std::printf("content not installed\n"); return; }

  // Lists and names.
  CHECK(Kingdom(41) == 3 && Kingdom(42) == 4);
  const auto names = reinterpret_cast<const char* const*>(0x74F3C8);
  CHECK(!std::strcmp(names[41], "Meng Huo") && !std::strcmp(names[331], "Yi Ji"));

  // Loaded records: he is unlocked.
  DoLoad();
  CHECK(Slot42Records()[41 * 0xA8 + 0xA4] == 1 && Slot42Records()[42 * 0xA8 + 0xA4] == 0);

  // Save and reload with him as player 1 and in the ranking; save.dat itself stays stock.
  U32(live, 0x335C) = 41;
  live[0x2BF6 + 2] = 41;
  live[0x2BF6 + 6] = 42;
  const_cast<uint8_t*>(Slot42Records())[41 * 0xA8 + 4] = 88;
  DoStore();
  CHECK(U32(staging, 0x335C) == 41 && U32(staging, 0x3360) == 41 && staging[0x2BF6 + 6] == 41);
  WriteSave();
  std::memset(live, 0, kSize);
  Slot42OnNewSave(live);
  CHECK(Slot42Records()[41 * 0xA8 + 4] == 0 && Slot42Records()[41 * 0xA8 + 0xA4] == 1);
  ReadSave();
  DoLoad();
  CHECK(U32(live, 0x335C) == 41 && U32(live, 0x3360) == 42);
  CHECK(live[0x2BF6 + 2] == 41 && live[0x2BF6 + 6] == 42);
  CHECK(Slot42Records()[41 * 0xA8 + 4] == 88 && Slot42Records()[41 * 0xA8 + 0xA4] == 1);

  // Every table reference: stock rows unchanged.
  struct Ref { const char* t; uint32_t va, was, delta; };
  static const Ref refs[] = {
#define TABLE_REF(t, va, was, delta) {#t, va, was, delta},
#include "game/slot42_content.inc"
#undef TABLE_REF
  };
  const auto stock_of = [&](uint32_t va) {
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS32*>(&exe[*reinterpret_cast<const LONG*>(&exe[0x3C])]);
    const auto* sec = IMAGE_FIRST_SECTION(nt);
    while (va - 0x400000 >= sec->VirtualAddress + sec->SizeOfRawData) ++sec;
    return &exe[va - 0x400000 - sec->VirtualAddress + sec->PointerToRawData];
  };
  for (const Ref& r : refs) {
    const uint32_t now = *reinterpret_cast<uint32_t*>(r.va) - r.delta;
    const std::string t = r.t;
    const size_t n = t == "kStats" ? 41 * 8 : t == "kWeaponNames" ? 123 * 4 : t == "kHeights" ? 72 * 4
                     : t == "kMotionBase" ? 65 * 4 : t == "kPortrait" ? 41 * 16 : 41 * 4;
    CHECK(!std::memcmp(reinterpret_cast<void*>(now), stock_of(r.was - r.delta), n));
  }

  // Files.
  auto* entries = reinterpret_cast<uint32_t(*)[5]>(0x775808 + 0x240);
  const auto ebp = [](Regs& r, int v) { r.ebp = v; };
  Same("BODY", 0, 90, 73, false, ebp);
  Same("TEX", 0, 210, 200, false, ebp);
  Same("MOTION", 0, 80, 65, false, ebp);
  Same("PREVIEW", 0, 80, 65, false, ebp);
  const struct { const char* site; int v; uint32_t entry; int file; } his_files[] = {
      {"BODY", 73, 0x3D8, 0}, {"TEX", 200, 0x46A, 1}, {"TEX", 201, 0x46B, 2}, {"MOTION", 65, 0x46C, 3}, {"PREVIEW", 65, 0x46D, 4}};
  for (const auto& f : his_files) {
    std::memset(entries[f.entry], 0xEE, 20);
    Regs in = {1, 2, static_cast<uint32_t>(f.v), 4, 5, 6, 7, 0};
    const Regs out = RunSite(SiteOf(f.site), false, in);
    const uint32_t* e = entries[f.entry];
    CHECK(out.esi == f.entry && out.eax == 7 && out.ecx == 6 && out.edx == 5 && out.ebx == 4 && out.edi == 1 &&
          out.ebp == static_cast<uint32_t>(f.v));
    CHECK(e[0] == 100u + f.file && e[1] == Off(f.file) && e[2] == 0 && e[3] == 0 && e[4] == 0xEEEEEEEE);
  }

  // Textures.
  for (int m = 0; m < 73; ++m) for (int c = 0; c < 4; ++c) CHECK(map_tex(m, c) == tex[m][c]);
  CHECK(map_tex(73, 0) == 200 && map_tex(73, 1) == 201);
  CHECK(tex[17][0] == 34 && tex[17][1] == 35);  // the stand-in textures
  Same("TEXFLAGS", 0, 160, -1, false, [](Regs& r, int v) { r.ebx = v; });
  {  // the loop now visits 0..161, 200, 201
    std::vector<int> seen;
    Regs r = {};
    do {
      seen.push_back(r.ebx);
      r = RunSite(SiteOf("TEXFLAGS"), false, r);
    } while (seen.size() < 300 && static_cast<int>(r.ebx) <= 201);
    CHECK(seen.size() == 164 && seen[161] == 161 && seen[162] == 200 && seen[163] == 201);
  }

  // Which officer / model / motion set.
  const auto third = [](Regs& r, int v) {  // as after `mov eax,0x55555556; imul v; mov eax,edx`
    r.edx = r.eax = static_cast<uint32_t>((0x55555556ull * v) >> 32);
  };
  Same("WEAPONLOD", 0, 143, -1, false, third);
  Same("WEAPONLOD", 147, 173, -1, false, third);
  for (int v = 144; v < 147; ++v) {
    Regs r = {};
    third(r, v);
    r = RunSite(SiteOf("WEAPONLOD"), false, r);
    CHECK(r.eax == 73 && r.ecx == 0);
  }
  static uint8_t area[0x200];
  const uint32_t at = reinterpret_cast<uint32_t>(area);
  Same("UNITMODEL", 0, 40, 41, false, [&](Regs& r, int v) { r.ecx = at; r.eax = 0x20; *reinterpret_cast<int*>(area + 0xAC) = v; });
  *reinterpret_cast<int*>(area + 0xAC) = 41;
  CHECK(RunSite(SiteOf("UNITMODEL"), false, {0, 0, 0, 0, 0, at, 0x20, 0}).ebx == 73);
  static uint32_t rows[80];
  for (uint32_t i = 0; i < 80; ++i) rows[i] = i * 7;
  const auto generic = [&](Regs& r, int v) { r.edi = reinterpret_cast<uint32_t>(rows); g_stack[3] = v; };
  Same("GENERIC", 0, 70, 65, false, generic);
  {
    Regs r = {};
    generic(r, 65);
    CHECK(RunSite(SiteOf("GENERIC"), false, r).ecx == rows[18]);
    r = {};
    r.ebx = 73;
    CHECK(RunSite(SiteOf("SORTKEY"), false, r).edi == 73);
  }
  Same("SORTKEY", 0, 72, 73, false, [](Regs& r, int v) { r.ebx = v; });

  // Officer-model tests: the flags decide.
  const auto model_byte = [&](uint32_t Regs::*reg) {
    return [&, reg](Regs& r, int v) { r.*reg = at; area[0x0A] = static_cast<uint8_t>(v); };
  };
  const struct { const char* site; uint32_t Regs::*reg; } gates[] = {
      {"GATE1", &Regs::esi}, {"GATE2", &Regs::esi}, {"GATE3", &Regs::esi}, {"GATE4", &Regs::esi}, {"GATE5", &Regs::esi},
      {"GATE6", &Regs::esi}, {"GATE7", &Regs::ecx}, {"GATE8", &Regs::ecx}, {"GATE9", &Regs::ebx}, {"KILLCAM", &Regs::ebp}};
  for (const auto& g : gates) {
    const auto set = model_byte(g.reg);
    Same(g.site, 0, 255, 73, true, set);
    Regs r = {};
    set(r, 73);
    r = RunSite(SiteOf(g.site), false, r);
    CHECK(Be(r) && r.eax == 73);
  }
  for (uint32_t v = 0; v < 256; ++v) {  // its own jle leaves the replaced bytes, so no side by side here
    const Regs r = RunSite(SiteOf("HORSE"), false, {1, 2, 3, 4, 5, 6, v, 0});
    CHECK(Ze(r) == (v <= 0x2F || v == 0x3B || v == 65) && r.eax == v && r.ecx == 6 && r.edx == 5);
  }
  const auto motion = [&](Regs& r, int v) { r.edx = v; r.ecx = at; *reinterpret_cast<uint32_t*>(area + 4) = 0x1234; };
  Same("MOTIONMEM", 0, 80, 65, false, motion);
  {
    Regs r = {};
    ResetStack();
    motion(r, 65);
    r = RunSite(SiteOf("MOTIONMEM"), false, r);
    CHECK(r.edx == 0x1234 && (g_stack[2] >> 24) == 1);
  }
  for (uint32_t top : {0u, 60u, 122u, 200u})
    Same("STARTWEAPON", 0, 50, 41, true, [top](Regs& r, int v) { r.edi = v; r.esi = top; });
  CHECK(RunSite(SiteOf("STARTWEAPON"), false, {41, 122, 0, 0, 0, 0, 0, 0}).ecx == 144);

  // The two jump hooks: mark where they arrive.
  static int landed;
  static uint8_t* mark = g_code + 0x400;
  const auto land = [&](uint32_t va, int id) {
    uint8_t* c = mark;
    c[0] = 0xC7, c[1] = 0x05;  // mov [landed], id
    *reinterpret_cast<uint32_t*>(c + 2) = reinterpret_cast<uint32_t>(&landed);
    *reinterpret_cast<uint32_t*>(c + 6) = id;
    Jump(c + 10, &ToExit);
    Jump(reinterpret_cast<uint8_t*>(va), c);
    mark += 16;
  };
  land(0x4F0375, 1), land(0x4F03B0, 2), land(0x4F03B9, 3), land(0x4FD98E, 4), land(0x4FDA0C, 5);
  for (uint32_t v = 0x29; v < 0x60; ++v) {
    landed = 0;
    const Regs r = RunSite(SiteOf("STAGEHERO"), false, {1, v, 3, 4, 5, 6, 7, 0});
    CHECK(landed == (v == 73 ? 1 : v == 0x42 ? 2 : 3) && r.esi == v && r.edi == 1 && r.ebx == 4);
  }
  for (uint32_t v = 0; v < 0x60; ++v) {
    landed = 0;
    ResetStack();
    g_stack[0x34 / 4] = 0xABC;
    const Regs r = RunSite(SiteOf("COSTUME"), false, {v, 2, 3, 4, 5, 6, 7, 0});
    CHECK(landed == (v <= 0x28 || v == 73 ? 4 : 5) && r.edx == 0xABC && r.edi == v && r.ecx == 6);
  }

  // Replaced calls: stub out the function behind each and look at what reaches it.
  static uint32_t got;
  const auto catcher = [&](uint32_t va, uint8_t arg, uint16_t pop) {  // mov eax,[esp+arg]; mov [got],eax; ret pop
    uint8_t* c = reinterpret_cast<uint8_t*>(va);
    const uint8_t head[] = {0x8B, 0x44, 0x24, arg, 0xA3};
    std::memcpy(c, head, 5);
    *reinterpret_cast<uint32_t*>(c + 5) = reinterpret_cast<uint32_t>(&got);
    c[9] = 0xC2;
    std::memcpy(c + 10, &pop, 2);
  };
  catcher(0x4EF1C0, 8, 0);
  catcher(0x572D30, 4, 0);
  for (int v = 0; v < 80; ++v) {
    ResetStack();
    g_stack[1] = v;
    RunSite(SiteOf("UNITMOTION"), false, {});
    CHECK(got == static_cast<uint32_t>(v == 73 ? 65 : v));
  }
  for (const char* site : {"UIPACK1", "UIPACK2"})
    for (int v = 0; v < 42; ++v) {
      ResetStack();
      g_stack[0] = v + 0x72;
      RunSite(SiteOf(site), false, {});
      CHECK(got == (v == 41 ? 0x46Eu : 0x72u + v));
      if (v == 41) CHECK(entries[0x46E][0] == 105 && entries[0x46E][1] == Off(5));
    }

  // Pictures. The select strip's cell, then the icon and the dialogue face with every caller of each: the
  // function runs up to FUN_00566ba0(sheet, columns, rows, cell), which is replaced by one that notes the cell.
  const auto listed = [&](Regs& r, int v) { r.edi = at - 0x7C0; r.eax = 3; *reinterpret_cast<int*>(area + 12) = v; };
  Same("STRIP", 0, 80, 41, false, listed);
  {
    Regs r = {};
    listed(r, 41);
    CHECK(RunSite(SiteOf("STRIP"), false, r).eax == 42);
  }
  catcher(0x566BA0, 12, 12);
  const struct { uint32_t fn, pop; std::vector<uint32_t> callers; } pictures[] = {
      {0x570D90, 12, {0x557527, 0x5EC125, 0x5A935A, 0x5C2D14, 0x5EE159, 0x60C1CF}},
      {0x570E40, 8, {0x56ADF6, 0x56B067, 0x5AD5A2, 0x5EFB74, 0x604D79}}};
  for (const auto& p : pictures)
    for (size_t c = 0; c < p.callers.size(); ++c) {
      Jump(reinterpret_cast<uint8_t*>(p.callers[c]), &ToExit);
      for (int v = 0; v < 100; ++v) {
        static float pos[2] = {10, 20}, size[2] = {3, 4};
        static uint32_t sheet = 7, sprite[16];
        std::memset(sprite, 0, sizeof(sprite));
        sprite[1] = 0x40;
        ResetStack();
        g_stack[0] = p.callers[c];
        g_stack[1] = reinterpret_cast<uint32_t>(&sheet);
        g_stack[2] = reinterpret_cast<uint32_t>(size);
        g_stack[3] = 0xAB;
        got = 999;
        g_io = {reinterpret_cast<uint32_t>(pos), 2, 3, 4, 5, reinterpret_cast<uint32_t>(sprite), static_cast<uint32_t>(v), 0};
        g_target = p.fn;
        Run();
        const bool his = v == 73 || (v == 41 && c >= 2), icon = p.fn == 0x570D90;
        const bool hidden = !his && (icon ? v == 0x48 : v >= 0x3C);
        CHECK(got == (hidden ? 999u : his ? 61u : v >= 0x3C ? 0x38u : static_cast<uint32_t>(v)));
        CHECK(sprite[1] == (hidden ? 0xC0u : 0x40u));
        const float* f = reinterpret_cast<const float*>(sprite);
        CHECK(hidden || (f[8] == 10 && f[9] == 20 && f[10] == 13 && f[11] == 24));
        CHECK(hidden || !icon || reinterpret_cast<const uint8_t*>(sprite)[0x1F] == 0xAB);
        CHECK(g_io.edi == reinterpret_cast<uint32_t>(pos) && g_io.esi == 2 && g_io.ebp == 3 && g_io.ebx == 4);
        CHECK(g_out_esp == g_saved_esp - 128 + 4 + p.pop);
      }
    }

  // The players' officer numbers in the two banks, by the game's own copy loops.
  static uint8_t game[0x400], bank[0x80];
  *reinterpret_cast<uint8_t**>(0x75C434) = game;
  for (uint32_t players = 1; players <= 2; ++players)
    for (int a = 0; a < 42; ++a) {
      U32(game, 0x1F0) = players;
      U32(game, 0x8C) = a;
      U32(game, 0x8C + 0xF8) = 41 - a;
      std::memset(bank, 0xFF, sizeof(bank));
      for (uint32_t fn : {0x4F0A10u, 0x4F02B0u}) __asm {
        push edi
        mov edi, offset bank
        mov eax, fn
        call eax
        pop edi
      }
      CHECK(bank[0x10] == (a == 41 ? 73 : a) && bank[0x45] == (a == 41 ? 65 : a));
      CHECK(bank[0x11] == (players < 2 ? 0xFF : a == 0 ? 73 : 41 - a));
      CHECK(bank[0x46] == (players < 2 ? 0xFF : a == 0 ? 65 : 41 - a));
    }

  // Skill tree row.
  *reinterpret_cast<uint8_t*>(0x774EEC) |= 1;  // table already constructed
  const auto skill = reinterpret_cast<uint32_t(__cdecl*)(int)>(0x423C10);
  for (int c = 0; c < 41; ++c) CHECK(skill(c) == 0x772F88u + c * 0xC4);
  for (uint32_t i = 0; i < 49; ++i) CHECK(reinterpret_cast<const uint32_t*>(skill(41))[i] == i + 1);

  // Unit types: the loader's work is done here, the hook adds the two rows.
  std::memcpy(table, units.data(), units.size());
  *reinterpret_cast<uint8_t*>(0x423F10) = 0xC3;
  for (int pass = 0; pass < 2; ++pass) {  // the second pass must change nothing
    RunSite(SiteOf("UNITTABLE"), false, {});
    const auto* was = reinterpret_cast<const int32_t(*)[18]>(units.data());
    for (int r = 0; r < 467; ++r)
      if (r != 41 && r != 331 && r != 332) CHECK(!std::memcmp(table[r], was[r], 72));
    CHECK(table[331][0] == 331 && !std::memcmp(&table[331][1], &was[41][1], 68));
    CHECK(table[41][0] == 41 && table[41][3] == 73 && table[41][4] == 65 && table[41][5] == 48 && table[41][2] == 53);
    CHECK(was[332][2] == 53 && table[332][2] == 52 && !std::memcmp(table[332], was[332], 8) &&
          !std::memcmp(&table[332][3], &was[332][3], 60));
    CHECK(entries[0x46F][0] == 106 && entries[0x46F][1] == Off(6) && entries[0x46F][2] == 0 && entries[0x46F][3] == 0);
  }
  VoiceCompare(stock_voice, VoicePass());
  TagTest(g_owners[0]);

  // Scenario files: Yi Ji moves, nothing else changes.
  int files = 0, moved = 0;
  for (int s = 0; s < 50; ++s) {
    wchar_t name[40];
    swprintf_s(name, L"\\scenario\\%02dsn_e.bin", s);
    auto was = Load((data + name).c_str());
    if (was.empty()) continue;
    auto now = was;
    dw6::game::Slot42FixScenario(now.data());
    ++files;
    for (size_t i = 0; i + 4 <= was.size(); i += 4) {
      const int a = *reinterpret_cast<int*>(&was[i]), b = *reinterpret_cast<int*>(&now[i]);
      if (a != b) { ++moved; CHECK(a == 41 && b == 331); }
    }
  }
  std::printf("scenarios: %d files, %d entries moved\n", files, moved);
  CHECK(files == 50 && moved == 11);
}
