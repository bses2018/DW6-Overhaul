// Part 2 of battle_sound_test.cpp: loads that fail.  Runs inside main.
const auto begin_battle = [] { reinterpret_cast<uint32_t(__cdecl*)()>(*reinterpret_cast<int32_t*>(0x40A65E) + 0x40A662)(); };
const auto end_battle = [] {
  reinterpret_cast<void(__cdecl*)()>(*reinterpret_cast<int32_t*>(0x40A18B) + 0x40A18F)();
  PoolFree(nullptr, nullptr, g_battle);
  g_battle = nullptr;
};
Jump(0x598B40, &Nothing);  // the players' banks: loaded before, and it needs their characters
auto list = battles[0].units;
std::vector<int> all_loaded;  // four at once, more than a battle can have
for (int g = 0; g < kGuests && all_loaded.size() < 4; ++g) if (Voiced(g)) list.push_back(41 + g), all_loaded.push_back(g);
CHECK(all_loaded.size() == 4);
{  // The banks of the added officers go at the end of a battle, so nothing at all stays.
  Start(list, 0);
  for (int g : all_loaded) CHECK(Whole(13 + VoiceGroupOf(g)));
  begin_battle(), end_battle();
  for (int g : all_loaded) CHECK(Place(13 + VoiceGroupOf(g)) < 0);
  CHECK(Used() == at_start && g_log.empty());
}
g_reads = 0, Start(list, 0);
const int reads = g_reads;
begin_battle(), end_battle();
// Each read of the loading fails once: the second try gets it.
for (int n = 0; n < reads; ++n) {
  g_reads = 0, g_bad_reads = {n}, g_log.clear();
  Start(list, 0);
  check(list, ("read " + std::to_string(n) + " failed").c_str());
  CHECK(g_log.find("second try: loaded") != std::string::npos && g_log.find("did not load") != std::string::npos);
  g_log.clear(), begin_battle();
  CHECK(g_log.empty());
  end_battle();
  CHECK(Used() == at_start);
}
// From read n on everything fails until the battle starts: the last try gets it, and the first frame can be drawn.
for (int n = 0; n < reads; ++n) {
  g_bad_reads.clear(), g_log.clear(), g_reads = 0;
  for (int k = n; k < 1000; ++k) g_bad_reads.insert(k);
  Start(list, 11);
  CHECK(g_battle[0x98 / 4] && !std::memcmp(reinterpret_cast<void*>(g_battle[0x98 / 4]), "\1\0\0\0\14\0\0\0\24\0\0\0\2\0\0\0\24\0\0\0\0\0\0\0\24\0\0\0\0\0\0\0", 32));
  g_bad_reads.clear();
  begin_battle();
  check(list, ("reads from " + std::to_string(n) + " on failed").c_str());
  CHECK(Whole(12) && g_log.find("everything is loaded") != std::string::npos);
  CHECK(!std::memcmp(reinterpret_cast<void*>(g_battle[0x98 / 4]), g_entries[0x385 + 11].data(), g_entries[0x385 + 11].size()));
  end_battle();
  CHECK(Used() == at_start);
}
// Nothing can be read at all: the battle goes on without sounds.
for (int flood : {0, 1}) {
  g_all_reads_fail = true, g_log.clear();
  Start(list, 11), begin_battle();
  CHECK(g_log.find("goes on without them") != std::string::npos && g_battle[0x98 / 4]);
  static uint32_t weather[0x100];
  *reinterpret_cast<uint32_t**>(0x75C4A0) = weather;
  reinterpret_cast<uint8_t*>(weather)[0x70] = static_cast<uint8_t>(flood), weather[0x74 / 4] = 2;
  uint32_t* const battle = g_battle;
  __asm {  // the function that crashed
    pushad
    mov edx, battle
    mov eax, 0x59A5E0
    call eax
    popad
  }
  CHECK(battle[0x650 / 4] == uint32_t(flood) && !battle[0x654 / 4]);
  end_battle();
  g_all_reads_fail = false;
  CHECK(Used() == at_start);
}
std::printf("%s", g_log.c_str());
// The sound memory is nearly full: some voices are missing, and the log says so.
{
  std::vector<void*> taken;
  while (void* p = PoolAllocate(nullptr, nullptr, 0x100000)) taken.push_back(p);
  for (int i = 0; i < 4; ++i) PoolFree(nullptr, nullptr, taken.back()), taken.pop_back();
  g_log.clear();
  Start(list, 0), begin_battle();
  CHECK(g_battle[0x98 / 4] && g_log.find("did not load") != std::string::npos && g_log.find("CANNOT") == std::string::npos);
  std::printf("%s\n", g_log.substr(0, 900).c_str());
  end_battle();
  for (void* p : taken) PoolFree(nullptr, nullptr, p);
  CHECK(Used() == at_start);
}
// The loader is told to stop: the log names who did it, but only for a battle. The rest of the function runs as before.
for (const uint32_t work : {0u, 0x409C20u, 0x4FFCD0u}) {
  static uint32_t loader[16], lock[16];
  std::memset(loader, 0, sizeof(loader)), std::memset(lock, 0, sizeof(lock));
  InitializeCriticalSection(reinterpret_cast<CRITICAL_SECTION*>(lock + 2));
  loader[6] = work, loader[1] = Ptr32(lock);
  *reinterpret_cast<uint32_t**>(0x75C3E8) = loader, g_log.clear();
  reinterpret_cast<void(__cdecl*)()>(0x402AB0)();
  CHECK(reinterpret_cast<uint8_t*>(loader)[0x1D] == (work != 0));
  CHECK(g_log.empty() == (work != 0x409C20) && (work != 0x409C20 || g_log.find("told to stop, from 0x") != std::string::npos));
}
{  // A battle that starts while the loader is still at work gets no last try, and the stage sounds stay the empty ones.
  static uint32_t loader[16];
  g_all_reads_fail = true;
  *reinterpret_cast<uint32_t**>(0x75C3E8) = nullptr;
  Start(list, 11);
  g_all_reads_fail = false, loader[6] = 0x409C20;
  *reinterpret_cast<uint32_t**>(0x75C3E8) = loader, g_log.clear();
  begin_battle();
  CHECK(g_log.find("no last try") != std::string::npos && *reinterpret_cast<uint32_t*>(g_battle[0x98 / 4] + 12) == 2);
  *reinterpret_cast<uint32_t**>(0x75C3E8) = nullptr;
  end_battle();
  CHECK(Used() == at_start);
}
// A spoken line that is stopped while it is loaded: stops the loader only when the loader works for the line.
for (const uint32_t work : {0x409C20u, 0x59F4A0u}) {
  static uint32_t loader[16], line[64];
  static bool stopped;
  stopped = false, g_log.clear();
  loader[6] = work;
  std::memset(line, 0, sizeof(line));
  line[(0xC + 0x1C) / 4] = 2, line[0x94 / 4] = 7;
  *reinterpret_cast<uint32_t**>(0x75C3E8) = loader;
  Jump(0x402AB0, +[] { stopped = true; }), Jump(0x4028A0, +[] { return 1; });
  uint32_t* const spoken = line;
  __asm {
    pushad
    mov edi, spoken
    xor eax, eax
    mov ecx, 0x59F160
    call ecx
    popad
  }
  CHECK(stopped == (work != 0x409C20) && g_log.empty() == stopped);
  CHECK(!line[(0xC + 0x1C) / 4] && line[0x94 / 4] == 0x624);
  *reinterpret_cast<uint32_t**>(0x75C3E8) = nullptr;
}
// A unit with a group that no officer has, as from a damaged unit table: skipped.
g_units[100][2] = 53 + kMaxGuests, g_log.clear();
Start({100, 0}, 0), begin_battle();
CHECK(g_log.empty() && g_battle[0x98 / 4]);
end_battle();
