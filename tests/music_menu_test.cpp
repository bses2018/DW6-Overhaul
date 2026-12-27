// Offline test of game/music_menu.cpp: runs the game's own loading screen (FUN_005aac60, FUN_005ab280, FUN_005aad20),
// text layout (FUN_00557e20), prompt bar (FUN_00559af0), music manager (FUN_0059b8e0 and what belongs to it) and event
// action 70 (FUN_0053dc80). Stand-ins: the audio driver, the disk, the sounds, Direct3D.
//
//   cl /nologo /std:c++20 /EHsc /W4 /MT /DNOMINMAX /DUNICODE /D_CRT_SECURE_NO_WARNINGS /I src /I include tests\music_menu_test.cpp
//       /link /BASE:0x20000000 /DYNAMICBASE:NO /FIXED        (x86)
//   music_menu_test.exe <DW6_WIN.exe> [start of the names of the pictures: what is drawn, as text [a real orochi3.g1l]]
// It writes mods\bgm\orochi3.g1l next to the test, never into the game's folder.
#include "game_exe.h"

#include "game/music_menu.cpp"

#include <map>

static DW6OV_Settings g_settings = {};
static bool g_pack = false;
static int g_sub = 3;
static std::string g_log;
namespace dw6::config {
DW6OV_Settings& Get() { return g_settings; }
const std::wstring& GameDir() {
  static const std::wstring dir = [] {
    wchar_t self[MAX_PATH];
    GetModuleFileNameW(nullptr, self, MAX_PATH);
    std::wstring s = self;
    return s.substr(0, s.find_last_of(L'\\') + 1);
  }();
  return dir;
}
}  // namespace dw6::config
namespace dw6::log {
void Write(const char* format, ...) {
  char line[512];
  va_list args;
  va_start(args, format);
  std::vsnprintf(line, sizeof line, format, args);
  va_end(args);
  g_log = line;
}
}  // namespace dw6::log
namespace dw6::game {
int BattleScreenState(int*) { return g_sub; }
bool Ps2MusicPackActive() { return g_pack; }
}  // namespace dw6::game

static void Jump(uint32_t at, const void* to) {
  *reinterpret_cast<uint8_t*>(at) = 0xE9;
  *reinterpret_cast<uint32_t*>(at + 1) = reinterpret_cast<uint32_t>(to) - (at + 5);
}
static uint8_t* g_trampoline;
namespace dw6::hooks {
bool Matches(uintptr_t at, const uint8_t* want, size_t n) { return !std::memcmp(reinterpret_cast<void*>(at), want, n); }
bool WriteMemory(void* at, const void* data, size_t n) { return std::memcpy(at, data, n), true; }
bool Detour(void* target, void* detour, void** original, const char*) {  // for push esi; mov esi, eax; call
  const auto at = reinterpret_cast<uint32_t>(target);
  std::memcpy(g_trampoline, target, 3);
  g_trampoline[3] = 0xE8;
  *reinterpret_cast<uint32_t*>(g_trampoline + 4) =
      at + 8 + *reinterpret_cast<uint32_t*>(at + 4) - reinterpret_cast<uint32_t>(g_trampoline + 8);
  Jump(reinterpret_cast<uint32_t>(g_trampoline + 8), reinterpret_cast<void*>(at + 8));
  *original = g_trampoline;
  Jump(at, detour);
  return true;
}
}  // namespace dw6::hooks

static int g_checks = 0, g_failed = 0;
static void Check(bool ok, const char* what) {
  ++g_checks;
  if (!ok) ++g_failed, std::printf("FAIL: %s\n", what);
}

// ---- the game's objects and stand-ins --------------------------------------------------------------------------------
static uint8_t g_screen[0x8000], g_music[0x80], g_driver[0x20], g_stream[0x20], g_bar[0x2000], g_queue[0x2040], g_textstate[0x100];
static uint8_t g_units_block[0x70000], g_battle_flags[0x100], g_options[0x4000], g_fade[0x100];
static uint32_t g_set[4], g_offsets[6 + 43], g_sound_system;
static bool g_playing = false, g_disk_done = false;
static int g_stream_track = -1, g_starts = 0, g_stops = 0, g_sounds = 0, g_last_sound = 0, g_drawn = 0;
static uint32_t g_start_mode = 0;
static float g_start_position = 0;

static uint32_t __cdecl Status() { return g_playing ? 1 : 0; }
static uint32_t __stdcall Stop(uint32_t) { return g_stops += g_playing, g_playing = false, 0; }
static void* g_stream_file = nullptr;
static uint32_t g_stream_offset = 0;
static uint32_t __stdcall Start(void* file, uint32_t offset) {
  g_stream_file = file, g_stream_offset = offset;
  uint32_t* parameters;
  __asm mov parameters, edi
  g_start_mode = parameters[0];
  g_start_position = *reinterpret_cast<float*>(&parameters[3]);
  g_stream_track = static_cast<int>(offset) - 1000;
  g_playing = true;
  return ++g_starts, 0;
}
static uint32_t __stdcall SoundStub(void*) { return ++g_sounds; }
static uint32_t __cdecl DiskDone() { return g_disk_done; }
static uint32_t __cdecl Yes() { return 1; }
static uint8_t* __cdecl Options() { return g_options; }
// What the game would draw, in its order; for the picture also as text (sprites and quads; the depth is the last number).
static FILE* g_picture = nullptr;
static std::vector<uint8_t*> g_order;
static void Numbers(const uint8_t* p, int from, int to) {
  for (int i = from; i < to; i += 4) std::fprintf(g_picture, " %g", *reinterpret_cast<const float*>(p + i));
}
static void Words(const uint8_t* p, int from, int to) {
  for (int i = from; i < to; i += 4) std::fprintf(g_picture, " %08X", *reinterpret_cast<const uint32_t*>(p + i));
}
static uint8_t* __fastcall DrawSprite(uint8_t* p, void*, void*, void*) {
  g_order.push_back(p), ++g_drawn;
  if (g_picture && !(p[4] & 0x80)) {
    std::fprintf(g_picture, "S"), Words(p, 4, 12), Numbers(p, 12, 28), Words(p, 28, 32), Numbers(p, 32, 52);
    std::fprintf(g_picture, "\n");
  }
  return p + 0x34;
}
static uint8_t* __fastcall DrawQuad(uint8_t* p, void*, void*, void*) {
  g_order.push_back(p), ++g_drawn;
  if (g_picture && !(p[4] & 0x80)) {
    std::fprintf(g_picture, "Q"), Words(p, 4, 12), Numbers(p, 12, 44), Words(p, 44, 60), Numbers(p, 60, 96);
    std::fprintf(g_picture, "\n");
  }
  return p + 0x60;
}
static uint8_t* __fastcall DrawMove(uint8_t* p, void*, void*, void*) { return p + 0x1C; }
static uint32_t __stdcall Setup(void*) { return 0; }
static int __cdecl Print(const char*, ...) { return 0; }

static uint32_t& Pressed() { return *reinterpret_cast<uint32_t*>(0x75BEF8); }
static int32_t& Current() { return At<int32_t>(g_music, 0x0C); }
static uint32_t& ScreenState() { return At<uint32_t>(g_screen, 0x18); }

// The call sites themselves, so that the hooks at them run. False if a register that callers keep has changed.
static bool Kept(uint32_t function, uint32_t in_eax, uint32_t in_esi, int* out = nullptr) {
  uint32_t changed, result;
  __asm {
    push ebx
    push esi
    push edi
    mov eax, in_eax
    mov ecx, function
    mov esi, in_esi
    mov ebx, 11111111h
    mov edi, 22222222h
    push esi
    call ecx
    pop edx
    xor ebx, 11111111h
    xor edi, 22222222h
    xor esi, edx
    or ebx, edi
    or ebx, esi
    mov edx, ebx
    pop edi
    pop esi
    pop ebx
    mov changed, edx
    mov result, eax
  }
  if (out) *out = static_cast<int>(result);
  return changed == 0;
}

// The keyboard and the pads as the game sees them. The words of buttons come from the game's own FUN_00616a50, which
// reads its own table of keys (FUN_00611860) and the bindings of the pad: the test knows keys and directions, not bits.
enum Key { kEsc = 0x01, kTab = 0x0F, kEnter = 0x1C, kKeyUp = 0xC8, kKeyLeft = 0xCB, kKeyRight = 0xCD, kKeyDown = 0xD0, kPageDown = 0xD1, kDelete = 0xD3 };
static uint8_t* const g_key_pressed = reinterpret_cast<uint8_t*>(0x75BCD0);
static uint8_t* const g_key_held = reinterpret_cast<uint8_t*>(0x75AEB8);
static uint8_t* const g_key_repeated = reinterpret_cast<uint8_t*>(0x75B0F8);
struct Binding {  // FUN_00612890: two of them per action, the second one for the keyboard in the default table
  uint32_t kind[2];
  struct {
    int32_t device;
    uint8_t axis, button, pad[2];
    uint32_t direction, number;
  } use[2];
};
static_assert(sizeof(Binding) == 0x28);
static void* __stdcall AllocateTable(uint32_t** table, uint32_t count) {  // FUN_00612670 without the game's heap
  table[0] = static_cast<uint32_t*>(std::malloc(count * sizeof(Binding)));
  std::memset(table[0], 0xFF, count * sizeof(Binding));
  table[1] = reinterpret_cast<uint32_t*>(count);
  return table[0];
}
__declspec(naked) static void AllocateHook() {
  __asm {
    push dword ptr [esp + 4]
    push esi
    call AllocateTable
    ret 4
  }
}
static float g_pad_held[32], g_pad_pressed[32], g_pad_repeated[32];
static void MakePad() {  // a pad whose button n is action n of the button settings
  static uint8_t device[0x200];
  static void* devices[2] = {nullptr, device};
  At<float*>(device, 0x148) = g_pad_held;
  At<float*>(device, 0x14C) = g_pad_pressed;
  At<float*>(device, 0x158) = g_pad_repeated;
  *reinterpret_cast<void**>(0x766F70) = devices;
  *reinterpret_cast<void**>(0x766F74) = devices + 2;
  auto* actions = *reinterpret_cast<Binding**>(0x766EE0);
  for (uint32_t i = 0; i < 0x14; ++i) actions[i].use[1] = {0, 0, 0, {}, 0, i};
}
static int PadAction(uint32_t key) {  // the action that the default settings give this key
  static std::vector<uint32_t> keys;
  const auto* actions = *reinterpret_cast<const Binding* const*>(0x766EE0);
  if (keys.empty())
    for (uint32_t i = 0; i < 0x14; ++i) keys.push_back(actions[i].use[0].number);
  return static_cast<int>(std::find(keys.begin(), keys.end(), key) - keys.begin());
}
static void Poll() { reinterpret_cast<void(__cdecl*)()>(0x616A50)(); }

// A function of the game with its arguments in registers and up to three on the stack.
__declspec(naked) static uint32_t __cdecl Stock(uint32_t /*function*/, uint32_t /*eax*/, uint32_t /*edi*/, uint32_t, uint32_t, uint32_t) {
  __asm {
    push ebp
    mov ebp, esp
    push ebx
    push esi
    push edi
    push dword ptr [ebp + 28]
    push dword ptr [ebp + 24]
    push dword ptr [ebp + 20]
    mov eax, [ebp + 12]
    mov edi, [ebp + 16]
    call dword ptr [ebp + 8]
    lea esp, [ebp - 12]
    pop edi
    pop esi
    pop ebx
    pop ebp
    ret
  }
}
static uint32_t Bits(float f) { return *reinterpret_cast<uint32_t*>(&f); }

static int Run();
// One frame with these keys newly pressed.
static int Frame(std::initializer_list<uint32_t> keys = {}) {
  for (const uint32_t k : keys) g_key_pressed[k] = g_key_repeated[k] = 1, g_key_held[k] = 0x80;
  Poll();
  const int result = Run();
  for (const uint32_t k : keys) g_key_pressed[k] = g_key_repeated[k] = g_key_held[k] = 0;
  return result;
}
// One frame with this action of the pad: newly pressed, held, or held and due for a repeat.
enum How { kPress, kHold, kRepeat };
static int Pad(int action, How how = kPress) {
  g_pad_held[action] = 1, g_pad_pressed[action] = how == kPress, g_pad_repeated[action] = how != kHold;
  Poll();
  const int result = Run();
  g_pad_held[action] = g_pad_pressed[action] = g_pad_repeated[action] = 0;
  return result;
}
static int Run() {
  const uint32_t pressed = Pressed();
  // The site is `mov eax, [0x75C5B4]; call ...; test eax, eax`: run it with a ret behind the call.
  int result = 0;
  uint8_t behind = *reinterpret_cast<uint8_t*>(0x40C2BA);
  *reinterpret_cast<uint8_t*>(0x40C2BA) = 0xC3;
  Check(Kept(0x40C2B0, 0, 0x33333333, &result), "registers of the loading screen's update");
  *reinterpret_cast<uint8_t*>(0x40C2BA) = behind;
  Check(Pressed() == pressed, "the buttons are as before afterwards");
  g_order.clear();
  Check(Kept(0x5AAD20, reinterpret_cast<uint32_t>(g_screen), 0x44444444), "registers of the drawing");
  Check(At<uint32_t>(g_queue, 0x2014) == 0, "the queue is empty after drawing");
  Check(Kept(0x59B8E0, reinterpret_cast<uint32_t>(g_music), 0x55555555), "registers of the music manager");
  return result;
}
static void Tick() { Check(Kept(0x59B8E0, reinterpret_cast<uint32_t>(g_music), 0x55555555), "registers of the music manager"); }

static std::map<uint32_t, int> g_wanted;  // battle: what the player takes in the list there
static void Open(uint32_t scenario, bool demo = false) {
  g_sub = 3;
  std::memset(g_screen, 0, sizeof g_screen);
  Stock(0x5AAD90, 0, 0, reinterpret_cast<uint32_t>(g_screen) + 0x20, 0, 0);  // its prims
  auto& art = *reinterpret_cast<dw6::game::Sprite*>(g_screen + 0x20);  // ui/battle/btlNN_e, texture 0
  art.texture = reinterpret_cast<void*>(0xA0000065u);
  art.u1 = 0.625f, art.v1 = 0.703125f, art.x1 = 1280, art.y1 = 720;
  static float place[2] = {240, 512};
  Stock(0x56C190, *reinterpret_cast<uint32_t*>(0x75C588), reinterpret_cast<uint32_t>(place),
        reinterpret_cast<uint32_t>(g_screen) + 0x7AD4, Bits(800), Bits(0.6f));  // the loading bar
  At<uint32_t>(g_screen, 0) = scenario;
  g_screen[0x14] = demo;
  At<uint32_t>(g_bar, 0x1B20) = 0x0B;
  g_disk_done = g_playing = false;
  At<uint32_t>(g_battle_flags, 0) = 0x10000;
  Current() = -1;
  At<int32_t>(g_music, 0x24) = At<int32_t>(g_music, 0x40) = At<int32_t>(g_music, 0x54) = -1;
  Frame();  // fade in
  Check(ScreenState() == 1, "faded in");
  Check(dw6::game::g_choice == dw6::game::kOwn, "every battle begins with the stage's own music");
  if (g_wanted.contains(scenario)) dw6::game::g_choice = g_wanted[scenario];
}
static void Event(int track) {
  int action[2] = {70, track};
  Check(Kept(0x53DC80, reinterpret_cast<uint32_t>(action), 0x66666666), "registers of the event");
}
// The end of the loading screen: FUN_0040a570 starts the parked music through FUN_00433390.
static void Begin() {
  for (int i = 0; i < 5 && ScreenState() != 3; ++i) Frame();
  Check(ScreenState() == 3 && Frame() == 1, "the loading screen ends");
  g_sub = 0;
  reinterpret_cast<void(__stdcall*)(void*)>(0x433390)(g_units_block + 0x6BA78);
  At<uint32_t>(g_battle_flags, 0) = 0;
  Tick();
}
static bool Unlocked(int track) {
  for (int i = 0; i < 40; ++i)
    if (reinterpret_cast<const uint8_t*>(0x7228DC)[i] == track) return g_options[0xB4 + i / 8] >> i % 8 & 1;
  return false;
}
static uint32_t Drawn(const void* p) {  // its place in the order of the last frame
  return static_cast<uint32_t>(std::find(g_order.begin(), g_order.end(), p) - g_order.begin());
}
// The one line of the closed list, or the letters of the open one: inside these bounds and none lost.
static bool Inside(float x0, float y0, float x1, float y1) {
  using namespace dw6::game;
  bool in = g_quad_count > 0 && g_quad_count < std::size(g_quads);
  for (uint32_t i = 0; i < g_quad_count; ++i) {
    const Quad& q = g_quads[i];
    in = in && q.vtable == 0x720FAC && q.texture && q.z >= 0 && q.z < 0.9999f;
    for (const Point& p : q.at) in = in && p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1;
  }
  return in;
}
// The next frame as text.
static void Picture(const char* prefix, const char* name) {
  if (!prefix || fopen_s(&g_picture, (std::string(prefix) + name + ".txt").c_str(), "w")) return;
  // A page of the loading screen as the game lays it out (300 letters behind +0xD8); the words are ours.
  using namespace dw6::game;
  uint8_t kept[0x100];
  std::memcpy(kept, g_textstate, sizeof kept);
  At<float>(g_textstate, 0x34) = 240, At<float>(g_textstate, 0x38) = 192, At<float>(g_textstate, 0x3C) = 20;
  At<float>(g_textstate, 0x40) = 32, At<float>(g_textstate, 0x50) = 4, At<float>(g_textstate, 0x54) = 800;
  At<uint32_t>(g_textstate, 0x60) = At<uint32_t>(g_textstate, 0x64) = 7, At<uint32_t>(g_textstate, 0x68) = 2;
  At<float>(g_textstate, 0x58) = At<float>(g_textstate, 0x5C) = 0, At<uint32_t>(g_textstate, 0x6C) = 0;
  LayOut("These lines stand where the story of the battle is told while the game loads. They are as large and as bright as "
         "the real ones, and there are as many of them, so that the picture shows how much of the page can still be seen "
         "behind the open list.", g_textstate, g_screen + 0xD8, 300, 1);
  std::memcpy(g_textstate, kept, sizeof kept);
  At<uint32_t>(g_screen, 0x10) = 400;
  Check(Kept(0x5AAD20, reinterpret_cast<uint32_t>(g_screen), 0x44444444), "registers of the drawing");
  std::fclose(g_picture), g_picture = nullptr;
  At<uint32_t>(g_screen, 0x10) = 0;
  for (int i = 0; i < 300; ++i) g_screen[0xD8 + i * 0x34 + 4] |= 0x80;
}
static bool PageFits() {  // rows end before the loading bar, letters before the end of the row
  using namespace dw6::game;
  bool fits = Inside(-170, 0, 1280, 720);
  for (uint32_t i = 0; i < g_quad_count; ++i) {
    const Quad& q = g_quads[i];
    if (q.z != kBehind) continue;
    fits = fits && q.at[3].y <= 492 && q.at[0].y >= kRow0 && q.at[1].x <= kRowEnd + 1;
    if ((reinterpret_cast<uint32_t>(q.texture) & 0xFF) == 100) fits = fits && q.at[1].x <= kRowX1;
  }
  return fits;
}

// The second music file: tracks 16, 17, ... with small streams, the first 12 fit for a random battle.
constexpr uint32_t kSongs = 20, kSongsAt = 0x18 + 4 * kSongs + 8 + 64 * kSongs, kSongSize = 0x20 + 40;
static std::vector<uint8_t> Pack() {
  std::vector<uint8_t> d(kSongsAt + kSongs * kSongSize);
  const uint32_t head[] = {static_cast<uint32_t>(d.size()), kSongsAt, 0, kSongs};
  std::memcpy(&d[0], "_L1G0000", 8);
  std::memcpy(&d[8], head, 16);
  std::memcpy(&d[0x18 + 4 * kSongs], "WO3U\1\0\0", 8);
  for (uint32_t i = 0; i < kSongs; ++i) {
    const uint32_t at = kSongsAt + i * kSongSize;
    At<uint32_t>(&d[0x18], 4 * i) = at;
    uint8_t* record = &d[0x18 + 4 * kSongs + 8 + 64 * i];
    At<uint16_t>(record, 0) = static_cast<uint16_t>(16 + i), At<uint16_t>(record, 2) = i < 12;
    std::snprintf(reinterpret_cast<char*>(record + 4), 60, "Song number %02u", i + 1);
    std::memcpy(&d[at], "KOVS", 4);
    At<uint32_t>(&d[at], 4) = kSongSize - 0x20;
  }
  return d;
}
static std::wstring PackFile() { return dw6::config::GameDir() + L"mods\\bgm\\orochi3.g1l"; }
static void Put(const std::vector<uint8_t>& d) {
  std::ofstream(PackFile(), std::ios::binary).write(reinterpret_cast<const char*>(d.data()), static_cast<std::streamsize>(d.size()));
}
// The game keeps the file open; only the test ever takes it away.
static void TakeAway() {
  using namespace dw6::game;
  if (g_orochi_state == kReady) CloseHandle(At<HANDLE>(g_orochi_set, 0x10 + 0x18));
  g_orochi_state = kNotYet;
  At<void*>(g_driver, 0x14) = nullptr;  // else the driver would give back an object that is made anew
  DeleteFileW(PackFile().c_str());
}
static std::vector<std::string> Names() {
  std::vector<std::string> names;
  for (const auto& e : dw6::game::g_list) names.push_back(e.name);
  return names;
}
static void Load() { dw6::game::LoadOrochi(), dw6::game::BuildList(g_pack); }
// From the loading screen to the first stream of the battle, whose own music is this track.
static void Fight(int battle, int own) {
  Open(battle);
  Event(own);
  g_disk_done = true;
  Frame();
  Frame({kEnter});
  Begin();
}

int main(int argc, char** argv) {
  using namespace dw6::game;
  if (argc < 2) return std::printf("usage: music_menu_test <DW6_WIN.exe> [picture]\n"), 2;
  if (std::strcmp(argv[argc - 1], "child") != 0) return RunChild();
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  if (!MapExe(argv[1])) return 2;
  g_trampoline = static_cast<uint8_t*>(VirtualAlloc(nullptr, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));

  // --- nothing is written when the setting is off or a place has other bytes
  const std::vector<uint8_t> stock(kExe, kExe + kImage);
  const auto untouched = [&] { return !std::memcmp(kExe, stock.data(), kImage); };
  InstallMusicMenu();
  Check(untouched() && g_log.empty(), "setting off: not one byte of the game changes");
  g_settings.music_menu = 1;
  for (const uint32_t at : {0x40C2B5u, 0x5AAD3Bu, 0x59B9A9u, 0x53DC80u, 0x5AB283u, 0x557E20u, 0x559AF0u, 0x59BC50u, 0x60D760u, 0x566D60u, 0x720FB0u, 0x71504Cu, 0x5AAD23u, 0x59B5D5u, 0x686975u, 0x620F92u}) {
    uint8_t& byte = *reinterpret_cast<uint8_t*>(at);
    const uint8_t was = byte;
    byte ^= 0xFF;
    InstallMusicMenu();
    byte = was;
    Check(untouched() && g_log.find("other code") != std::string::npos, "other bytes: nothing changes, and the log says so");
  }

  // --- the objects
  *reinterpret_cast<void**>(0x75C5B4) = g_screen;
  *reinterpret_cast<void**>(0x75C5A4) = g_music;
  *reinterpret_cast<void**>(0x75C544) = g_bar;
  *reinterpret_cast<void**>(0x75C52C) = g_queue;
  *reinterpret_cast<void**>(0x75C53C) = g_textstate;
  *reinterpret_cast<void**>(0x75C430) = g_units_block;
  *reinterpret_cast<void**>(0x75C4DC) = g_battle_flags;
  *reinterpret_cast<void**>(0x75C400) = g_fade;
  static uint32_t textures[256], pack[8], packs[4];  // ui/station_e, which has the pictures of the buttons
  pack[4] = reinterpret_cast<uint32_t>(textures);
  packs[0] = reinterpret_cast<uint32_t>(pack);
  *reinterpret_cast<void**>(0x75C588) = packs;
  At<uint32_t>(g_queue, 0x2010) = reinterpret_cast<uint32_t>(g_queue + 0x10);
  for (int i = 0; i < 43; ++i) g_offsets[6 + i] = 1000 + i;
  g_set[1] = 1000, g_set[3] = reinterpret_cast<uint32_t>(g_offsets);
  At<void*>(g_music, 4) = g_driver;
  At<void*>(g_music, 8) = g_set;
  At<void*>(g_driver, 0x0C) = g_stream;
  for (int i = 0; i < 256; ++i) textures[i] = 0xA0000000u | i;
  At<uint32_t>(g_textstate, 8) = 0xA0000000u | 100;  // the font
  At<int>(g_textstate, 0x24) = 0, At<int>(g_textstate, 0x28) = 1;  // the caps for confirm and cancel, as FUN_00558390 sets them
  *reinterpret_cast<void**>(0x720FA4) = reinterpret_cast<void*>(DrawSprite);
  *reinterpret_cast<void**>(0x720FB0) = reinterpret_cast<void*>(DrawQuad);
  *reinterpret_cast<void**>(0x720FC8) = reinterpret_cast<void*>(DrawMove);
  Jump(0x621990, reinterpret_cast<void*>(Status));
  Jump(0x621840, reinterpret_cast<void*>(Stop));
  Jump(0x621700, reinterpret_cast<void*>(Start));
  Jump(0x59C290, reinterpret_cast<void*>(SoundStub));
  Jump(0x402B20, reinterpret_cast<void*>(DiskDone));
  Jump(0x4097C0, reinterpret_cast<void*>(Yes));  // the fade has ended
  Jump(0x60E550, reinterpret_cast<void*>(Options));
  Jump(0x627980, reinterpret_cast<void*>(Yes));
  Jump(0x554190, reinterpret_cast<void*>(Setup));
  Jump(0x6AC0D5, reinterpret_cast<void*>(Print));
  Jump(0x612670, reinterpret_cast<void*>(AllocateHook));
  reinterpret_cast<void(__cdecl*)()>(0x611860)();  // the keys of the menus
  reinterpret_cast<void(__cdecl*)()>(0x610F40)();  // the button settings of player 1
  const int pad_up = PadAction(0x11), pad_down = PadAction(0x1F), pad_left = PadAction(0x1E), pad_right = PadAction(0x20);  // W S A D
  Check(pad_up < 0x14 && pad_down < 0x14 && pad_left < 0x14 && pad_right < 0x14, "the four directions of the button settings");
  MakePad();
  for (const uint32_t at : {0x409810u, 0x5AB6C0u, 0x559D90u, 0x403B60u, 0x403C10u, 0x403C60u, 0x627B50u})
    *reinterpret_cast<uint8_t*>(at) = 0xC3;
  Stock(0x559ED0, 0, 0, reinterpret_cast<uint32_t>(g_bar), 0, 0);  // the prompts
  Stock(0x55A010, 0, 0, 0, 0, 0);
  const char* prefix = argc > 3 ? argv[2] : nullptr;
  const char* real_pack = argc > 4 ? argv[3] : nullptr;
  int32_t& parked = At<int32_t>(g_units_block, 0x6BE2C);

  // --- the stock code, for comparison: event 0 parks the track, confirm begins, the track plays
  Open(3);
  Event(5);
  Check(parked == 5, "stock: the music of the stage is put aside while loading");
  g_disk_done = true;
  Frame();
  Check(At<uint32_t>(g_bar, 0x1B5C) == 0x25, "stock: Begin Battle");
  Frame({kEnter});
  Check(ScreenState() == 2, "stock: confirm begins the battle");
  Begin();
  Check(g_playing && g_stream_track == 5 && Current() == 5, "stock: the stage's music plays");

  // --- the list
  uint8_t status[5];  // the check of the bytes wants the game's own driver
  std::memcpy(status, reinterpret_cast<void*>(0x621990), 5);
  void* const draws_quad = *reinterpret_cast<void**>(0x720FB0);
  std::memcpy(reinterpret_cast<void*>(0x720FB0), &stock[0x320FB0], 4);
  std::memcpy(reinterpret_cast<void*>(0x621990), &stock[0x221990], 5);
  InstallMusicMenu();
  std::memcpy(reinterpret_cast<void*>(0x621990), status, 5);
  *reinterpret_cast<void**>(0x720FB0) = draws_quad;
  Check(g_log.find("menu on the loading screen") != std::string::npos, "installed");
  Check(g_list.size() == 24 && Find(40) < 0 && Find(22) < 0 && Find(33) < 0 && Find(39) < 0, "the list without the pack: 2 + 22");
  Check(g_list[0].track == kOwn && g_list[1].track == kRandom && IsTheme(g_list[2].track), "own, random, themes");
  bool names = true;
  for (const Entry& e : g_list) names &= e.name && std::strlen(e.name) > 2 && std::strlen(e.name) < 40;
  Check(names, "every entry has a name");
  Check(!std::strcmp(g_list[Find(11)].name, "Lu Bu's Theme") && !std::strcmp(g_list[Find(21)].name, "Commander"), "each name stands for its own track");
  BuildList(true);
  Check(g_list.size() == 27 && Find(42) == 26, "the list with the pack has three more, behind the themes");
  g_pack = true;
  *reinterpret_cast<uint8_t*>(0x59B8F4) = 42;  // as ps2content.cpp does with the pack
  *reinterpret_cast<uint8_t*>(0x43339E) = 43;

  // --- nothing chosen: as the stock code, and no file
  Open(3);
  Event(5);
  Check(g_shown && !g_open && g_choice == kOwn && Inside(230, 555, 1050, 620), "one line under the loading bar");
  Check(g_drawn > 0, "it is drawn");
  Picture(prefix, "_closed");
  g_disk_done = true;
  Frame();
  Check(At<uint32_t>(g_bar, 0x1B5C) == 0x25, "Begin Battle as before");
  Frame({kEnter});
  Begin();
  Check(g_stream_track == 5 && Current() == 5, "nothing chosen: the stage's own music");
  const int stops = g_stops;
  Event(9);
  Tick();
  Check(g_stops == stops + 1 && g_stream_track == 9, "nothing chosen: a change in the battle works as before");

  // --- opened while the game still loads
  Open(3);
  Event(5);
  Frame({kTab});
  Check(g_open && g_row == 0, "Tab opens the list at the present choice");
  Check(At<uint32_t>(g_bar, 0x1B5C) == 4, "Select, Enter, Back");
  Check(PageFits(), "all letters are inside the panel");
  Choose(4);
  for (int i = 0; i < 40; ++i) Frame();
  Picture(prefix, "_top");
  Frame();
  Check(Drawn(g_screen + 0x20) < Drawn(g_back) && Drawn(g_back) + 2 == Drawn(&g_dim) && Drawn(&g_dim) < Drawn(g_screen + 0x7AD4),
        "the page, then the art again and the veil, then the loading bar");
  Check(g_back[0].texture == reinterpret_cast<void*>(0xA0000065u) && !(g_back[0].flags & 0xF00000) && g_back[0].x1 == 1280, "over everything");
  Check(Drawn(g_screen + 0x7AD4) < Drawn(g_mask) && Drawn(g_mask) + 3 == Drawn(g_quads), "then the masks and the rows");
  Check(Drawn(g_quads) + g_quad_count == Drawn(g_bar) && Drawn(g_bar) < g_order.size(), "and the prompts in front");
  Choose(0);
  std::memset(g_textstate + 0x2C, 0x5A, 0x48);
  Frame({kKeyDown});
  bool whole = true;
  for (int i = 0x2C; i < 0x74; ++i) whole &= g_textstate[i] == 0x5A;
  Check(whole && g_row == 1, "down; the game's text settings are as before");
  Frame({kKeyUp});
  Frame({kKeyUp});
  Check(g_row == 26 && g_top == 19 && PageFits(), "up from the first entry: the last one");
  Frame({kKeyRight});
  Check(g_row == 26, "a page further stays there");
  g_row = 10, g_top = 8;
  Pad(pad_down);
  Check(g_row == 11, "pad: down is one entry");
  Pad(pad_down, kHold);
  Pad(pad_down, kHold);
  Check(g_row == 11, "pad: held, but not due: nothing");
  Pad(pad_down, kRepeat);
  Check(g_row == 12, "pad: held and due: one more");
  Pad(pad_up);
  Check(g_row == 11, "pad: up is one entry");
  Pad(pad_right);
  Check(g_row == 19, "pad: right is a page");
  Pad(pad_left);
  Check(g_row == 11, "pad: left is a page back");
  const int pad_l1 = PadAction(0x2A), pad_r1 = PadAction(0x18);  // left shift and O; that these are L1 and R1 was measured
  if (pad_l1 < 0x14 && pad_r1 < 0x14) {
    Pad(pad_r1);
    Check(g_row == 19, "pad: R1 is a page");
    Pad(pad_l1);
    Check(g_row == 11, "pad: L1 is a page back");
  } else {
    Check(false, "the shoulder buttons are in the button settings");
  }
  Frame({kPageDown});
  Check(g_row == 19, "PgDn, the button of R1: a page");
  Frame({kDelete});
  Check(g_row == 11, "Delete, the button of L1: a page back");
  for (int i = 0; i < 100 && g_row != 26; ++i) Frame({kKeyDown});
  Frame({kKeyLeft});
  Check(g_row == 18 && g_top == 18, "a page back");
  for (int i = 0; i < 41; ++i) {
    Frame({kKeyDown});
    Check(g_row >= g_top && g_row < g_top + kRows && PageFits(), "every page fits");
  }
  for (int i = 0; i < 100 && g_row != Find(40); ++i) Frame({kKeyDown});
  Frame({kTab});
  Frame({kTab});  // closed and opened again: the rows come out
  Choose(Find(40));
  for (int i = 0; i < 16; ++i) {
    Frame();
    Check(PageFits(), "the rows on their way");
    if (i == 2 || i == 6 || i == 11) Picture(prefix, i == 2 ? "_a" : i == 6 ? "_b" : "_c");
  }
  for (int i = 0; i < 40; ++i) Frame();
  Picture(prefix, "_open");
  Sleep(kPreviewAfter + 50);
  Frame();
  Check(!g_playing && !g_preview, "no preview while the game loads");
  g_disk_done = true;
  Frame();
  Check(g_screen[0x15] == 1 && ScreenState() == 1, "loading ends under the open list");
  Check(At<uint32_t>(g_bar, 0x1B5C) == 4, "Begin Battle does not cover the prompts of the list");
  Frame();
  Check(g_playing && g_stream_track == 40 && !Unlocked(40), "then the preview plays");
  Frame({kKeyDown});
  Check(!g_playing, "another entry ends it");
  Sleep(kPreviewAfter + 50);
  std::memset(g_options, 0, sizeof g_options);
  const int row12 = Find(12);
  for (int i = 0; i < 100 && g_row != row12; ++i) Frame({kKeyDown});
  Sleep(kPreviewAfter + 50);
  Frame();
  Frame();
  Check(g_playing && g_stream_track == 12 && !Unlocked(12), "a preview does not open a track in the gallery");
  Frame({kEnter});
  Check(!g_open && ScreenState() == 1 && g_choice == 12 && !g_playing, "confirm takes the entry and does not begin the battle");
  Check(At<uint32_t>(g_bar, 0x1B5C) == 0x25, "Begin Battle is back at once");
  Frame();
  Frame({kEnter});
  Check(ScreenState() == 2, "the next confirm begins it");
  Begin();
  Check(g_playing && g_stream_track == 12, "the chosen track plays in the battle");
  Check(Current() == 5 && At<int>(g_music, 0x54) == 5, "the game knows the stage's own track (interim save, restart)");
  Check(At<uint8_t>(g_music, 0x1C) & 1 && Unlocked(5), "in a loop; the gallery opens the stage's track");

  // --- in the battle
  int starts = g_starts;
  int stopped = g_stops;
  Event(16);
  Tick();
  Check(g_starts == starts && g_stops == stopped && g_playing && Current() == 16 && Unlocked(16),
        "a change of the theme: the chosen track goes on, the new number is noted");
  for (const int special : {11, 19, 20, 21}) {
    Event(special);
    Tick();
    Check(g_stream_track == special && Current() == special, "Lu Bu, a rival, a place, a commander: their own theme cuts in");
    g_playing = false;
    Tick();
    Tick();
    Check(g_stream_track == special, "also after an unexpected stop");
    Event(16);
    Tick();
    Check(g_stream_track == 12 && Current() == 16, "then the chosen track again");
  }
  Event(11);
  Tick();
  Event(19);
  Tick();
  Check(g_stream_track == 19, "from one special theme to the next");
  Event(22);
  Tick();
  Check(g_stream_track == 22, "victory after it");
  Event(16);
  Tick();
  starts = g_starts;
  Event(12);
  Tick();
  Check(g_starts == starts && Current() == 12, "also when the event asks for the chosen track itself");
  Event(22);
  Check(!g_playing, "victory stops it");
  Tick();
  Check(g_stream_track == 22 && Current() == 22, "victory plays as itself");
  Event(7);
  Tick();
  Check(g_stream_track == 12 && Current() == 7, "a theme after it is the chosen track again");
  g_playing = false;  // FUN_0059b8e0 restarts a theme that stopped by itself
  Tick();
  Tick();
  Check(g_playing && g_stream_track == 12 && Current() == 7, "the restart after a stop");
  g_playing = false;
  Current() = -1;
  Event(3);
  Tick();
  Check(g_playing && g_stream_track == 12 && Current() == 3, "an event after silence starts it");

  // a scene: FUN_0059bd70 has kept the number and the place; its own music plays; FUN_0059be60 goes back
  StopMusic(g_music);
  g_sub = 4;
  At<int>(g_music, 0x24) = 8;
  Tick();
  Check(g_stream_track == 8, "music of a scene plays as itself");
  StopMusic(g_music);
  At<int>(g_music, 0x40) = 3;
  At<float>(g_music, 0x50) = 61.5f;
  At<uint8_t>(g_music, 0x4C) = 1;
  Check(Kept(0x59BE60, 0, reinterpret_cast<uint32_t>(g_music)), "registers of the return");
  g_sub = 0;
  Tick();
  Check(g_stream_track == 12 && Current() == 3 && g_start_mode == 0x8300 && g_start_position == 61.5f,
        "after the scene the chosen track goes on where it was");

  // scenes around Lu Bu: back to his theme at the same place; his theme and its end asked for just before a scene
  Event(11);
  Tick();
  g_sub = 4;
  StopMusic(g_music);
  At<int>(g_music, 0x40) = 11;
  At<float>(g_music, 0x50) = 20.5f;
  At<uint8_t>(g_music, 0x4C) = 1;
  Kept(0x59BE60, 0, reinterpret_cast<uint32_t>(g_music));
  g_sub = 0;
  Tick();
  Check(g_stream_track == 11 && Current() == 11 && g_start_position == 20.5f, "after a scene Lu Bu's theme goes on where it was");
  Event(1);
  g_sub = 4;
  Tick();
  Check(g_stream_track == 12 && Current() == 1, "he leaves, a scene begins before the stream has started: the chosen track");
  g_sub = 0;
  Event(11);
  g_sub = 4;
  Tick();
  Check(g_stream_track == 11, "he comes, a scene begins before the stream has started: his theme");
  g_sub = 0;
  Event(3);
  Tick();
  Check(g_stream_track == 12 && Current() == 3, "and the chosen track after it");

  // the challenge's restart on the spot: the parked track again, without a loading screen
  At<uint32_t>(g_battle_flags, 0) = 0x10000;
  Event(6);
  Check(parked == 6, "before a restart the track is put aside");
  reinterpret_cast<void(__stdcall*)(void*)>(0x433390)(g_units_block + 0x6BA78);
  At<uint32_t>(g_battle_flags, 0) = 0;
  Tick();
  Check(g_stream_track == 12 && Current() == 6, "a restart keeps the choice");
  g_sub = -1;  // the gallery is another scene
  StopMusic(g_music);
  At<int>(g_music, 0x24) = 6;
  Tick();
  Check(g_stream_track == 6, "outside a battle nothing is exchanged");

  // Lu Bu's theme chosen by the player: his entry and his leaving change nothing that can be heard
  g_wanted[1] = 11;
  Open(1);
  Event(1);
  g_disk_done = true;
  Frame();
  Frame({kEnter});
  Begin();
  starts = g_starts;
  stopped = g_stops;
  Check(g_stream_track == 11 && Current() == 1, "Lu Bu's theme as the choice");
  Event(11);
  Tick();
  Check(Current() == 11, "Lu Bu comes");
  Event(1);
  Tick();
  Check(g_starts == starts && g_stops == stopped && g_playing && Current() == 1, "and goes: his theme plays on");
  // battle 5 begins with Lu Bu's theme, battle 48 with Commander: that is their own music
  for (const auto& [battle, own] : {std::pair{5, 11}, std::pair{48, 21}}) {
    g_wanted[battle] = 12;
    for (const bool resumed : {false, true}) {
      Open(battle);
      if (resumed) parked = own;  // an interim save brings the track, event 0 has run before
      else Event(own);
      g_disk_done = true;
      Frame();
      Frame({kEnter});
      Begin();
      Check(g_stream_track == 12 && Current() == own, "the own music of battles 5 and 48 is replaced, although it is a special theme");
    }
  }
  // an interim save made while Lu Bu's theme had cut in
  g_wanted[4] = 12;
  Open(4);
  parked = 11;
  g_disk_done = true;
  Frame();
  Frame({kEnter});
  Begin();
  Check(g_stream_track == 11, "resumed while Lu Bu is there: his theme");
  Event(12);
  Tick();
  Check(g_stream_track == 12, "until the battle goes on");
  g_wanted[4] = kOwn;

  // --- one choice is for one battle
  g_wanted.clear();
  Open(3);
  Frame({kTab});
  for (int i = 0; i < 100 && g_row != Find(12); ++i) Frame({kKeyDown});
  Frame({kEnter});
  Check(g_choice == 12, "taken");
  Frame({kTab});
  Check(g_row == Find(12), "the list opens at it");
  Frame({kKeyDown});
  Frame({kEsc});
  Check(!g_open && g_choice == 12 && ScreenState() == 1, "cancel changes nothing");
  Open(3);
  Frame({kTab});
  Check(g_row == 0 && g_choice == kOwn, "the same battle again: the list opens at the stage's own music");
  Frame({kEsc});
  Check(At<uint32_t>(g_bar, 0x1B20) == 0x0B, "while the game loads, no prompt is left behind");
  Event(6);
  Frame({kTab, kEnter});
  g_disk_done = true;
  Frame();
  Check(g_open && ScreenState() == 1, "Tab and confirm together open the list");
  for (int i = 0; i < 100 && g_row != 1; ++i) Frame({kKeyUp});
  Frame({kEnter});
  Check(g_choice == kRandom, "random");
  Frame({kEnter});
  Begin();
  const int random = g_active;
  Check(IsTheme(random) && g_stream_track == random && Current() == 6, "random is a battle theme");
  Event(1);
  Tick();
  Check(g_active == random && g_stream_track == random, "one for the whole battle");
  bool seen[64] = {};
  int different = 0;
  for (int i = 0; i < 400; ++i) {
    const int t = PickRandom(kRandom);
    if (!IsTheme(t)) different = -1000;
    else if (!seen[t]) seen[t] = true, ++different;
    Sleep(0);
  }
  Check(different > 12, "random gives many different themes");
  Open(3);
  Check(g_choice == kOwn && g_active == kOwn, "random is for one battle too");

  // --- the tracks of Warriors Orochi 3: a second music file, which may be missing, damaged, there, and gone again
  {
    SetCurrentDirectoryW(dw6::config::GameDir().c_str());
    CreateDirectoryW((dw6::config::GameDir() + L"mods").c_str(), nullptr);
    CreateDirectoryW((dw6::config::GameDir() + L"mods\\bgm").c_str(), nullptr);
    TakeAway();
    *reinterpret_cast<void**>(0x75A070) = &g_sound_system;
    const std::vector<std::string> plain = Names();
    g_log.clear();
    Load();
    Check(Names() == plain && g_log.empty() && g_orochi.empty(), "without the file: the list as ever, and not a word");
    const std::vector<uint8_t> whole_pack = Pack();
    const auto refused = [&](const char* what, const std::vector<uint8_t>& d) {
      Put(d);
      g_log.clear();
      Load();
      Check(Names() == plain && g_log.find("left out") != std::string::npos, what);
    };
    refused("an empty file", {});
    refused("half a file", {whole_pack.begin(), whole_pack.begin() + whole_pack.size() / 2});
    refused("one byte short", {whole_pack.begin(), whole_pack.end() - 1});
    refused("the header alone", {whole_pack.begin(), whole_pack.begin() + kSongsAt});
    for (const uint32_t at : {0u, 8u, 0x0Cu, 0x14u, 0x18u, 0x18u + 4 * 7, 0x18u + 4 * kSongs, 0x18u + 4 * kSongs + 4,
                              0x18u + 4 * kSongs + 8 + 64 * 3 + 6, kSongsAt, kSongsAt + 5 * kSongSize + 4, kSongsAt + 19 * kSongSize}) {
      std::vector<uint8_t> d = whole_pack;
      d[at] ^= 0x81;
      refused("a damaged byte", d);
    }

    Put(whole_pack);
    g_log.clear();
    Load();
    Check(g_log.empty() && g_orochi.size() == kSongs && g_list.size() == plain.size() + 3 + kSongs, "the file: its tracks, a random one, two headings");
    const int count = static_cast<int>(g_list.size()), dw6_first = 2, wo3_first = static_cast<int>(plain.size()) + 2;
    Check(g_list[0].track == kOwn && IsHeading(1) && g_list[dw6_first].track == kRandom && IsHeading(wo3_first - 1) &&
              g_list[wo3_first].track == kRandomOrochi && g_list[wo3_first + 1].track == 1016 && Find(1035) == count - 1,
          "one heading for each game");
    for (size_t i = 2; i < plain.size(); ++i) Check(plain[i] == g_list[i + 1].name, "the game's own tracks as before");
    {
      // in the order of the alphabet, whatever the file has and however it is written; the PS2 songs only without the PS2 music
      std::vector<uint8_t> d = whole_pack;
      uint8_t* const records = &d[0x18 + 4 * kSongs + 8];
      const std::pair<int, const char*> changed[] = {{0, "beta"}, {1, "ALPHA"}, {2, "Gamma"}};
      for (const auto& [i, title] : changed) std::snprintf(reinterpret_cast<char*>(records + 64 * i + 4), 60, "%s", title);
      At<uint16_t>(records, 64 * 3) = 55, At<uint16_t>(records, 64 * 4) = 56, At<uint16_t>(records, 64 * 5) = 97;
      Put(d);
      Load();
      BuildList(true);
      const int at = Find(kRandomOrochi) + 1;
      Check(!std::strcmp(g_list[at].name, "ALPHA") && g_list[at].track == 1017 && !std::strcmp(g_list[at + 1].name, "beta") &&
                g_list[at + 1].track == 1016 && !std::strcmp(g_list[at + 2].name, "Gamma"), "in the order of the alphabet");
      Check(static_cast<int>(g_list.size()) == at + static_cast<int>(kSongs) - 3 && Find(1055) < 0 && Find(1056) < 0 && Find(1097) < 0, "with the PS2 music: its songs once");
      for (int i = 0; i < 400; ++i) {
        const int got = PickRandom(kRandomOrochi);
        Check(Find(got) >= 0, "random: only what the list has");
      }
      BuildList(false);
      Check(Find(1055) > 0 && Find(1056) > 0 && Find(1097) > 0, "without it: from this file");
      Put(whole_pack);
      Load();
    }

    // every way through the list
    Open(3);
    Frame({kTab});
    Check(g_row == 0 && PageFits(), "it opens");
    int visited = 0;
    do {
      Frame({kKeyDown});
      ++visited;
      Check(!IsHeading(g_row) && PageFits() && g_row >= g_top && g_row < g_top + kRows, "down: no heading, and every page fits");
      if (IsHeading(g_row - 1)) Check(g_top < g_row, "a heading is seen with its first entry");
    } while (g_row != 0 && visited < 200);
    Check(visited == count - 2, "all entries, and round");
    do {
      Frame({kKeyUp});
      --visited;
      Check(!IsHeading(g_row) && (!IsHeading(g_row - 1) || g_top < g_row), "up: no heading");
    } while (g_row != 0 && visited > -200);
    Check(visited == 0, "all entries back");
    for (int from = 0; from < count; ++from) {
      if (IsHeading(from)) continue;
      for (const uint32_t key : {kKeyLeft, kKeyRight, kDelete, kPageDown}) {
        Choose(from);
        Frame({key});
        const bool on = key == kKeyRight || key == kPageDown;
        Check(!IsHeading(g_row) && g_row >= g_top && g_row < g_top + kRows && (on ? g_row >= from : g_row <= from), "a page or a jump: no heading");
        if (key == kPageDown) Check(g_row == (from < dw6_first ? dw6_first : from < wo3_first ? wo3_first : count - 1), "R1: the next game");
        if (key == kDelete)
          Check(g_row == (from > wo3_first ? wo3_first : from == wo3_first || from > dw6_first ? dw6_first : 0), "L1: back to the first of a game");
      }
    }
    Choose(dw6_first);
    Frame({kPageDown});
    Check(g_row == wo3_first && g_top == wo3_first - 1, "the heading of the next game is on top");
    const Part part = PartOf(wo3_first + 3);
    Check(part.first == wo3_first && part.last == count - 1 && !std::strcmp(part.name, "Warriors Orochi 3") && !PartOf(0).name, "the count of one game");

    // the preview
    g_disk_done = true;
    Frame();
    std::memset(g_options, 0, sizeof g_options);
    Choose(Find(1021));
    Sleep(kPreviewAfter + 50);
    Frame();
    Frame();
    void* const orochi_file = g_orochi_set + 0x10;
    Check(g_playing && g_stream_file == orochi_file && g_stream_offset == kSongsAt + 5 * kSongSize, "the preview comes from the second file");
    Check(!Unlocked(0) && !Unlocked(5), "and opens nothing in the gallery");
    Check(At<void*>(g_orochi_set, 0) == reinterpret_cast<void*>(0x6F4EEC) && At<uint32_t*>(g_orochi_set, 0xC) == g_orochi_header.data() &&
              g_orochi_header[2] == 0x18 + 4 * kSongs && g_orochi_header.size() == 6 + kSongs,
          "the game's own kind of object, with the length of the header where the game puts it");
    char magic[4] = {};
    DWORD got = 0;
    SetFilePointer(At<HANDLE>(orochi_file, 0x18), g_stream_offset, nullptr, FILE_BEGIN);
    ReadFile(At<HANDLE>(orochi_file, 0x18), magic, 4, &got, nullptr);
    Check(got == 4 && !std::memcmp(magic, "KOVS", 4), "the game's own code has opened the file");
    Frame({kKeyDown});
    Check(!g_playing && g_preview_orochi < 0, "another entry ends it");
    Choose(Find(12));
    Sleep(kPreviewAfter + 50);
    Frame();
    Frame();
    Check(g_playing && g_stream_file == g_set + 4 && g_stream_track == 12, "a preview of the game's own track after it");
    Choose(wo3_first + 6);
    Frame({kEnter});
    Check(g_choice == 1021 && Inside(230, 555, 1050, 620), "taken by its number in Orochi 3");

    // in the battle
    g_wanted[3] = 1021;
    Fight(3, 5);
    Check(g_playing && g_stream_file == orochi_file && g_stream_offset == kSongsAt + 5 * kSongSize, "it plays in the battle");
    Check(Current() == 5 && At<int>(g_music, 0x54) == 5 && Unlocked(5), "the game knows the stage's own track");
    int began = g_starts;
    Event(16);
    Tick();
    Check(g_starts == began && Current() == 16, "it goes on when the battle asks for another theme");
    for (const int other : {11, 19, 20, 21, 22}) {
      Event(other);
      Tick();
      Check(g_stream_file == g_set + 4 && g_stream_track == other, "special themes and victory cut in from the game's own file");
      Event(16);
      Tick();
      Check(g_stream_file == orochi_file && Current() == 16, "then the track of Orochi 3 again");
    }
    g_playing = false;
    Tick();
    Tick();
    Check(g_playing && g_stream_file == orochi_file && Current() == 16, "the restart after a stop");
    g_sub = 4;
    StopMusic(g_music);
    At<int>(g_music, 0x40) = 3;
    At<float>(g_music, 0x50) = 61.5f;
    At<uint8_t>(g_music, 0x4C) = 1;
    Kept(0x59BE60, 0, reinterpret_cast<uint32_t>(g_music));
    g_sub = 0;
    Tick();
    Check(g_stream_file == orochi_file && g_start_position == 61.5f, "after a scene it goes on where it was");
    Check(At<int>(g_orochi_set, 4) >= 1 && g_set[1] >= 999, "neither file is taken down");

    // at random
    g_wanted[6] = kRandomOrochi;
    g_wanted[7] = kRandom;
    g_wanted[8] = 12;
    std::vector<int> picked;
    for (int i = 0; i < 400; ++i) {
      const int t = PickRandom(kRandomOrochi), own = PickRandom(kRandom);
      Check(t >= 1016 && t < 1028 && IsTheme(own), "random stays in its game and takes battle themes only");
      if (std::find(picked.begin(), picked.end(), t) == picked.end()) picked.push_back(t);
      Sleep(0);
    }
    Check(picked.size() > 6, "random gives different tracks");
    Fight(6, 2);
    Check(g_active >= 1016 && g_stream_file == orochi_file && Current() == 2, "a random one plays");

    // the file is gone, damaged, or cannot be opened: the game's own music, and every other choice as it was
    const auto fallen_back = [&](const char* what) {
      g_wanted.erase(3), g_wanted.erase(6);
      Fight(3, 5);
      Check(Find(1021) < 0 && Find(kRandomOrochi) < 0 && g_stream_file == g_set + 4 && g_stream_track == 5, what);
      Fight(7, 2);
      Check(g_choice == kRandom && g_stream_file == g_set + 4 && IsTheme(g_stream_track), what);
      Fight(8, 2);
      Check(g_choice == 12 && g_stream_file == g_set + 4 && g_stream_track == 12, what);
    };
    TakeAway();
    Load();
    Check(Names() == plain, "the list as without it");
    fallen_back("the file is gone");
    Open(3);
    Frame({kTab});
    Check(g_row == 0 && !PartOf(0).name, "the list opens at the stage's own music");
    for (int i = 0; i < 40; ++i) Frame();
    Picture(prefix, "_without");
    Frame({kEsc});
    Put({whole_pack.begin(), whole_pack.end() - 1});
    Load();
    fallen_back("the file is damaged");
    Put(whole_pack);
    Load();
    g_wanted[3] = 1021;
    Fight(3, 5);
    Check(g_stream_file == orochi_file, "the file is back, and so are its tracks");
    TakeAway();
    g_log.clear();
    began = g_starts;
    Open(3);  // the list has it, but it went away while the game runs
    Frame({kTab});
    Event(5);
    g_disk_done = true;
    Frame();
    Sleep(kPreviewAfter + 50);
    Frame();
    Frame();
    Check(g_starts == began && !g_preview && g_log.find("cannot be opened") != std::string::npos, "it cannot be opened: no preview");
    Frame({kEsc});
    Fight(3, 5);
    Check(g_stream_file == g_set + 4 && g_stream_track == 5, "and the stage's own music in the battle");

    if (real_pack && prefix) {
      TakeAway();
      Check(CreateHardLinkA("mods\\bgm\\orochi3.g1l", real_pack, nullptr), "the real file");
      Load();
      Check(g_orochi.size() > 100, "the real file is whole");
      for (const Extra& e : g_orochi) Check(e.stream < 226 && std::strlen(e.title) > 2, "a title");
      Open(4);
      Frame({kTab});
      Frame({kPageDown});
      Frame({kKeyDown});
      for (int i = 0; i < 40; ++i) Frame();
      Picture(prefix, "_both");
      Frame({kPageDown});
      for (int i = 0; i < 3; ++i) Frame({kKeyDown});
      for (int i = 0; i < 40; ++i) Frame();
      Picture(prefix, "_orochi");
      for (int i = 0; i < static_cast<int>(g_list.size()); ++i) Frame({kKeyDown}), Check(PageFits(), "all of its pages fit");
      Frame({kEnter});
      Picture(prefix, "_line");
      DeleteFileW(PackFile().c_str());
    }
    g_orochi.clear();
    BuildList(true);
    g_wanted.clear();
  }

  // --- names as long as they can be: nothing is lost
  {
    const std::vector<Entry> list = g_list;
    static const char longest[] = "MMMMMMMMMM MMMMMMMMMM MMMMMMMMMM MMMMMMMMMM (2)";
    for (Entry& e : g_list) e.name = longest;
    Open(4);
    Frame({kTab});
    for (int i = 0; i < 40; ++i) Frame();
    Check(PageFits(), "long names get narrower letters");
    Frame({kEsc});
    g_list = list;
  }

  // --- the demo, and the setting switched off in the game
  Open(4);
  Open(3, true);
  Check(!g_shown && g_choice == kOwn, "not in the demo");
  Frame({kTab});
  Check(!g_open, "no list in the demo");
  Frame({kEnter});
  Check(ScreenState() == 2 && g_screen[0x16] == 1, "a button ends the demo as before");
  g_settings.music_menu = 0;
  Open(3);
  Frame({kTab});
  Check(!g_open && !g_shown && Drawn(g_quads) == g_order.size() && Drawn(&g_dim) == g_order.size(), "switched off: nothing is shown");

  std::printf("%s: %d checks, %d failed\n", g_failed ? "FAILED" : "ok", g_checks, g_failed);
  return g_failed != 0;
}
