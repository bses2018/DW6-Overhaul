// Part 3 of slot42_test.cpp: the voices of the added officers (game/slot42_voice.cpp).
//
// The game's own sound and dialogue code runs over every voice group, sound and voice number, once before the
// install and once after. Everything must come out the same except for theirs. Meng Huo: group 53, sounds 1323-1341,
// voices 8000-8052, unit type 41, and his hits: cues 0xF7-0x101, sounds 1287-1296. Orochi: group 52, voices 8053-8105,
// unit type 42; the others from group 55 on.

// Who has a voice group of his own in this run. No bytes: he has no file and must be silent.
struct VoiceOwner {
  int guest;
  std::vector<uint8_t> file;
  uint32_t base;  // where his file starts within the archive entry
};
static std::vector<VoiceOwner> g_owners;
static const VoiceOwner* OwnerOf(int guest) {
  for (const auto& o : g_owners) if (o.guest == guest) return &o;
  return nullptr;
}
static bool g_wide;  // an owner after Orochi: groups from 54 on are within the limits then

struct VoiceCase {
  std::string what;
  int his;  // 0: like before; 1 + who it belongs to; kUnused: a group that nobody has
  std::vector<uint32_t> out;
};
constexpr int kUnused = -1;
static std::vector<uint32_t> g_calls;  // what reached the replaced functions
static void __cdecl RecordCall(uint32_t id, const uint32_t* frame, uint32_t args) {
  g_calls.push_back(id);
  g_calls.push_back(frame[7]);  // EAX
  if (id == 0x59D7F0) g_calls.push_back(frame[6]);  // ECX: the sound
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
static uint32_t g_se_index[2 + 4 * 90], g_voice_index[2 + 2 * kFakeVoices], g_all_lines[47 * 42];
static uint32_t g_msg_block[3] = {0, 47 * 42, reinterpret_cast<uint32_t>(g_all_lines)};
static uint32_t g_msg_block3[3] = {0, 47 * 30, reinterpret_cast<uint32_t>(g_all_lines)};
static uint8_t g_sound[0x2100], g_play[0x100];
static uint32_t g_ranges[3 + 0x13C], g_ranges_owner[0x15], g_sound_manager[3 + 6 * 16], g_empty_manager[3 + 6 * 16];
static uint32_t Ptr(const void* p) { return reinterpret_cast<uint32_t>(p); }

static bool g_with_hits;  // the first voice files have only his shouts: then his hits stay silent as in stock
static void VoicePrepare() {
  g_with_hits = false;
  if (const auto* o = OwnerOf(0); o && !o->file.empty())
    g_with_hits = *reinterpret_cast<const uint16_t*>(&o->file[*reinterpret_cast<const uint32_t*>(&o->file[16]) + 14]) == 31;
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
  Replace(0x59C7B0, 4, 16, 1);      // load a sound bank: manager, port, slot, bank
  std::memset(g_empty_manager, 0xFF, sizeof(g_empty_manager));
  *reinterpret_cast<uint32_t*>(0x75C5A8) = Ptr(g_empty_manager);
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
  g_sound_manager[3 + 5 * 16 + 5] = 65, g_sound_manager[3 + 5 * 16 + 7] = 13 + dw6::game::VoiceGroupOf(15);
  for (uint32_t va : {0x59C83Fu, 0x59C8ABu, 0x59CE1Au, 0x40AFC4u, 0x53FD30u, 0x598B1Fu, 0x598B2Fu,
                      0x574C0Au, 0x59987Du, 0x59E394u, 0x59E438u})  // the last four: a cue was looked up
    Jump(reinterpret_cast<uint8_t*>(va), &ToExit);
  *reinterpret_cast<uint8_t*>(0x772F80) |= 1;  // the unit table is constructed
  static uint32_t flow_state[16];
  *reinterpret_cast<void**>(0x75C4DC) = flow_state;
}

static std::vector<VoiceCase> VoicePass() {
  std::vector<VoiceCase> all;
  const auto add = [&](const char* what, int a, int b, int his, std::vector<uint32_t> out) {
    out.insert(out.end(), g_calls.begin(), g_calls.end());
    all.push_back({std::string(what) + " " + std::to_string(a) + " " + std::to_string(b), his, std::move(out)});
  };
  const uint32_t exit = Ptr(&ToExit), one = 0x3F800000;
  const auto group_of = [](int id) { return id >= 0x13C && id <= (g_wide ? 0x13C + 69 * 19 - 1 : 0x53D) ? (id - 0x13C) / 19 : -1; };
  const auto owner = [&](int group, bool with_file = false) {
    for (const auto& o : g_owners)
      if (dw6::game::VoiceGroupOf(o.guest) == group) return with_file && o.file.empty() ? 0 : 1 + o.guest;
    // With an officer after Meng Huo the code may load 52 and 53, though without the first two nobody has them.
    return (g_wide && group >= 54) || ((group == 52 || group == 53) && (g_wide || OwnerOf(1))) ? kUnused : 0;
  };
  const auto voice_owner = [&](int id, bool with_file) {
    const auto* o = id >= 8000 && id < 8000 + 53 * 16 ? OwnerOf((id - 8000) / 53) : nullptr;
    return o && !(with_file && o->file.empty()) ? 1 + o->guest : 0;
  };

  static uint32_t manager[4];
  manager[2] = Ptr(g_se_index);
  for (uint32_t bank = 0; bank <= 81; ++bank) {
    Regs r = From(0x59C821, {1, bank, 3, Ptr(manager), 5, 6, 7, 0}, {});
    add("bank head", bank, 0, owner(bank - 13, true), {r.edi, r.esi, r.ebp, r.ebx, g_stack[4 + 4]});
    r = From(0x59C891, {1, bank * 16, 3, Ptr(manager), 5, 6, 7, 0}, {});
    add("bank data", bank, 0, owner(bank - 13, true), {r.edi, r.esi, r.ebp, r.ebx});
  }
  for (uint32_t g = 0; g <= 70; ++g) {
    Regs r = From(0x598AF4, {1, 0, 3, 4, 5, 6, 7, 0}, {0, 0, 0, g});
    add("battle bank", g, 0, owner(g), {g_calls.empty() ? 0 : r.edi, r.eax & 0xFF});  // AL = 0: loads no more banks
  }
  for (int id = 0; id < 0x560; ++id) {
    const int his = owner(group_of(id));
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
    const int in_group = (id - 0x13C) % 19;  // of group 51, places 2 to 11 are his; the others are for the sounds of a set
    add("bank place", id, 0, g_with_hits && group_of(id) == 51 && in_group >= 2 && in_group < 12 ? 1 : g_wide && group_of(id) >= 54 ? owner(group_of(id)) : 0, {r.eax & 0xFF, place[0], place[1], place[2], place[3], place[4]});
  }
  for (int cue = 0; cue < 0x180; ++cue) {
    const uint32_t c = cue;
    const bool his = g_with_hits && cue >= 0xF7 && cue <= 0x101 && cue != 0xFF;
    static uint32_t unit[0x100];
    unit[0x34 / 4] = 1;
    add("cue of a move", cue, 0, g_with_hits && cue >= 0xF5 && cue <= 0x104,  // 0x102 on: for the sounds of a set
        {From(0x574BE0, {1, 2, 3, 4, 5, 6, Ptr(unit), 0}, {exit, c}).edi == Ptr(unit)});
    add("cue 1", cue, 0, his, {From(0x599850, {1, 2, 3, 4, 5, 6, 7, 0}, {exit, c, 0, 0, one}).ebx});
    add("cue 2", cue, 0, his, {From(0x59E320, {1, 2, 3, 4, 5, 6, c, 0}, {exit}).eax});
    if (cue >= 0xD2 && cue <= 0xE4) continue;  // shouts of the unit's own group, tested below
    add("cue 3", cue, 0, his, {From(0x59E340, {1, 2, 3, 4, 5, 6, c, 0}, {exit, one, one, one, one}).eax});
    add("cue 4", cue, 0, his, {From(0x59E3F0, {1, 2, 3, 4, 5, c, 7, 0}, {exit, 5, one, one, one}).ecx});
  }
  for (uint32_t g = 0; g <= 70; ++g)
    for (uint32_t c = 0; c <= 20; ++c) {
      From(0x59E140, {1, 2, 3, 4, 5, c, g, 0}, {exit, one, one + 1, one + 2, one + 3});
      add("shout", g, c, c == 15 || c == 16 || g >= 54 ? owner(g) : 0, {});
      From(0x59E1E0, {1, 2, 3, 4, c, 6, 7, 0}, {exit, g, one + 1, one + 2, one + 3});
      add("shout in the world", g, c, c == 15 || c == 16 || g >= 54 ? owner(g) : 0, {});
    }
  for (uint32_t g = 0; g <= 70; ++g) {
    Regs r = From(0x40AE8C, {0, 2, 3, 4, 5, 6, g, 0}, {});
    add("victory", g, 0, owner(g), {r.ebx, r.esi, g_stack[5]});
    r = From(0x40AFAD, {1, 2, 3, 4, 5, 6, g, 0}, {});
    add("defeat", g, 0, owner(g), {r.ebx, r.esi, g_stack[5]});
  }
  const int voices = OwnerOf(0) && g_owners.size() == 1 ? 8053 : 8000 + 53 * 16;
  for (int n = 0; n < 8901; ++n)
    for (uint32_t mode : {0, 1}) {  // read at once / in the background
      const int id = n < 8900 ? n : 99999;  // the number of the lines of who has no file
      std::memset(g_play, 0, sizeof(g_play));
      U32(g_play, 8) = Ptr(g_voice_index);
      U32(g_play, 0x0C) = 0xB0F0, U32(g_play, 0x4C) = 0xB1F1;
      U32(g_play, 0x94) = 0xFFFFFFFF;
      g_play[0xA8] = static_cast<uint8_t>(mode);
      const uint32_t slot = id & 1;
      const Regs r = From(0x59F370, {1, Ptr(g_play), 3, 4, 5, 6, slot, 0}, {exit, static_cast<uint32_t>(id)});
      std::vector<uint32_t> out = {r.eax & 0xFF, U32(g_play, 0x94), U32(g_play, 0x98), U32(g_play, 0x9C),
                                   U32(g_play, 0xA0), U32(g_play, 0x0C + slot * 64 + 4), U32(g_play, 0x0C + slot * 64 + 16)};
      add("voice", id, mode, voice_owner(id, true), out);
      if (mode) continue;
      U32(g_play, 0x1C) = id, U32(g_play, 0x5C) = 0xFFFFFFFF;
      add("slot in use", id, 0, id >= int(kFakeVoices) && id < voices, {From(0x59F340, {1, 2, 3, 4, Ptr(g_play), 6, 7, 0}, {exit}).eax});
    }
  for (uint32_t u = 0; u < 467; ++u) {
    if (u == 331) continue;  // Yi Ji after the install
    const auto* o = OwnerOf(static_cast<int>(u) - 41);
    const int his = o ? 1 + o->guest : 0;
    if (!his && u > 40 && u < 57 && dw6::game::Slot42GuestActive(u)) continue;  // has his stand-in's group
    for (uint32_t line = 0; line < 32; ++line)
      add("line 3", u, line, his,
          {From(0x53FCDF, {1, u, Ptr(g_msg_block3), line, 5, 6, 7, 0}, {}).ecx});
    for (uint32_t other : {0, 1, 5, 9, 17, 23, 30, 40, 100, 400})
      for (uint32_t line = 0; line < 7; ++line) {
        add("line 4", u, other * 10 + line, his,
            {From(0x57349A, {1, u, 3, other, 5, 6, 7, 0}, {2, 3, exit, Ptr(g_msg_block), line, 0}).eax});
        add("line 5", u, other * 10 + line, his,
            {From(0x573687, {1, u, other, 4, 5, 6, 7, 0}, {2, 3, exit, Ptr(g_msg_block), line}).eax});
      }
  }
  return all;
}

// A battle shout of a group that the stock game does not have: the sound with the number of the group and the place.
static bool Shout(const std::vector<uint32_t>& o, const std::string& kind, int group, int place) {
  const bool world = kind != "shout";
  return !o.empty() && o[0] == (world ? 0x59D7F0u : 0x59D7A0u) &&
         std::find(o.begin(), o.end(), 0x13Cu + 19 * group + place) != o.end();
}
// Every line names its own clip.
static void TagTest(const VoiceOwner& who) {
  const auto at = [&](size_t o) { return *reinterpret_cast<const uint32_t*>(&who.file[o]); };
  for (uint32_t n = 0; n < 51; ++n) {
    const std::string text = reinterpret_cast<const char*>(&who.file[at(36 + 8 * 53 + 4 * n)]);
    char tag[8];
    sprintf_s(tag, "@%05u", 8000 + 53 * who.guest + n);
    CHECK(text.size() > 6 && text.size() < 199 && text.ends_with(tag));
  }
}
static void VoiceCompare(const std::vector<VoiceCase>& a, const std::vector<VoiceCase>& b) {
  const VoiceOwner* who = nullptr;
  const auto at = [&](size_t o) { return *reinterpret_cast<const uint32_t*>(&who->file[o]); };
  const auto clip = [&](uint32_t n) { return std::pair{at(36 + 8 * n), at(40 + 8 * n)}; };
  const auto text = [&](uint32_t n) {
    return who->file.empty() ? "...@99999" : reinterpret_cast<const char*>(&who->file[at(36 + 8 * 53 + 4 * n)]);
  };
  int bad = 0, his = 0, silent = 0, second_set = 0, unused = 0;
  const auto fail = [&](const VoiceCase& c) {
    if (++bad > 12) return;
    std::printf("voice: %s:", c.what.c_str());
    for (uint32_t v : c.out) std::printf(" %x", v);
    std::printf("\n");
  };
  for (size_t i = 0, k = 0; k < b.size(); ++i, ++k) {
    while (i < a.size() && a[i].what != b[k].what) ++i;  // the units with a stand-in's voice are only in `a`
    if (i == a.size()) { fail(b[k]); break; }
    if (b[k].his == kUnused) {  // nobody has this group: at most it is looked for, and never found
      ++unused;
      if (b[k].what.starts_with("bank place") && b[k].out[0]) fail(b[k]);
      continue;
    }
    if (!b[k].his) {
      silent += a[i].out.empty();
      if (a[i].out != b[k].out) fail(a[i]), fail(b[k]);
      continue;
    }
    ++his;
    who = OwnerOf(b[k].his - 1);
    if (!who) who = &g_owners[0];  // only the limit of the voice numbers
    const int group = dw6::game::VoiceGroupOf(who->guest);
    const uint32_t first = 8000 + 53 * who->guest, base = who->base, bank = 13 + group;
    const bool file = !who->file.empty(), added = group >= 54;  // added: no such group before
    const std::string& w = b[k].what;  // "<kind> <x> <y>"
    const size_t p2 = w.rfind(' '), p1 = w.rfind(' ', p2 - 1);
    const std::string kind = w.substr(0, p1);
    const int x = std::stoi(w.substr(p1 + 1)), y = std::stoi(w.substr(p2 + 1));
    const auto& o = b[k].out;
    const auto ends = [&](size_t from, std::initializer_list<uint32_t> want) {
      return o.size() >= from + want.size() && std::equal(want.begin(), want.end(), o.begin() + from);
    };
    const auto same_text = [&](uint32_t n) { return !std::strcmp(reinterpret_cast<const char*>(o[0]), text(n)); };
    bool ok = false;
    if (kind == "bank head") ok = o.size() == 11 && o[5] == 0x4026A0 && ends(7, {0x46F, 0, base + at(16), at(20)});
    else if (kind == "bank data") ok = o.size() == 10 && o[0] == at(28) && ends(6, {0x46F, 0, base + at(24), at(28)});
    else if (kind == "battle bank") ok = a[i].out[0] == 0 && o[1] == 1 && (file ? o[0] == bank && ends(4, {Ptr(g_empty_manager), 5, 0, bank}) : o.size() == 2);
    else if (kind == "one at a time") ok = o[0] == 1 && (added || a[i].out[0] == 10);
    else if (kind == "pitch") ok = o[0] == 0 && (added || a[i].out[0] == 1);
    else if (kind == "start pause") ok = o[1] == 0 && (added || a[i].out[1] != 0);
    else if (kind == "in pause") ok = (added || a[i].out[0] == 1) && o[0] == 0;
    else if (kind == "bank place" && x >= 0x53E) ok = a[i].out[0] == 0 && (group == dw6::game::VoiceGroupOf(15) ? o[0] == 1 && ends(1, {5, 7, (x - 0x13Cu) % 19}) : o[0] == 0);
    else if (kind == "bank place") ok = a[i].out[0] == 0 && o[0] == 1 && ends(1, {5, 4, 19u + (x - 0x13C) % 19});
    else if (kind == "cue of a move") ok = a[i].out[0] == 0 && o[0] == 1;
    else if (kind.starts_with("cue ")) {  // 0xF5 + n is sound 1285 + n; 0x101 stands for 0xFF
      ok = a[i].out[0] == 0x53E && o[0] == 1285u + (x == 0x101 ? 0xFF : x) - 0xF5;
      const uint32_t header = at(16), place = 19 + o[0] - 1285;  // and there is a clip in the bank
      ok &= place < uint32_t(*reinterpret_cast<const uint16_t*>(&who->file[header + 14])) && at(header + 20 + 4 * place) != 0;
    } else if (kind.starts_with("shout") && (y < 15 || y == 17 || y == 18)) ok = Shout(o, kind, group, y);
    else if (kind.starts_with("shout") && y > 18) ok = o == a[i].out;
    else if (kind == "shout") ok = o.size() == 7 && ends(0, {0x59F4E0}) && (y >= 15 ? o[2] == first + 51 + y - 15 : false) && a[i].out.empty();
    else if (kind == "shout in the world") ok = o.size() == 6 && ends(0, {0x59F540}) && (y >= 15 ? o[2] == first + 51 + y - 15 : false) && a[i].out.empty();
    else if (kind == "victory") ok = ends(0, {first + 51, 0x16, 90});
    else if (kind == "defeat") ok = ends(0, {first + 52, 0x18, 90});
    else if (kind == "voice") {
      const auto [off, size] = clip(x - first);
      const uint32_t buffer = x & 1 ? 0xB1F1 : 0xB0F0;
      ok = a[i].out[0] == 0 && o[0] == 1 && o[5] == size && o[6] == uint32_t(x) && !std::memcmp(&who->file[off], "KOVS", 4);
      ok &= y ? ends(1, {0x46F, buffer, base + off, size}) : o[o.size() - 6] == 0x4026A0 && ends(o.size() - 4, {0x46F, buffer, base + off, size});
    } else if (kind == "slot in use") ok = o[0] == 1 && a[i].out[0] == 0;
    else if (kind == "line 3") ok = y < 30 ? same_text(y) : o[0] == 0x71E1FB;
    else if (kind == "line 4") {  // the other officer's kingdom picks set 0 or 1
      ok = same_text(30 + y % 10) || same_text(37 + y % 10);
      second_set += same_text(37 + y % 10);
    } else if (kind == "line 5") ok = same_text(44 + y % 10);
    if (!ok) fail(b[k]);
  }
  std::printf("voice: %zu cases, %d his, %d of unused groups, %d silent for everyone, %d wrong\n", b.size(), his, unused, silent, bad);
  int with_file = 0;
  for (const auto& o : g_owners) with_file += !o.file.empty();
  CHECK(with_file ? second_set > 0 && second_set < 70 * with_file + 70 * 2 * int(g_owners.size() - with_file) : true);
  if (bad) ++g_fail;
}
