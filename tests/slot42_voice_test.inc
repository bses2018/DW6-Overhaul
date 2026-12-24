// Part 3 of slot42_test.cpp: Meng Huo's voice (game/slot42_voice.cpp).
//
// The game's own sound and dialogue code runs over every voice group, sound and voice number, once before the
// install and once after. Everything must come out the same except for his: group 53, sounds 1323-1341, voices
// 8000-8052, unit type 41, and his hits: cues 0xF7-0x101, sounds 1285-1303.

struct VoiceCase {
  std::string what;
  bool his;
  std::vector<uint32_t> out;
};
static std::vector<uint32_t> g_calls;  // what reached the replaced functions
static void __cdecl RecordCall(uint32_t id, const uint32_t* frame, uint32_t args) {
  g_calls.push_back(id);
  g_calls.push_back(frame[7]);  // EAX
  for (uint32_t i = 0; i < args; ++i) g_calls.push_back(frame[9 + i]);
}
static uint8_t* g_thunk;
// Replaces a game function by one that records EAX and the arguments, and returns `result`.
static void Replace(uint32_t va, uint32_t args, uint16_t pop, uint32_t result) {
  uint8_t* c = g_thunk;
  const auto put = [&](std::initializer_list<uint8_t> b) { for (uint8_t v : b) *c++ = v; };
  const auto put32 = [&](uint32_t v) { std::memcpy(c, &v, 4); c += 4; };
  put({0x60, 0x8B, 0xC4, 0x68}), put32(args), put({0x50, 0x68}), put32(va), put({0xB8});  // pushad; mov eax,esp; push
  put32(reinterpret_cast<uint32_t>(&RecordCall));
  put({0xFF, 0xD0, 0x83, 0xC4, 12, 0x61, 0xB8}), put32(result);  // call eax; add esp,12; popad; mov eax,result
  put({0xC2, static_cast<uint8_t>(pop), 0});
  Jump(reinterpret_cast<uint8_t*>(va), g_thunk);
  g_thunk = c;
}
static Regs From(uint32_t va, Regs in, std::initializer_list<uint32_t> stack) {  // runs until a landing or return
  ResetStack();
  int i = 0;
  for (uint32_t v : stack) g_stack[i++] = v;
  g_calls.clear();
  g_io = in;
  g_target = va;
  Run();
  return g_io;
}

#ifndef FAKE_VOICES
#define FAKE_VOICES 4981  // as after voice_bank.cpp with a larger voice file; 4016 is the stock one
#endif
constexpr uint32_t kFakeVoices = FAKE_VOICES;
static uint32_t g_se_index[2 + 2 * 134], g_voice_index[2 + 2 * kFakeVoices], g_all_lines[47 * 42];
static uint32_t g_msg_block[3] = {0, 47 * 42, reinterpret_cast<uint32_t>(g_all_lines)};
static uint32_t g_msg_block3[3] = {0, 47 * 30, reinterpret_cast<uint32_t>(g_all_lines)};
static uint8_t g_sound[0x2100], g_play[0x100];
static uint32_t g_ranges[3 + 0x13C], g_ranges_owner[0x15], g_sound_manager[3 + 6 * 16];
static uint32_t Ptr(const void* p) { return reinterpret_cast<uint32_t>(p); }

static bool g_with_hits;  // the first voice files have only his shouts: then his hits stay silent as in stock
static void VoicePrepare(const std::vector<uint8_t>& file) {
  g_with_hits = *reinterpret_cast<const uint16_t*>(&file[*reinterpret_cast<const uint32_t*>(&file[16]) + 14]) == 31;
  g_thunk = g_code + 0x800;
  for (uint32_t i = 0; i < std::size(g_se_index); ++i) g_se_index[i] = 0x500000 + i;
  g_voice_index[0] = kFakeVoices;
  for (uint32_t i = 2; i < std::size(g_voice_index); ++i) g_voice_index[i] = 0x600000 + i;
  for (uint32_t i = 0; i < std::size(g_all_lines); ++i) g_all_lines[i] = 0x700000 + i;
  for (uint32_t va : {0x59F386u, 0x59F2DAu}) *reinterpret_cast<uint32_t*>(va) = kFakeVoices - 1;
  for (uint32_t va : {0x59F35Bu, 0x59ECA9u}) *reinterpret_cast<uint32_t*>(va) = kFakeVoices;
  Replace(0x4026A0, 4, 0, 0x1234);  // read from the archive
  Replace(0x402A30, 0, 0, 0);       // read in the background
  Replace(0x59F120, 1, 4, 0);       // is the slot playing?
  Replace(0x59F4E0, 5, 0, 0);       // play a voice
  Replace(0x59F540, 4, 0, 0);       // ... in the world
  Replace(0x59D7A0, 3, 0, 0);       // play a sound
  Replace(0x59D7F0, 4, 0, 0);       // ... in the world
  Replace(0x59C9C0, 1, 4, 1);       // load a sound bank
  g_ranges[1] = 12;  // distance of every sound from which on it gets quieter, 0 = 200
  for (uint32_t i = 0; i < 0x13C; ++i) g_ranges[3 + i] = i % 3 ? 0 : i + 400;
  g_ranges_owner[0x14] = Ptr(g_ranges);
  *reinterpret_cast<uint32_t*>(0x75C5AC) = Ptr(g_ranges_owner);
  std::memset(g_sound_manager, 0xFF, sizeof(g_sound_manager));  // loaded banks, 16 per port
  for (uint32_t bank = 0; bank < 12; ++bank) {
    const auto* row = reinterpret_cast<const uint16_t*>(0x712878 + 8 * bank);
    g_sound_manager[3 + row[0] * 16 + row[1]] = bank;
  }
  for (uint32_t i = 0; i < 16; ++i) g_sound_manager[3 + 4 * 16 + i] = 13 + 2 * i;
  g_sound_manager[3 + 5 * 16 + 1] = 60, g_sound_manager[3 + 5 * 16 + 4] = 66;
  for (uint32_t va : {0x59C83Fu, 0x59C8ABu, 0x59CE1Au, 0x40AFC4u, 0x53FD30u, 0x598B1Fu, 0x598B2Fu,
                      0x574C0Au, 0x59987Du, 0x59E394u, 0x59E438u})  // the last four: a cue was looked up
    Jump(reinterpret_cast<uint8_t*>(va), &ToExit);
  *reinterpret_cast<uint8_t*>(0x772F80) |= 1;  // the unit table is constructed
  static uint32_t flow_state[16];
  *reinterpret_cast<void**>(0x75C4DC) = flow_state;
}

static std::vector<VoiceCase> VoicePass() {
  std::vector<VoiceCase> all;
  const auto add = [&](const char* what, int a, int b, bool his, std::vector<uint32_t> out) {
    out.insert(out.end(), g_calls.begin(), g_calls.end());
    all.push_back({std::string(what) + " " + std::to_string(a) + " " + std::to_string(b), his, std::move(out)});
  };
  const uint32_t exit = Ptr(&ToExit), one = 0x3F800000;
  const auto group_of = [](int id) { return id >= 0x13C && id <= 0x53D ? (id - 0x13C) / 19 : 54; };

  static uint32_t manager[4];
  manager[2] = Ptr(g_se_index);
  for (uint32_t bank = 0; bank <= 66; ++bank) {
    Regs r = From(0x59C821, {1, bank, 3, Ptr(manager), 5, 6, 7, 0}, {});
    add("bank head", bank, 0, bank == 66, {r.edi, r.esi, r.ebp, r.ebx, g_stack[4 + 4]});
    r = From(0x59C891, {1, bank * 16, 3, Ptr(manager), 5, 6, 7, 0}, {});
    add("bank data", bank, 0, bank == 66, {r.edi, r.esi, r.ebp, r.ebx});
  }
  for (uint32_t g = 0; g <= 60; ++g) {
    Regs r = From(0x598AF4, {1, 0, 3, 4, 5, 6, 7, 0}, {0, 0, 0, g});
    add("battle bank", g, 0, g == 53, {g_calls.empty() ? 0 : r.edi});
  }
  for (int id = 0; id < 0x560; ++id) {
    const bool his = group_of(id) == 53;
    add("one at a time", id, 0, his, {From(0x59CDF5, {1, static_cast<uint32_t>(id), 3, 4, 5, 6, 7, 0}, {}).edi});
    add("pitch", id, 0, his, {From(0x59B480, {1, 2, 3, 4, 5, 6, static_cast<uint32_t>(id), 0}, {exit}).eax & 0xFF});
    std::memset(g_sound, 0, sizeof(g_sound));
    From(0x59CF70, {1, static_cast<uint32_t>(id), 3, 4, 5, 6, 7, 0}, {exit, Ptr(g_sound)});
    uint32_t where = 0, sum = 0;
    for (uint32_t i = 0; i < sizeof(g_sound); ++i) if (g_sound[i]) where = i, sum += g_sound[i];
    add("start pause", id, 0, his, {where, sum});
    std::memset(g_sound, 1, sizeof(g_sound));
    add("in pause", id, 0, his, {From(0x59CFF0, {1, 2, 3, 4, 5, 6, static_cast<uint32_t>(id), 0}, {exit, Ptr(g_sound)}).eax});
    uint32_t place[5] = {};  // port, slot, place in the bank, two distances
    const Regs r = From(0x59CB90, {1, 2, 3, 4, 5, 6, Ptr(g_sound_manager), 0}, {exit, static_cast<uint32_t>(id), Ptr(place)});
    add("bank place", id, 0, g_with_hits && group_of(id) == 51, {r.eax & 0xFF, place[0], place[1], place[2], place[3], place[4]});
  }
  for (int cue = 0; cue < 0x180; ++cue) {
    const uint32_t c = cue;
    const bool his = g_with_hits && cue >= 0xF7 && cue <= 0x101 && cue != 0xFF;
    static uint32_t unit[0x100];
    unit[0x34 / 4] = 1;
    add("cue of a move", cue, 0, g_with_hits && cue >= 0xF5 && cue <= 0x101,
        {From(0x574BE0, {1, 2, 3, 4, 5, 6, Ptr(unit), 0}, {exit, c}).edi == Ptr(unit)});
    add("cue 1", cue, 0, his, {From(0x599850, {1, 2, 3, 4, 5, 6, 7, 0}, {exit, c, 0, 0, one}).ebx});
    add("cue 2", cue, 0, his, {From(0x59E320, {1, 2, 3, 4, 5, 6, c, 0}, {exit}).eax});
    if (cue >= 0xD2 && cue <= 0xE4) continue;  // shouts of the unit's own group, tested below
    add("cue 3", cue, 0, his, {From(0x59E340, {1, 2, 3, 4, 5, 6, c, 0}, {exit, one, one, one, one}).eax});
    add("cue 4", cue, 0, his, {From(0x59E3F0, {1, 2, 3, 4, 5, c, 7, 0}, {exit, 5, one, one, one}).ecx});
  }
  for (uint32_t g = 0; g <= 60; ++g)
    for (uint32_t c = 0; c <= 20; ++c) {
      From(0x59E140, {1, 2, 3, 4, 5, c, g, 0}, {exit, one, one + 1, one + 2, one + 3});
      add("shout", g, c, g == 53 && (c == 15 || c == 16), {});
      From(0x59E1E0, {1, 2, 3, 4, c, 6, 7, 0}, {exit, g, one + 1, one + 2, one + 3});
      add("shout in the world", g, c, g == 53 && (c == 15 || c == 16), {});
    }
  for (uint32_t g = 0; g <= 54; ++g) {
    Regs r = From(0x40AE8C, {0, 2, 3, 4, 5, 6, g, 0}, {});
    add("victory", g, 0, g == 53, {r.ebx, r.esi, g_stack[5]});
    r = From(0x40AFAD, {1, 2, 3, 4, 5, 6, g, 0}, {});
    add("defeat", g, 0, g == 53, {r.ebx, r.esi, g_stack[5]});
  }
  for (int id = 0; id < 8200; ++id)
    for (uint32_t mode : {0, 1}) {  // read at once / in the background
      std::memset(g_play, 0, sizeof(g_play));
      U32(g_play, 8) = Ptr(g_voice_index);
      U32(g_play, 0x0C) = 0xB0F0, U32(g_play, 0x4C) = 0xB1F1;
      U32(g_play, 0x94) = 0xFFFFFFFF;
      g_play[0xA8] = static_cast<uint8_t>(mode);
      const uint32_t slot = id & 1;
      const Regs r = From(0x59F370, {1, Ptr(g_play), 3, 4, 5, 6, slot, 0}, {exit, static_cast<uint32_t>(id)});
      std::vector<uint32_t> out = {r.eax & 0xFF, U32(g_play, 0x94), U32(g_play, 0x98), U32(g_play, 0x9C),
                                   U32(g_play, 0xA0), U32(g_play, 0x0C + slot * 64 + 4), U32(g_play, 0x0C + slot * 64 + 16)};
      add("voice", id, mode, id >= 8000 && id <= 8052, out);
      if (mode) continue;
      U32(g_play, 0x1C) = id, U32(g_play, 0x5C) = 0xFFFFFFFF;
      add("slot in use", id, 0, id >= int(kFakeVoices) && id <= 8052, {From(0x59F340, {1, 2, 3, 4, Ptr(g_play), 6, 7, 0}, {exit}).eax});
    }
  for (uint32_t u = 0; u < 467; ++u) {
    if (u == 331) continue;  // Yi Ji after the install
    for (uint32_t line = 0; line < 32; ++line)
      add("line 3", u, line, u == 41,
          {From(0x53FCDF, {1, u, Ptr(g_msg_block3), line, 5, 6, 7, 0}, {}).ecx});
    for (uint32_t other : {0, 1, 5, 9, 17, 23, 30, 40, 100, 400})
      for (uint32_t line = 0; line < 7; ++line) {
        add("line 4", u, other * 10 + line, u == 41,
            {From(0x57349A, {1, u, 3, other, 5, 6, 7, 0}, {2, 3, exit, Ptr(g_msg_block), line, 0}).eax});
        add("line 5", u, other * 10 + line, u == 41,
            {From(0x573687, {1, u, other, 4, 5, 6, 7, 0}, {2, 3, exit, Ptr(g_msg_block), line}).eax});
      }
  }
  return all;
}

static void VoiceCompare(const std::vector<VoiceCase>& a, const std::vector<VoiceCase>& b, const std::vector<uint8_t>& file) {
  const auto at = [&](size_t o) { return *reinterpret_cast<const uint32_t*>(&file[o]); };
  const auto clip = [&](uint32_t n) { return std::pair{at(36 + 8 * n), at(40 + 8 * n)}; };
  const auto text = [&](uint32_t n) { return reinterpret_cast<const char*>(&file[at(36 + 8 * 53 + 4 * n)]); };
  CHECK(a.size() == b.size());
  int bad = 0, his = 0, silent = 0, second_set = 0;
  const auto fail = [&](const VoiceCase& c) {
    if (++bad > 12) return;
    std::printf("voice: %s:", c.what.c_str());
    for (uint32_t v : c.out) std::printf(" %x", v);
    std::printf("\n");
  };
  for (size_t i = 0; i < a.size(); ++i) {
    if (a[i].what != b[i].what) { fail(b[i]); break; }
    if (!b[i].his) {
      silent += a[i].out.empty();
      if (a[i].out != b[i].out) fail(a[i]), fail(b[i]);
      continue;
    }
    ++his;
    const std::string& w = b[i].what;  // "<kind> <x> <y>"
    const size_t p2 = w.rfind(' '), p1 = w.rfind(' ', p2 - 1);
    const std::string kind = w.substr(0, p1);
    const int x = std::stoi(w.substr(p1 + 1)), y = std::stoi(w.substr(p2 + 1));
    const auto& o = b[i].out;
    const auto ends = [&](size_t from, std::initializer_list<uint32_t> want) {
      return o.size() >= from + want.size() && std::equal(want.begin(), want.end(), o.begin() + from);
    };
    const auto same_text = [&](uint32_t n) { return !std::strcmp(reinterpret_cast<const char*>(o[0]), text(n)); };
    bool ok = false;
    if (kind == "bank head") ok = o.size() == 11 && o[5] == 0x4026A0 && ends(7, {0x46F, 0, at(16), at(20)});
    else if (kind == "bank data") ok = o.size() == 10 && o[0] == at(28) && ends(6, {0x46F, 0, at(24), at(28)});
    else if (kind == "battle bank") ok = o[0] == 66 && a[i].out[0] == 0;
    else if (kind == "one at a time") ok = o[0] == 1 && a[i].out[0] == 10;
    else if (kind == "pitch") ok = o[0] == 0 && a[i].out[0] == 1;
    else if (kind == "start pause") ok = o[1] == 0 && a[i].out[1] != 0;
    else if (kind == "in pause") ok = a[i].out[0] == 1 && o[0] == 0;
    else if (kind == "bank place") ok = a[i].out[0] == 0 && o[0] == 1 && ends(1, {5, 4, 19u + (x - 0x13C) % 19});
    else if (kind == "cue of a move") ok = a[i].out[0] == 0 && o[0] == 1;
    else if (kind.starts_with("cue ")) {  // 0xF5 + n is sound 1285 + n; 0x101 stands for 0xFF
      ok = a[i].out[0] == 0x53E && o[0] == 1285u + (x == 0x101 ? 0xFF : x) - 0xF5;
      const uint32_t header = at(16), place = 19 + o[0] - 1285;  // and there is a clip in the bank
      ok &= place < uint32_t(*reinterpret_cast<const uint16_t*>(&file[header + 14])) && at(header + 20 + 4 * place) != 0;
    } else if (kind == "shout") ok = o.size() == 7 && ends(0, {0x59F4E0}) && o[2] == 8051u + y - 15 && a[i].out.empty();
    else if (kind == "shout in the world") ok = o.size() == 6 && ends(0, {0x59F540}) && o[2] == 8051u + y - 15 && a[i].out.empty();
    else if (kind == "victory") ok = ends(0, {8051, 0x16, 90});
    else if (kind == "defeat") ok = ends(0, {8052, 0x18, 90});
    else if (kind == "voice") {
      const auto [off, size] = clip(x - 8000);
      const uint32_t buffer = x & 1 ? 0xB1F1 : 0xB0F0;
      ok = a[i].out[0] == 0 && o[0] == 1 && o[5] == size && o[6] == uint32_t(x) && !std::memcmp(&file[off], "KOVS", 4);
      ok &= y ? ends(1, {0x46F, buffer, off, size}) : o[o.size() - 6] == 0x4026A0 && ends(o.size() - 4, {0x46F, buffer, off, size});
    } else if (kind == "slot in use") ok = o[0] == 1 && a[i].out[0] == 0;
    else if (kind == "line 3") ok = y < 30 ? same_text(y) : o[0] == 0x71E1FB;
    else if (kind == "line 4") {  // the other officer's kingdom picks set 0 or 1
      ok = same_text(30 + y % 10) || same_text(37 + y % 10);
      second_set += same_text(37 + y % 10);
    } else if (kind == "line 5") ok = same_text(44 + y % 10);
    if (!ok) fail(b[i]);
  }
  for (uint32_t n = 0; n < 51; ++n) {  // every line names its own clip
    char tag[8];
    sprintf_s(tag, "@%05u", 8000 + n);
    const size_t len = std::strlen(text(n));
    CHECK(len > 6 && !std::strcmp(text(n) + len - 6, tag));
  }
  std::printf("voice: %zu cases, %d his, %d silent for everyone, %d wrong\n", a.size(), his, silent, bad);
  CHECK(second_set > 0 && second_set < 70);
  if (bad) ++g_fail;
}
