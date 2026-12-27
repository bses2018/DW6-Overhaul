// Battle music on the loading screen ([Content] music_menu, at start, off live; docs/re/music_menu.md).
//
// The loading screen before a battle already waits for the confirm button once everything is loaded. On that screen a
// line under the loading bar names the music, and Tab (the north button of a pad) opens a list of the game's tracks.
//
// The game is never told of the choice. Its music manager keeps the number of the stage's own track, so the interim
// save, the return from a scene and the restart after a stop work as before. Only where the manager starts a stream
// (0x59B9A9) a battle theme is exchanged for the chosen one. Victory, defeat, menus and scenes ask for other numbers or
// come in other states of the battle and are left alone. So do the themes of somebody who shows up, Lu Bu first of all:
// they cut in until the battle asks for an ordinary theme again. When it changes from one ordinary theme to another,
// FUN_0053dc80 would stop the stream and start it again: while the chosen track plays, only the number is noted.
//
// The tracks of Warriors Orochi 3 are in a music file of their own (tools/bgm/wo3u_bgm.py), if the player has made it. It is
// a second set of streams beside the game's own one: only the call that starts a stream gets to see it. Without the file the
// list has the game's own tracks and nothing says that something is missing.
//
// Four places of the game are changed, and none when the setting is off:
//   0x40C2B5  the loading screen's update: buttons, preview, and the choice for the battle
//   0x5AAD3B  its drawing: our sprites among its own, before the fade
//   0x59B9A9  the music manager starts a stream
//   0x53DC80  event action 70, "play this music"
// All of them run on the game's main thread, as does the loading screen's own text. Loading is on another thread and is
// never held up. The preview waits until loading has ended, because music and data come from the same disk.
#include "game/music_menu.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <iterator>
#include <string>
#include <vector>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/game.h"
#include "game/ps2content.h"

namespace dw6::game {
namespace {

// ---- the game ----------------------------------------------------------------------------------------------------------
constexpr uintptr_t kUpdateCall = 0x0040C2B5, kUpdate = 0x005AAC60;  // eax = the loading screen
constexpr uintptr_t kFlushCall = 0x005AAD3B, kFlush = 0x00553F10;    // edi = the 2D queue
constexpr uintptr_t kPlayCall = 0x0059B9A9, kPlay = 0x0059B5D0;      // eax, ecx, stack: track, parameters
constexpr uintptr_t kEventMusic = 0x0053DC80;                        // eax = {70, track}

constexpr uintptr_t kPressed = 0x0075BEF8, kRepeated = 0x0075BF00;   // buttons of player 1, as the stock screen reads them
// The bits as FUN_00616a50 sets them: bit n is entry n of the game's table of keys (FUN_00611860: Enter, Esc, Tab, the four
// arrows) and, for a pad, what its switch makes of the entries up, down, left, right, ... of the button settings.
constexpr uint32_t kConfirm = 8, kCancel = 4, kOpen = 2, kUp = 0x800, kDown = 0x1000, kLeft = 0x2000, kRight = 0x4000;
constexpr uint32_t kShoulderLeft = 0x20, kShoulderRight = 0x10;  // L1, R1; Delete and PgDn on the keyboard

constexpr uintptr_t kMusic = 0x0075C5A4;    // the music manager
constexpr uint32_t kDriver = 4, kCurrent = 0x0C, kRequested = 0x24, kVolume = 0x28, kFlags = 0x34, kSaved = 0x40, kLast = 0x54;
constexpr uintptr_t kAudio = 0x0075A070;           // the sound system
constexpr uintptr_t kMakeStreamset = 0x00686970;   // ecx = 0x38 bytes, stack: the sound system, the header of the file
constexpr uintptr_t kOpenStreams = 0x00620F90;     // ecx = the file in it, at +0x10; stack: path. 0: open
constexpr uintptr_t kIsPlaying = 0x00621990;  // eax = stream; bit 0
constexpr uintptr_t kStop = 0x0059BC50;       // eax = fade in ms, edi = manager; also drops every request
constexpr uintptr_t kUnlock = 0x0060D760;     // eax = track, esi = the options: opens the track in the gallery
constexpr uintptr_t kOptions = 0x0060E550, kBattle = 0x00528700;
constexpr uintptr_t kUnits = 0x0075C430;      // + 0x6BE2C: the track that starts with the battle
constexpr uint32_t kParked = 0x6BE2C;

constexpr uintptr_t kNames = 0x0074FAD0;      // const char*[40], in the order of the gallery
constexpr uintptr_t kNameTracks = 0x007228DC; // uint8_t[40]: their tracks
constexpr int kNamed = 40;

constexpr uint32_t kScenario = 0, kDemo = 0x14, kLoaded = 0x15, kState = 0x18;  // the loading screen
enum State : uint32_t { kFadeIn, kRunning, kFadeOut, kDone };

constexpr uintptr_t kQueue = 0x0075C52C;
constexpr uint32_t kQueueEnd = 0x2010, kQueueCount = 0x2014, kQueueMax = 0x3FF;
constexpr uintptr_t kText = 0x0075C53C, kLayout = 0x00557E20;
constexpr uintptr_t kPrompts = 0x0075C544, kShowPrompt = 0x00559AF0;
constexpr uint32_t kPromptState = 0x1B20, kPromptHidden = 0x0B, kPromptList = 4;  // 4: Select, Enter, Back
constexpr uintptr_t kSound = 0x0059D7A0;
enum Sound : uint32_t { kMove = 1, kTake = 2, kBack = 3 };

uint8_t* Object(uintptr_t pointer) { return *reinterpret_cast<uint8_t**>(pointer); }
template <typename T>
T& At(void* p, uint32_t offset) {
  return *reinterpret_cast<T*>(static_cast<uint8_t*>(p) + offset);
}

__declspec(naked) int __cdecl StockUpdate(void* /*screen*/) {
  __asm {
    mov eax, [esp + 4]
    mov edx, kUpdate
    jmp edx
  }
}
__declspec(naked) uint32_t __cdecl StreamStatus(void* /*stream*/) {
  __asm {
    mov eax, [esp + 4]
    mov edx, kIsPlaying
    jmp edx
  }
}
__declspec(naked) void __cdecl StopMusic(void* /*manager*/) {
  __asm {
    push edi
    mov edi, [esp + 8]
    mov eax, 200
    mov edx, kStop
    call edx
    pop edi
    ret
  }
}
__declspec(naked) void __cdecl UnlockTrack(uint32_t /*track*/) {
  __asm {
    push esi
    mov eax, kOptions
    call eax
    mov esi, eax
    mov eax, [esp + 8]
    mov edx, kUnlock
    call edx
    pop esi
    ret
  }
}
__declspec(naked) uint32_t __cdecl LayOut(const char* /*text*/, void* /*state*/, void* /*sprites*/, uint32_t /*max*/,
                                          uint32_t /*fill*/) {
  __asm {
    mov eax, [esp + 4]
    mov ecx, [esp + 8]
    push dword ptr [esp + 20]
    push dword ptr [esp + 20]
    push dword ptr [esp + 20]
    mov edx, kLayout
    call edx
    ret
  }
}
__declspec(naked) void __cdecl ShowPrompt(uint32_t /*message*/, void* /*bar*/) {
  __asm {
    push esi
    mov eax, [esp + 8]
    mov esi, [esp + 12]
    push 0
    mov edx, kShowPrompt
    call edx
    pop esi
    ret
  }
}
constexpr float kOne = 1;
__declspec(naked) void __cdecl PlaySystemSound(uint32_t /*sound*/) {
  __asm {
    mov eax, [esp + 4]
    xor ecx, ecx
    movss xmm0, kOne
    push ecx
    push ecx
    push ecx
    mov edx, kSound
    call edx
    add esp, 12
    ret
  }
}

bool IsPlaying(uint8_t* music) {
  uint8_t* driver = At<uint8_t*>(music, kDriver);
  return driver && StreamStatus(At<void*>(driver, 0x0C)) & 1;
}

// ---- the list ----------------------------------------------------------------------------------------------------------
constexpr int kOwn = -1, kRandom = -2, kRandomOrochi = -3, kHeading = -4;
constexpr int kOrochi = 1000;  // + number of the stream in Warriors Orochi 3
constexpr int kThemes = 22, kPs2First = 40, kPs2Count = 3;
constexpr const char* kPs2Names[kPs2Count] = {"Tong Gate (PS2)", "Ru Xu Kou (PS2)", "Jie Ting (PS2)"};

bool IsTheme(int track) { return (track >= 0 && track < kThemes) || (track >= kPs2First && track < kPs2First + kPs2Count); }
// Themes of somebody who shows up, or of a place, not of how the battle goes: Lu Bu, Rival, Influence, Commander. The scripts
// of the 63 battles are listed in docs/re/music_menu.md, section 2.1.
bool IsSpecial(int track) { return track == 11 || (track >= 19 && track <= 21); }
// Battles that begin with such a theme: there it is the stage's own music.
bool BeginsWith(uint32_t scenario, int track) { return (scenario == 5 && track == 11) || (scenario == 48 && track == 21); }
// Tracks of Warriors Orochi 3 that are the music of the three PS2 battles above (the same recordings, compared): Tong Gate,
// Jie Ting, Ru Xu Kou. They are only listed when the PS2 ones are not there.
bool IsPs2Song(int stream) { return stream == 55 || stream == 56 || stream == 97; }

// mods\\bgm\\orochi3.g1l: a music file like the stock one with a block for this menu behind the offsets of the streams.
constexpr char kOrochiPath[] = ".\\mods\\bgm\\orochi3.g1l";  // as the game names its own
struct Extra {
  uint16_t stream, fit;  // fit: for a random battle
  char title[60];
};
static_assert(sizeof(Extra) == 64);
std::vector<Extra> g_orochi;
std::vector<uint32_t> g_orochi_header;  // what the game keeps of a music file: 0x18 bytes and the offsets

// Null, or what is wrong with it. wo3u_bgm.py makes the same checks before it gives the file its name.
const char* ReadOrochi(FILE* f) {
  uint32_t head[6];
  if (fread(head, 1, sizeof head, f) != sizeof head || std::memcmp(head, "_L1G0000", 8) != 0) return "not a music file";
  const uint32_t count = head[5], size = head[3];
  if (_fseeki64(f, 0, SEEK_END) != 0 || _ftelli64(f) != static_cast<long long>(head[2])) return "not complete";
  if (count == 0 || count > 1000 || size != 0x18 + 4 * count + 8 + 64 * count || size >= head[2]) return "a damaged header";
  std::vector<uint32_t> offsets(count + 1);
  char mark[8];
  g_orochi.resize(count);
  if (_fseeki64(f, sizeof head, SEEK_SET) != 0 || fread(offsets.data(), 4, count, f) != count || fread(mark, 1, 8, f) != 8 ||
      std::memcmp(mark, "WO3U\1\0\0", 8) != 0 || fread(g_orochi.data(), 64, count, f) != count)
    return "no titles";
  offsets[count] = head[2];
  for (uint32_t i = 0; i < count; ++i) {
    const Extra& e = g_orochi[i];
    const size_t length = strnlen(e.title, sizeof e.title);
    if (length == 0 || length > 47 || !std::all_of(e.title, e.title + length, [](char c) { return c >= ' ' && c <= '~'; }))
      return "a damaged title";
    uint32_t stream[2];
    if (offsets[i] < size || offsets[i] >= head[2] || _fseeki64(f, offsets[i], SEEK_SET) != 0 || fread(stream, 1, 8, f) != 8 ||
        std::memcmp(stream, "KOVS", 4) != 0 || offsets[i] + 0x20ull + stream[1] != offsets[i + 1])
      return "a damaged track";
  }
  g_orochi_header.assign(head, head + 6);
  g_orochi_header[2] = 0x18 + 4 * count;  // the exe puts the length of the header there (0x59B7EF)
  g_orochi_header.insert(g_orochi_header.end(), offsets.begin(), offsets.end() - 1);
  return nullptr;
}

void LoadOrochi() {
  g_orochi.clear();
  FILE* f = _wfopen((config::GameDir() + L"mods\\bgm\\orochi3.g1l").c_str(), L"rb");
  if (!f) return;
  const char* wrong = ReadOrochi(f);
  fclose(f);
  if (!wrong) return;
  g_orochi.clear();
  LOG("music: mods\\bgm\\orochi3.g1l is left out: %s", wrong);
}

struct Entry {
  int track;  // or kOwn, kRandom, kRandomOrochi, kHeading
  const char* name;
};
std::vector<Entry> g_list;

void BuildList(bool pack) {
  const bool more = !g_orochi.empty();  // only then the list says which game a track is from
  g_list = {{kOwn, "The stage's own music"}};
  if (more) g_list.push_back({kHeading, "Dynasty Warriors 6"});
  g_list.push_back({kRandom, more ? "Random (Dynasty Warriors 6)" : "Random"});
  const auto* names = reinterpret_cast<const char* const*>(kNames);
  const auto* tracks = reinterpret_cast<const uint8_t*>(kNameTracks);
  // Only the music of battles. The rest (22-39) belongs to menus, scenes and results and fits no battle (the author's choice).
  // The table goes from the row of the gallery to the track, and the names are in the order of the tracks (0x5C9698).
  for (int i = 0; i < kNamed; ++i)
    if (IsTheme(tracks[i]) && tracks[i] < kNamed) g_list.push_back({tracks[i], names[tracks[i]]});
  for (int i = 0; pack && i < kPs2Count; ++i) g_list.push_back({kPs2First + i, kPs2Names[i]});
  if (!more) return;
  g_list.push_back({kHeading, "Warriors Orochi 3"});
  g_list.push_back({kRandomOrochi, "Random (Warriors Orochi 3)"});
  const size_t first = g_list.size();
  for (const Extra& e : g_orochi)
    if (!pack || !IsPs2Song(e.stream)) g_list.push_back({kOrochi + e.stream, e.title});
  std::stable_sort(g_list.begin() + first, g_list.end(), [](const Entry& a, const Entry& b) { return _stricmp(a.name, b.name) < 0; });
}
bool IsHeading(int row) { return row >= 0 && row < static_cast<int>(g_list.size()) && g_list[row].track == kHeading; }

// The place of a track in the second music file, or -1.
int InOrochi(int track) {
  for (size_t i = 0; track >= kOrochi && i < g_orochi.size(); ++i)
    if (kOrochi + g_orochi[i].stream == track) return static_cast<int>(i);
  return -1;
}

// The second music file as the game sees one (ksg2::CSoundStreamset). Its 0x38 bytes are ours, and so is the header: nothing
// comes from the memory of the sound system. The count of users never falls to 0, so the game never takes it down either.
alignas(8) uint8_t g_orochi_set[0x38];
enum { kNotYet, kReady, kFailed } g_orochi_state = kNotYet;
void* OrochiStreams() {
  uint8_t* set = g_orochi_set;
  if (g_orochi_state == kNotYet && Object(kAudio)) {
    reinterpret_cast<void*(__thiscall*)(void*, void*, const void*)>(kMakeStreamset)(set, Object(kAudio), g_orochi_header.data());
    At<int>(set, 4) = 1;
    const int error = reinterpret_cast<int(__thiscall*)(void*, const char*)>(kOpenStreams)(set + 0x10, kOrochiPath);
    g_orochi_state = error ? kFailed : kReady;
    if (error) LOG("music: mods\\bgm\\orochi3.g1l cannot be opened: the stage's own music instead");
  }
  return g_orochi_state == kReady ? set : nullptr;
}

int Find(int track) {
  for (size_t i = 0; i < g_list.size(); ++i)
    if (g_list[i].track == track) return static_cast<int>(i);
  return -1;
}

// ---- the choice --------------------------------------------------------------------------------------------------------
int g_choice = kOwn;      // of the battle that is being loaded: a track, kOwn or kRandom
int g_active = kOwn;      // of the battle that runs: a track or kOwn
int g_start = -1;         // the track that event 0 of the battle asked for
int g_cut_in = -1;        // a special theme that the battle has asked for and that has not given way yet
int g_asked = -1;         // the theme that the script of the battle has asked for and that has not started yet
int g_sounding = -1;      // the stream that was started last
uint32_t g_scenario = 0;

int PickRandom(int choice) {
  std::vector<int> themes;
  for (const Entry& e : g_list)
    if (choice == kRandom && IsTheme(e.track)) themes.push_back(e.track);
  for (const Extra& e : g_orochi)
    if (choice == kRandomOrochi && e.fit && Find(kOrochi + e.stream) >= 0) themes.push_back(kOrochi + e.stream);
  if (themes.empty()) return kOwn;
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  return themes[(static_cast<uint64_t>(t.QuadPart) * 0x9E3779B97F4A7C15ull >> 33) % themes.size()];
}

// ---- the preview -------------------------------------------------------------------------------------------------------
constexpr DWORD kPreviewAfter = 400;  // ms on one entry
bool g_preview = false;               // we have asked for a track
int g_preview_orochi = -1;            // it is this one of the second music file
bool g_heard = false;                 // this entry has had its preview
DWORD g_since = 0;

void EndPreview() {
  if (g_preview)
    if (uint8_t* music = Object(kMusic)) StopMusic(music);
  g_preview = false;
  g_preview_orochi = -1;
}

void Preview(int track) {
  uint8_t* music = Object(kMusic);
  if (track == kOwn) {
    const uint8_t* units = Object(kUnits);
    track = units ? *reinterpret_cast<const int*>(units + kParked) : -1;
    if (Find(track) < 0) return;
  }
  if (!music || track < 0 || (track >= kOrochi && !OrochiStreams())) return;
  // As FUN_00433390 asks for the music of a battle, without opening the track in the gallery.
  StopMusic(music);
  g_preview_orochi = track >= kOrochi ? track : -1;
  At<int>(music, kRequested) = track >= kOrochi ? 0 : track;  // the manager only knows its own; Exchange puts it right
  At<float>(music, kVolume) = *reinterpret_cast<const float*>(0x00724860);
  At<uint8_t>(music, kFlags) = 1;  // in a loop
  g_preview = true;
}

// ---- the picture -------------------------------------------------------------------------------------------------------
// The open list is the stock preparation menu (FUN_0054ff10 draws its heading, FUN_00551f80 its rows): the same pieces of
// the same textures at the same places. All of them are in ui/station_e, which is always there; the loading bar and the
// buttons at the bottom come from it too. Nothing is loaded and nothing is taken from the game's memory.
struct Sprite {  // FUN_005f5be0; drawn by FUN_00566630
  uint32_t vtable;
  uint32_t flags;  // byte 0, bit 7: hidden; byte 1: 0 a texture, 3 a plain colour; bits 16-19: blending; bits 20-23: depth
  void* texture;   // test (0 always, 1 less, 3 less or equal); bits 24-27: 1 a shadow, 2 a dark edge
  float u0, v0, u1, v1;
  uint32_t colour;
  float x0, y0, x1, y1;
  float z;
};
static_assert(sizeof(Sprite) == 0x34);
struct Point {
  float x, y;
};
struct Quad {  // FUN_00566cc0; drawn by FUN_00566d60. Corners: top left, top right, bottom left, bottom right
  uint32_t vtable;
  uint32_t flags;
  void* texture;
  Point uv[4];
  uint32_t colour[4];
  Point at[4];
  float z;
};
static_assert(sizeof(Quad) == 0x60);
constexpr uint32_t kSpriteVtable = 0x00720FA0, kSpriteFlags = 0x00300000, kQuadVtable = 0x00720FAC, kQuadFlags = 0x00300001;
constexpr uint32_t kSolid = 0x00000300, kDepthOnly = 0x00060000, kAdd = 0x00010000;

// ui/station_e: the loader's object, its textures and the ones used here with their sizes.
constexpr uintptr_t kStation = 0x0075C588;
enum Texture { kLight = 10, kIcons = 26, kPieces = 28 };

// The screen is 1280 x 720. The loading bar is at 240-1040, 512-544; the prompts begin at 630.
constexpr int kRows = 8;
constexpr float kRow0 = 170, kRowHeight = 40, kRowX0 = 64, kRowX1 = 500, kRowEnd = 590, kLabelX = 128, kLabelWidth = 350;
constexpr float kBehind = 0.1f;                      // the depth of the rows: the bow at 0 hides what is left of it
constexpr float kBow[kRows] = {112, 97, 86, 78.5f, 74, 72.4f, 73.3f, 76.5f};  // its x at the middle of each row
constexpr float kSlant = 0.2f;
constexpr int kFadeFrames = 10;
constexpr uint32_t kWhite = 0xFFFFFF, kMarked = 0xC03800;  // as the game's own list
constexpr uint32_t kGold = 0xF0D890;
constexpr uint32_t kScreenArt = 0x20;  // the art of the battle twice; the second one, drawn in another mode, fades as the loading goes on
constexpr uint32_t kScreenBar = 0x7AD4, kPromptBar = 0x1B24;  // the first prims of the loading bar and of the prompts

Sprite g_back[2], g_dim, g_mask[3], g_letters[96];
Quad g_quads[1500];  // eight names of 47 letters, twice each, and the marked one ten times: about 1250
uint32_t g_quad_count = 0;
bool g_shown = false, g_open = false;
int g_row = 0, g_top = 0;
int g_age = 0;  // frames since the list was opened

void* StationTexture(int index) {
  uint8_t** packs = *reinterpret_cast<uint8_t***>(kStation);
  void** textures = packs && packs[0] ? At<void**>(packs[0], 0x10) : nullptr;
  return textures ? textures[index] : nullptr;
}

// A piece of a texture, given in its pixels.
struct Piece {
  Texture texture;
  float x0, y0, x1, y1;
};
constexpr Point SizeOf(Texture t) { return t == kPieces ? Point{1024, 2048} : t == kIcons ? Point{1024, 1024} : Point{8, 32}; }

Quad* Add(const Piece& p, float x0, float y0, float x1, float y1, float z, uint32_t left, uint32_t right, uint32_t flags = 0) {
  if (g_quad_count >= std::size(g_quads)) return nullptr;
  const Point size = SizeOf(p.texture);
  const float u0 = p.x0 / size.x, v0 = p.y0 / size.y, u1 = p.x1 / size.x, v1 = p.y1 / size.y;
  Quad& q = g_quads[g_quad_count++];
  q = {kQuadVtable, kQuadFlags | flags, StationTexture(p.texture), {{u0, v0}, {u1, v0}, {u0, v1}, {u1, v1}},
       {left, right, left, right}, {{x0, y0}, {x1, y0}, {x0, y1}, {x1, y1}}, z};
  return &q;
}
constexpr uint32_t Alpha(uint32_t rgb, int alpha) { return static_cast<uint32_t>(alpha) << 24 | (rgb & 0xFFFFFF); }

// The game's own letters. slant: like the labels of its menus. edge: the marked entry is red with a light edge.
void Text(const char* text, float x, float y, float size, float width, uint32_t rgb, float z, bool slant, bool edge = false,
          uint32_t align = 0) {
  uint8_t* state = Object(kText);
  if (!state) return;
  uint8_t kept[0x48];  // the game's own settings
  std::memcpy(kept, state + 0x2C, sizeof kept);
  for (Sprite& s : g_letters) s = {kSpriteVtable, kSpriteFlags, nullptr, 0, 0, 1, 1, 0xFFFFFFFF, 0, 0, 0, 0, 0};
  At<float>(state, 0x34) = x;
  At<float>(state, 0x38) = y;
  At<float>(state, 0x3C) = size;
  At<float>(state, 0x40) = size * 4 / 3;
  At<float>(state, 0x50) = 4;
  At<float>(state, 0x54) = 1280;   // no second line
  At<float>(state, 0x58) = 0;
  At<float>(state, 0x5C) = width;  // a longer text gets narrower letters
  At<uint32_t>(state, 0x60) = At<uint32_t>(state, 0x64) = 7;
  At<uint32_t>(state, 0x68) = 2;   // with a dark edge
  At<uint32_t>(state, 0x6C) = align;
  const uint32_t count = LayOut(text, state, g_letters, static_cast<uint32_t>(std::size(g_letters)), 0);
  std::memcpy(state + 0x2C, kept, sizeof kept);

  const float foot = y + size * 4 / 3;
  const auto put = [&](uint32_t colour, uint32_t flags, float dx, float dy) {
    for (uint32_t i = 0; i < count && g_quad_count < std::size(g_quads); ++i) {
      const Sprite& s = g_letters[i];
      const float top = slant ? (foot - s.y0) * kSlant : 0, bottom = slant ? (foot - s.y1) * kSlant : 0;
      // A picture of a button keeps its colours; letters come in the one asked for.
      const uint32_t c = s.texture != At<void*>(state, 8) ? 0xFFFFFFFF : Alpha(colour, 255);
      g_quads[g_quad_count++] = {kQuadVtable, (s.flags & ~0x0F00007Fu) | 1 | flags, s.texture,
                                 {{s.u0, s.v0}, {s.u1, s.v0}, {s.u0, s.v1}, {s.u1, s.v1}}, {c, c, c, c},
                                 {{s.x0 + top + dx, s.y0 + dy}, {s.x1 + top + dx, s.y0 + dy},
                                  {s.x0 + bottom + dx, s.y1 + dy}, {s.x1 + bottom + dx, s.y1 + dy}}, z};
    }
  };
  constexpr float bold = 0.4f;  // the labels of the stock menus have thicker strokes than the font of its texts
  if (edge) {
    constexpr float d = 1.4f;
    constexpr Point around[] = {{-d, -d}, {0, -d}, {d, -d}, {-d, 0}, {d, 0}, {-d, d}, {0, d}, {d, d}};
    for (const Point& o : around) put(kWhite, 0, o.x, o.y);
    put(rgb, 0, -bold, 0);
    put(rgb, 0, bold, 0);
  } else {
    put(rgb, 0x02000000, 0, 0);
    if (slant) put(rgb, 0, bold, 0);
  }
}

// The titles of the preparation menu are pictures of whole words, and none of them is ours. These are its letters: BATTLE
// from "Battle Log", U from "Battleground Info" (narrower there, so it is widened), S from "Targets", I and C from
// "Conditions". No title in this texture has an M. It is made of the N of "Weapon" and the right leg of an A. All stand on
// one line and have one height. They are cut along slanted lines, with a soft edge where the sheet's next letter was.
struct Letter {
  float top0, top1, bottom0, bottom1, y0, y1;  // x of the cuts at the top and at the bottom, y
  float line, wide, high;                      // y of the line it stands on, scale
  float soft0, soft1;
  float x;  // where it goes, from the start of the title
};
constexpr float kTitleLine = 44;
constexpr Letter kTitle[] = {{282, 545, 282, 545, 384, 440, 428, 1, 1, 0, 0, -2},
                             {351, 362, 349, 362, 421.5f, 428, 428, 1, 3, 3, 0, 288},             // M: the light inside it, from the A
                             {511, 527, 507.5f, 526, 449, 499, 490, 0.86f, 1.04f, 3, 0, 262},     // M: loop and foot
                             {527, 559, 526, 547, 449, 491.3f, 490, 0.86f, 1.04f, 0, 2, 277.9f},  // M: down and up again
                             {508, 526, 508, 526, 428.3f, 439, 428.3f, 1.25f, 1, 3, 3, 281.6f},   // M: the light edge below it
                             {362.5f, 379, 361.5f, 380, 386, 438, 428, 1, 1, 2, 2, 297},          // M: the right leg
                             {539.5f, 576, 539.5f, 572, 327, 373, 366, 1.42f, 1.15f, 3, 3, 320},
                             {549, 584, 527, 584, 193, 247, 237, 1, 1, 4, 0, 356},
                             {467.5f, 492, 457.5f, 486, 130, 180, 171.5f, 1, 1, 2, 2, 396},
                             {281, 336, 281, 328, 130, 182, 172.5f, 1, 1, 0, 3, 421}};

void Title(float x, float y) {
  for (const Letter& l : kTitle) {
    const float left = std::min(l.top0, l.bottom0);
    const auto part = [&](float t0, float b0, float t1, float b1, uint32_t c0, uint32_t c1) {
      Quad* q = Add({kPieces, 0, 0, 0, 0}, 0, 0, 0, 0, 0, c0, c1);
      if (!q) return;
      const Point from[4] = {{t0, l.y0}, {t1, l.y0}, {b0, l.y1}, {b1, l.y1}};
      for (int i = 0; i < 4; ++i) {
        q->uv[i] = {from[i].x / 1024, from[i].y / 2048};
        q->at[i] = {x + l.x + (from[i].x - left) * l.wide, y + kTitleLine + (from[i].y - l.line) * l.high};
      }
    };
    constexpr uint32_t full = 0xFFFFFFFF, none = 0x00FFFFFF;
    if (l.soft0) part(l.top0, l.bottom0, l.top0 + l.soft0, l.bottom0 + l.soft0, none, full);
    part(l.top0 + l.soft0, l.bottom0 + l.soft0, l.top1 - l.soft1, l.bottom1 - l.soft1, full, full);
    if (l.soft1) part(l.top1 - l.soft1, l.bottom1 - l.soft1, l.top1, l.bottom1, full, none);
  }
}

float Wave(int frames) { return 0.5f + 0.5f * std::sin(static_cast<float>(g_age % frames) / static_cast<float>(frames) * 6.2831853f); }

// The entries that stand together under one heading; without headings that is the whole list.
struct Part {
  int first, last;
  const char* name;
};
Part PartOf(int row) {
  int first = row, last = row;
  while (first > 0 && !IsHeading(first - 1)) --first;
  while (last + 1 < static_cast<int>(g_list.size()) && !IsHeading(last + 1)) ++last;
  return {first, last, first > 0 ? g_list[first - 1].name : nullptr};
}

void ComposeList() {
  constexpr uint32_t full = 0xFFFFFFFF, none = 0x00FFFFFF;
  const int count = static_cast<int>(g_list.size());
  const float open = std::min(1.0f, static_cast<float>(g_age + 1) / kFadeFrames);
  g_dim = {kSpriteVtable, kSolid, nullptr, 0, 0, 1, 1, Alpha(0x060A10, static_cast<int>(0xA8 * open)), 0, 0, 1280, 720, 0.9999f};
  g_mask[0] = {kSpriteVtable, kSpriteFlags | kSolid | kDepthOnly, nullptr, 0, 0, 1, 1, 0xFF000000, 0, 105, 1280, 697, 0.9999f};
  // Left of the bow's picture there is nothing to hide the rows when they come out, so that strip is closed as well.
  g_mask[1] = {kSpriteVtable, kSpriteFlags | kSolid | kDepthOnly, nullptr, 0, 0, 1, 1, 0xFF000000, 0, 105, 64, 697, 0};
  g_mask[2] = {kSpriteVtable, kSpriteFlags | kAdd, StationTexture(kPieces), 904 / 1024.f, 592 / 2048.f, 1008 / 1024.f,
               1184 / 2048.f, 0xFF000000, 64, 105, 168, 697, 0};

  for (int i = 0; i < kRows && g_top + i < count; ++i) {
    const Entry& e = g_list[g_top + i];
    const float y = kRow0 + i * kRowHeight;
    const float away = 1 - std::min(1.0f, static_cast<float>(g_age + 1) / static_cast<float>(kFadeFrames + 2 * i));
    const float x = -160 * away * away;  // they come out from behind the bow
    if (e.track == kHeading) {
      Text(e.name, kLabelX - 6 + x, y + 8, 20, kLabelWidth, kGold, kBehind, false);
      Add({kPieces, 736, 1680, 760, 1696}, kRowX0 + x, y + 32, kRowX1 + x, y + 40, kBehind, full, full);
      Add({kPieces, 760, 1680, 766, 1696}, kRowX1 + x, y + 32, kRowEnd + x, y + 40, kBehind, full, none);
      continue;
    }
    constexpr Piece band = {kPieces, 1010, 0, 1014, 52};
    Add(band, kRowX0 + x, y, kRowX1 + x, y + kRowHeight, kBehind, full, full);
    Add(band, kRowX1 + x, y, kRowEnd + x, y + kRowHeight, kBehind, full, none);
    const bool marked = g_top + i == g_row;
    if (marked) {
      const uint32_t light = Alpha(kWhite, 0x80 + static_cast<int>(0x38 * Wave(70)));
      constexpr Piece shine = {kLight, 0, 0, 8, 32};
      Add(shine, kRowX0 + x, y + 4, kRowX1 + x, y + 36, kBehind, light, light);
      Add(shine, kRowX1 + x, y + 4, kRowEnd + x, y + 36, kBehind, light, none);
    }
    Text(e.name, kLabelX + x, y + 4, 24, kLabelWidth, marked ? kMarked : kWhite, kBehind, true, marked);
    if (e.track == g_choice) Add({kPieces, 400, 1952, 472, 1984}, kRowX1 + x, y + 4, kRowX1 + 72 + x, y + 36, kBehind, full, full);
  }
  // The bow in front of them, and the light on it.
  Add({kPieces, 904, 0, 1008, 592}, 64, 105, 168, 697, 0, full, full);
  const float at = kRow0 + (g_row - g_top) * kRowHeight + kRowHeight / 2, bow = kBow[std::clamp(g_row - g_top, 0, kRows - 1)];
  Add({kPieces, 448, 1984, 496, 2032}, bow - 23.4f, at - 24, bow + 24.6f, at + 24, 0, full, full);
  // More above, more below.
  const uint32_t arrow = Alpha(kWhite, 0x90 + static_cast<int>(0x6F * Wave(50)));
  if (g_top > 0) Add({kIcons, 288, 960, 320, 992}, 286, 140, 318, 172, 0, arrow, arrow);
  if (g_top + kRows < count) Add({kIcons, 320, 960, 352, 992}, 286, 486, 318, 518, 0, arrow, arrow);

  // The heading.
  Add({kPieces, 760, 0, 904, 608}, 0, 112, 144, 720, 0, full, full);
  Add({kPieces, 0, 1764, 192, 1940}, 28, 4, 220, 180, 0, full, full);
  Add({kPieces, 512, 1680, 736, 1792}, 0, 96, 224, 208, 0, full, full);
  Add({kPieces, 736, 1680, 760, 1696}, 224, 96, 1088, 112, 0, full, full);
  if (Quad* end = Add({kPieces, 760, 1680, 766, 1696}, 1088, 96, 1280, 112, 0, full, none)) end->at[3].x = 1136;
  Title(78, 46);
  // How far down: in the list, or in the part of it that belongs to one game.
  const Part part = PartOf(g_row);
  char text[32];
  std::snprintf(text, sizeof text, "%d / %d", g_row - part.first + 1, part.last - part.first + 1);
  if (part.name) Text(part.name, 1000, 66, 22, 0, kGold, 0, true, false, 2);
  Text(text, 1190, 66, 22, 0, kWhite, 0, true, false, 2);

  for (uint32_t i = 0; i < g_quad_count; ++i)
    for (uint32_t& c : g_quads[i].colour) c = Alpha(c, static_cast<int>(static_cast<float>(c >> 24) * open));
}

void Compose() {
  g_quad_count = 0;
  if (g_open) return ComposeList();
  char text[128];
  const int at = Find(g_choice);
  std::snprintf(text, sizeof text, "\x1BPC Music: %s%s", g_list[at < 0 ? 0 : at].name, g_choice >= kOrochi ? " (Warriors Orochi 3)" : "");
  Text(text, 240, 562, 22, 620, kWhite, 0, false);
}

// The 2D queue: pairs of pointers, first and behind the last, and a null behind the pairs.
struct Range {
  void *first, *last;
};
void Insert(uint8_t* queue, void* before, void* first, void* last) {
  auto& count = At<uint32_t>(queue, kQueueCount);
  if (first == last || count >= kQueueMax) return;
  auto* list = reinterpret_cast<Range*>(queue + 0x10);
  uint32_t i = 0;
  while (i < count && list[i].first != before) ++i;
  std::memmove(list + i + 1, list + i, (count - i) * sizeof(Range));
  list[i] = {first, last};
  ++count;
  At<Range*>(queue, kQueueEnd) = list + count;
  list[count].first = nullptr;
}

// Before the stock code draws what it has collected: page, loading bar, prompts. Ours goes in front of the page. The
// art once more hides the letters of the page, which could still be read behind the rows; the page itself is not touched.
// Art and veil are drawn at any depth, and the veil sets the depth of the whole picture anew: without that the letters of
// the page, at depth 0, would stay in front of the rows, which have to be behind the bow.
void __cdecl Collect(uint8_t* queue, uint8_t* screen) {
  if (!g_shown || !queue) return;
  uint8_t* prompts = Object(kPrompts);
  if (g_open) {
    if (!StationTexture(kPieces)) return;
    std::memcpy(g_back, screen + kScreenArt, sizeof g_back);
    for (Sprite& s : g_back) s.flags &= ~0x00F00000u;
    Insert(queue, screen + kScreenBar, g_back, g_back + 2);
    Insert(queue, screen + kScreenBar, &g_dim, &g_dim + 1);
    Insert(queue, prompts + kPromptBar, g_mask, g_mask + std::size(g_mask));
  }
  Insert(queue, prompts + kPromptBar, g_quads, g_quads + g_quad_count);
}

__declspec(naked) void FlushHook() {
  __asm {
    push esi  // FUN_005aad20 keeps the loading screen there
    push edi
    call Collect
    add esp, 8
    mov eax, kFlush
    jmp eax
  }
}

// ---- the loading screen ------------------------------------------------------------------------------------------------
void Choose(int row) {
  g_row = row;
  g_top = std::clamp(g_top, row - kRows + 1, IsHeading(row - 1) ? row - 1 : row);  // the heading comes with its first entry
  g_top = std::clamp(g_top, 0, std::max(0, static_cast<int>(g_list.size()) - kRows));
  EndPreview();
  g_heard = false;
  g_since = GetTickCount();
}

// The next entry that can be taken. A page ends at the end of the list, one step goes on at the other end.
int Step(int row, int by) {
  const int count = static_cast<int>(g_list.size());
  if (std::abs(by) == 1) {
    do row = (row + by + count) % count;
    while (IsHeading(row));
    return row;
  }
  row = std::clamp(row + by, 0, count - 1);
  return IsHeading(row) ? row + (by > 0 ? 1 : -1) : row;
}

// The first entry of the next game or of this one, and then of the one before. A list of one game has nothing to jump to:
// there it is a page.
int ToGame(int row, bool on) {
  const Part here = PartOf(row);
  if (!here.name && here.last + 1 == static_cast<int>(g_list.size())) return Step(row, on ? kRows : -kRows);
  int to;
  if (on) to = here.last + 1 < static_cast<int>(g_list.size()) ? here.last + 2 : here.last;
  else to = row > here.first ? here.first : here.first > 1 ? PartOf(here.first - 2).first : 0;
  if (to != row && IsHeading(to - 1)) g_top = to - 1;
  return to;
}

void Close(uint8_t* prompts) {
  g_open = false;
  EndPreview();
  if (prompts) At<uint32_t>(prompts, kPromptState) = kPromptHidden;  // the stock code then shows "Begin Battle" itself
  Compose();
}

// True: the buttons of this frame belong to the list.
bool Buttons(const uint8_t* screen) {
  const uint32_t pressed = *reinterpret_cast<const uint32_t*>(kPressed), moved = *reinterpret_cast<const uint32_t*>(kRepeated);
  uint8_t* prompts = Object(kPrompts);
  if (!g_open) {
    if (!(pressed & kOpen)) return false;
    g_open = true;
    g_age = g_top = 0;
    Choose(std::max(0, Find(g_choice)));
    if (prompts) ShowPrompt(kPromptList, prompts);
    PlaySystemSound(kTake);
    Compose();
    return true;
  }
  if (pressed & kConfirm) {
    g_choice = g_list[g_row].track;
    PlaySystemSound(kTake);
    Close(prompts);
    LOG("music: battle %u: %s (track %d)", g_scenario, g_list[g_row].name, g_choice);
  } else if (pressed & (kCancel | kOpen)) {
    PlaySystemSound(kBack);
    Close(prompts);
  } else {
    int row = g_row;
    if (moved & kUp) row = Step(row, -1);
    else if (moved & kDown) row = Step(row, 1);
    else if (moved & kLeft) row = Step(row, -kRows);
    else if (moved & kRight) row = Step(row, kRows);
    else if (moved & (kShoulderLeft | kShoulderRight)) row = ToGame(row, moved & kShoulderRight);
    if (row != g_row) {
      PlaySystemSound(kMove);
      Choose(row);
    }
    if (screen[kLoaded] && !g_heard && GetTickCount() - g_since >= kPreviewAfter) {
      g_heard = true;
      Preview(g_list[g_row].track);
    }
    ++g_age;
    Compose();  // it moves
  }
  return true;
}

uint32_t g_last = kDone;

int __cdecl Update(uint8_t* screen) {
  const uint32_t before = At<uint32_t>(screen, kState);
  if (before == kFadeIn && (g_last != kFadeIn || g_scenario != At<uint32_t>(screen, kScenario))) {  // a new battle
    g_open = g_preview = false;
    g_active = kOwn;
    g_start = g_cut_in = g_asked = -1;
    g_scenario = At<uint32_t>(screen, kScenario);
    // The demo goes on without a button, and any button ends it.
    g_shown = !screen[kDemo] && config::Get().music_menu;
    g_choice = kOwn;  // a choice is for one battle: the next one, the same stage too, begins with its own music
    if (g_shown) Compose();
  }
  bool ours = false;
  if (g_shown && before == kRunning) ours = Buttons(screen);

  int result;
  if (ours) {  // the stock screen must not begin the battle with a button of the list
    uint32_t& pressed = *reinterpret_cast<uint32_t*>(kPressed);
    const uint32_t kept = pressed;
    pressed = 0;
    result = StockUpdate(screen);
    pressed = kept;
  } else {
    result = StockUpdate(screen);
  }

  g_last = At<uint32_t>(screen, kState);
  if (before < kFadeOut && g_last >= kFadeOut) {
    EndPreview();
    g_active = g_choice == kRandom || g_choice == kRandomOrochi ? PickRandom(g_choice) : g_choice;
    if (g_active >= kOrochi && !OrochiStreams()) g_active = kOwn;
    if (g_active != kOwn) LOG("music: battle %u plays track %d", g_scenario, g_active);
  }
  return result;
}

__declspec(naked) void UpdateHook() {
  __asm {
    push eax
    call Update
    add esp, 4
    ret
  }
}

// ---- the battle --------------------------------------------------------------------------------------------------------
// In the battle, its pauses and its restart, but not on the loading screen (3) and in scenes (4).
bool InBattle() {
  const int sub = BattleScreenState(nullptr);
  return sub == 0 || sub == 1 || sub == 2 || sub == 5;
}

// What is heard when the game asks for this track. The script's track may start only when a scene has begun: the old one
// takes 0.2 seconds to fade.
int Heard(int track) {
  const bool ours = InBattle() || (track == g_asked && BattleScreenState(nullptr) == 4);
  return ours && g_active != kOwn && config::Get().music_menu && IsTheme(track) && track != g_cut_in ? g_active : track;
}

void* g_streams = nullptr;  // null: the game's own music file

// The number of the stream to start, in the music file g_streams.
int __cdecl Exchange(int track) {
  // A battle from an interim save brings the track that played, without action 70. Battle 5 is the only one whose own
  // music is a special theme.
  if (InBattle() && IsSpecial(track) && track != g_start && !BeginsWith(g_scenario, track)) g_cut_in = track;
  g_sounding = g_preview_orochi >= 0 && !InBattle() ? g_preview_orochi : Heard(track);
  g_asked = -1;
  const int place = InOrochi(g_sounding);
  g_streams = place >= 0 ? OrochiStreams() : nullptr;
  return g_streams ? place : g_sounding >= kOrochi ? track : g_sounding;
}

__declspec(naked) void PlayHook() {
  __asm {
    push eax
    push ecx
    push dword ptr [esp + 12]
    call Exchange
    add esp, 4
    mov [esp + 12], eax
    pop ecx
    pop eax
    mov edx, g_streams
    test edx, edx
    cmovnz eax, edx
    mov edx, kPlay
    jmp edx
  }
}

// True: what is to be heard plays already and goes on; the game only notes the new number.
bool __cdecl GoesOn(const int* action) {
  const int track = action[1];
  const uint8_t* battle = reinterpret_cast<uint8_t*(__cdecl*)()>(kBattle)();
  if (battle[2] & 1) {  // before the battle: the track is put aside
    g_start = track;
    g_cut_in = -1;
    return false;
  }
  if (!IsTheme(track)) return false;
  g_cut_in = IsSpecial(track) && track != g_start ? track : -1;
  g_asked = track;
  uint8_t* music = Object(kMusic);
  if (g_active == kOwn || !config::Get().music_menu || BattleScreenState(nullptr) != 0 || !music) return false;
  LOG("music: the battle asks for track %d: track %d", track, Heard(track));
  if (Heard(track) != g_sounding) return false;
  if (At<int>(music, kRequested) != -1 || !IsTheme(At<int>(music, kCurrent)) || !IsPlaying(music)) return false;
  g_asked = -1;
  At<int>(music, kCurrent) = At<int>(music, kLast) = track;
  At<int>(music, kSaved) = -1;
  UnlockTrack(static_cast<uint32_t>(track));
  return true;
}

void* g_event_original = nullptr;
__declspec(naked) void EventHook() {
  __asm {
    push eax
    push eax
    call GoesOn
    add esp, 4
    test al, al
    pop eax
    jnz done
    jmp g_event_original
  done:
    ret
  }
}

bool WriteCall(uintptr_t at, const void* target) {
  return hooks::WriteValue(at + 1, static_cast<int32_t>(reinterpret_cast<uintptr_t>(target) - (at + 5)));
}

}  // namespace

void InstallMusicMenu() {
  if (!config::Get().music_menu) return;
  static const uint8_t update[] = {0xA1, 0xB4, 0xC5, 0x75, 0x00, 0xE8, 0xA6, 0xE9, 0x19, 0x00};
  static const uint8_t start[] = {0x56, 0x57, 0x8B, 0xF8, 0x83, 0x47, 0x04, 0x01};  // FUN_0059b5d0: eax = the streams
  static const uint8_t make[] = {0x8B, 0x44, 0x24, 0x04, 0x56, 0x8B, 0xF1, 0x8B, 0x4C, 0x24, 0x0C, 0x89, 0x4E, 0x0C, 0x8D, 0x4E, 0x10};
  static const uint8_t open[] = {0x81, 0xEC, 0x10, 0x01, 0x00, 0x00, 0xA1, 0xB0, 0xB2, 0x74, 0x00};
  static const uint8_t draw[] = {0x51, 0x56, 0x57, 0x8B, 0xF0, 0xE8};  // FUN_005aad20: esi = the loading screen
  static const uint8_t flush[] = {0x8B, 0x3D, 0x2C, 0xC5, 0x75, 0x00, 0xE8, 0xD0, 0x91, 0xFA, 0xFF};
  static const uint8_t play[] = {0x51, 0x8B, 0x4F, 0x04, 0x56, 0xE8, 0x22, 0xFC, 0xFF, 0xFF};
  static const uint8_t event[] = {0x56, 0x8B, 0xF0, 0xE8, 0x78, 0xAA, 0xFE, 0xFF, 0xF6, 0x40, 0x02, 0x01};
  static const uint8_t screen[] = {0x83, 0xEC, 0x20, 0xA1, 0xF8, 0xBE, 0x75, 0x00};  // FUN_005ab280 reads the button
  static const uint8_t sprite[] = {0x0F, 0x57, 0xC0, 0x8B, 0xC1, 0xF3, 0x0F, 0x10};
  static const uint8_t layout[] = {0x83, 0xEC, 0x18, 0x53, 0x55, 0x8B, 0x6C, 0x24};
  static const uint8_t prompt[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC};
  static const uint8_t stop[] = {0x53, 0x55, 0x8B, 0x6F, 0x04, 0x83, 0xCB, 0xFF};
  static const uint8_t status[] = {0x53, 0x55, 0x56, 0x8B, 0xF0, 0x57, 0x8B, 0x3D};
  static const uint8_t unlock[] = {0x33, 0xC9, 0x0F, 0xB6, 0x91, 0xDC, 0x28, 0x72};
  static const uint8_t sound[] = {0x83, 0xEC, 0x20, 0x8B, 0x54, 0x24, 0x24, 0x89};
  static const uint8_t quad[] = {0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x6C, 0x53};
  static const uint8_t draws_quad[] = {0xE0, 0x76, 0x56, 0x00, 0x60, 0x6D, 0x56, 0x00};
  static const uint8_t depth[] = {0x07, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x02, 0x00, 0x00, 0x00, 0x03, 0x00, 0x00, 0x00};
  const struct {
    uintptr_t at;
    const uint8_t* bytes;
    size_t size;
  } sites[] = {{kUpdateCall - 5, update, sizeof update}, {kFlushCall - 6, flush, sizeof flush},
               {kPlayCall - 5, play, sizeof play},       {kEventMusic, event, sizeof event},
               {0x005AB280, screen, sizeof screen},      {0x005F5BE0, sprite, sizeof sprite},
               {kLayout, layout, sizeof layout},         {kShowPrompt, prompt, sizeof prompt},
               {kStop, stop, sizeof stop},               {kIsPlaying, status, sizeof status},
               {kUnlock, unlock, sizeof unlock},         {kSound, sound, sizeof sound},
               {0x00566D60, quad, sizeof quad},          {kQuadVtable, draws_quad, sizeof draws_quad},
               {0x0071504C, depth, sizeof depth},        {0x005AAD20, draw, sizeof draw},
               {kPlay, start, sizeof start},             {kMakeStreamset, make, sizeof make},
               {kOpenStreams, open, sizeof open}};
  for (const auto& s : sites) {
    if (hooks::Matches(s.at, s.bytes, s.size)) continue;
    LOG("music: other code at %08X, no music menu", static_cast<unsigned>(s.at));
    return;
  }
  LoadOrochi();
  BuildList(Ps2MusicPackActive());
  // The event first: it alone can fail, and without it nothing else is changed. With no choice made it does nothing.
  if (!hooks::Detour(reinterpret_cast<void*>(kEventMusic), reinterpret_cast<void*>(&EventHook), &g_event_original, "event music")) {
    LOG("music: hook failed, no music menu");
    return;
  }
  const bool ok = WriteCall(kPlayCall, reinterpret_cast<void*>(&PlayHook)) &&
                  WriteCall(kFlushCall, reinterpret_cast<void*>(&FlushHook)) &&
                  WriteCall(kUpdateCall, reinterpret_cast<void*>(&UpdateHook));
  LOG("music: %s, %u entries (PS2 themes: %s, Warriors Orochi 3: %u tracks)", ok ? "menu on the loading screen" : "patch failed",
      static_cast<unsigned>(g_list.size()), Ps2MusicPackActive() ? "yes" : "no", static_cast<unsigned>(g_orochi.size()));
}

}  // namespace dw6::game
