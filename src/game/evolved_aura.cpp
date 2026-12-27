// The auras of the Strikeforce "evolved" outfit ([Quality] evolved_aura, live; docs/re/renbu_musou.md 3.3 and
// docs/re/evolved_glow.md): 1 lightning, 2 energy flames, 3 both. evolved_aura_when: 0 always, 1 only with a full Musou
// gauge, during a Musou attack and while a Tome special attack runs.
//
// The lightning is the enraged aura of rage level 3 (slot type 12, effect 0xAB on bone 1), opened and kept by renbu_musou.cpp,
// in the colour of mods\outfits\<officer>\8\aura.txt. Looks only: actor+0xFC, which also scales stats, is never written.
//
// Colour. The game gives every instance of an effect its own copy of the effect's definition, and a respawn does not
// touch the colours in it. So the colours are changed in the one instance that a player's slot has just got, and an
// instance that goes to somebody else gets the stock colours back first. Enraged officers stay red, and no effect id,
// file or pool changes. The place for both is the init function of slot type 12, the only one that spawns effect 0xAB.
//
// Orochi and Orochi X have no evolved outfit. They have the aura in every outfit, in the colours of kOwnAuras, or of
// mods\guests\<name>\aura.txt.
//
// The energy flames are drawn by gfx/aura_glow.cpp. From here it gets whose they are, where, and in which colours.
#include "game/evolved_aura.h"

#include <windows.h>

#include <algorithm>
#include <cstdio>
#include <cstring>

#include "core/config.h"
#include "core/hooks.h"
#include "core/log.h"
#include "game/extra_outfits.h"
#include "game/game.h"
#include "game/slot42_guests.h"

namespace dw6::game {
namespace {

constexpr uint32_t kEffect = 0xAB, kEffectIds = 0x123;
constexpr uintptr_t kInitEntry = 0x005743E6;  // FUN_00574310: C7 44 24 3C <0x5797B0>, the init of slot type 12
constexpr uintptr_t kInit = 0x005797B0;       // (actor, slot), ret 8, al = opened
constexpr uintptr_t kEffectManager = 0x0075C594;

constexpr uintptr_t kCameras = 0x0075C414;  // +0x38: a camera of 0x280 bytes per view: +4 eye, +0xF4 view x projection
constexpr uintptr_t kPlayers1 = 0x0075C4BC, kPlayers2 = 0x0075C4D0;  // one of them; +8 = the units, player n at +0xE30 + n*0x2F0

template <typename T>
T& At(uintptr_t address) {
  return *reinterpret_cast<T*>(address);
}

bool g_installed = false;
bool g_own[2];  // the last aura of type 12 that each player got: true = the outfit's, false = the stock one

// ---- colours of one instance ------------------------------------------------------------------------------------
constexpr uint32_t kMaxInstances = 16, kMaxSprites = 8;  // effect 0xAB: 5 and 4

struct Painted {  // by instance number, not by address: the pool is made anew for every battle
  uint32_t sprites = 0;  // 0: stock colours
  uint32_t stock[kMaxSprites], ours[kMaxSprites];
};
Painted g_painted[kMaxInstances];

struct Sprite {
  uint32_t* colour;  // ARGB
  uint32_t blend;    // 0 alpha, 1 and 2 additive, 3 and 4 subtractive (table at 0x6E62C0)
};

uintptr_t Instance(uint32_t effect, uint32_t index) {
  const uintptr_t manager = At<uintptr_t>(kEffectManager);
  if (!manager || effect >= kEffectIds) return 0;
  const uintptr_t counts = At<uintptr_t>(manager + 0xE24), list = At<uintptr_t>(manager + 0x500 + effect * 4);
  return !counts || !list || index >= At<uint32_t>(counts + effect * 8) ? 0 : At<uintptr_t>(list + index * 4);
}

// The sprites in the instance's own definition; 0 if it is not what we know.
uint32_t Sprites(uintptr_t instance, Sprite (&out)[kMaxSprites]) {
  const uintptr_t object = At<uintptr_t>(instance + 0x14);
  if (!object || At<int>(object + 0x20 + 0x6C) < 1) return 0;
  const uintptr_t effects = At<uintptr_t>(object + 0x20 + 0x68), effect = effects ? At<uintptr_t>(effects) : 0;
  const uintptr_t definition = effect ? At<uintptr_t>(effect + 0x70) : 0;
  if (!definition) return 0;
  const uint32_t count = At<uint32_t>(definition + 0x10);
  if (count == 0 || count > kMaxSprites) return 0;
  const uintptr_t table = definition + 0x20 + At<int>(definition + 0x20);
  for (uint32_t i = 0; i < count; ++i) {
    const uintptr_t sprite = table + 4 * i + At<int>(table + 4 * i);
    const uintptr_t header = sprite + 0x14 + At<int>(sprite + 0x14);
    out[i] = {&At<uint32_t>(header + 0x20), At<uint16_t>(header + 0x18)};
  }
  return count;
}

bool IsOurs(const Painted& p, const Sprite* sprites, uint32_t count) {
  if (p.sprites != count) return false;
  for (uint32_t i = 0; i < count; ++i)
    if (*sprites[i].colour != p.ours[i]) return false;
  return true;
}

// Gives instance `index` its stock colours back, if the colours in it are ours.
void Restore(uint32_t index) {
  Painted& p = g_painted[index];
  if (!p.sprites) return;
  Sprite sprites[kMaxSprites];
  const uintptr_t instance = Instance(kEffect, index);
  const uint32_t count = instance ? Sprites(instance, sprites) : 0;
  if (count && IsOurs(p, sprites, count))
    for (uint32_t i = 0; i < count; ++i) *sprites[i].colour = p.stock[i];
  p.sprites = 0;
}

uint32_t Mix(uint32_t stock, uint32_t blend, const AuraColour& c) {
  const uint32_t rgb[3] = {c.b, c.g, c.r};
  uint32_t top = 0, colour_top = 0;
  for (int i = 0; i < 3; ++i) {
    if (const uint32_t v = stock >> 8 * i & 255; v > top) top = v;
    if (rgb[i] > colour_top) colour_top = rgb[i];
  }
  uint32_t out = (stock >> 24) * c.strength / 100 << 24;
  for (int i = 0; i < 3; ++i) {
    // A subtractive sprite takes away what the colour lacks (stock: green and blue, which leaves red). White: nothing.
    const uint32_t v = blend >= 3 ? 255 * (colour_top - rgb[i]) / colour_top : rgb[i];
    out |= v * top / 255 << 8 * i;
  }
  return out;
}

bool Paint(uint32_t index, const AuraColour& c) {
  Restore(index);  // always from the stock colours
  Sprite sprites[kMaxSprites];
  const uint32_t count = Sprites(Instance(kEffect, index), sprites);
  Painted& p = g_painted[index];
  for (uint32_t i = 0; i < count; ++i) {
    p.stock[i] = *sprites[i].colour;
    p.ours[i] = *sprites[i].colour = Mix(p.stock[i], sprites[i].blend, c);
  }
  p.sprites = count;
  return count != 0;
}

// ---- aura.txt ---------------------------------------------------------------------------------------------------
constexpr DWORD kMaxFile = 1024;

struct OwnAura {
  int officer;
  AuraColour colour;
};
constexpr OwnAura kOwnAuras[] = {
    {42, {0xD8, 0x90, 0xFF, 100, 0x7010F0, 0xFF2030}},   // Orochi: violet as his demonic orb, blood red lightning
    {45, {0xB0, 0xF8, 0xFF, 100, 0x00B8E8, 0xFFFFFF}},   // Orochi X: the ice blue of his scythe under white hair
};

const OwnAura* OwnAuraOf(int officer) {
  for (const OwnAura& a : kOwnAuras)
    if (a.officer == officer) return &a;
  return nullptr;
}

// Null: read, or not there (white then, or the officer's own colours).
const char* ReadAura(int officer, AuraColour& out) {
  wchar_t name[64];
  if (const OwnAura* own = OwnAuraOf(officer)) {
    out = own->colour;
    swprintf_s(name, L"mods\\guests\\%hs\\aura.txt", kGuestTable[officer - kStockOfficers].key);
  } else {
    swprintf_s(name, L"mods\\outfits\\%02d\\%d\\aura.txt", officer, kEvolvedSlot);
  }
  const HANDLE file = CreateFileW((config::GameDir() + name).c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                                  OPEN_EXISTING, 0, nullptr);
  if (file == INVALID_HANDLE_VALUE) {
    const DWORD error = GetLastError();
    return error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND ? nullptr : "cannot be opened";
  }
  char text[kMaxFile + 1];
  DWORD size = 0;
  const bool read = ReadFile(file, text, sizeof text, &size, nullptr) != 0;
  CloseHandle(file);
  return !read ? "cannot be read" : ParseAura(text, size, out);
}

// ---- slot type 12 -----------------------------------------------------------------------------------------------
bool __stdcall Init(uint8_t* actor, uint8_t* slot) {
  if (!reinterpret_cast<bool(__stdcall*)(uint8_t*, uint8_t*)>(kInit)(actor, slot)) return false;
  int officer = 0, outfit = 0;
  const int player = PlayerOutfit(actor, officer, outfit);
  const bool own = EvolvedAuraWanted(actor);
  if (player >= 0) g_own[player] = own;
  const uint32_t handle = At<uint32_t>(reinterpret_cast<uintptr_t>(slot) + 0xC), index = handle >> 16;
  if ((handle & 0xFFFF) != kEffect || index >= kMaxInstances || !Instance(kEffect, index)) return true;
  if (!own) {
    Restore(index);
    return true;
  }
  AuraColour colour;
  const char* bad = ReadAura(officer, colour);
  if (const uint32_t c = colour.lightning)
    colour.r = static_cast<uint8_t>(c >> 16), colour.g = static_cast<uint8_t>(c >> 8), colour.b = static_cast<uint8_t>(c);
  if (colour.lightning_strength) colour.strength = colour.lightning_strength;
  const bool painted = Paint(index, colour);
  LOG("evolved_aura: player %d, officer %d: colour %02X%02X%02X, strength %u%s%s%s", player + 1, officer, colour.r,
      colour.g, colour.b, colour.strength, bad ? "; aura.txt not used: " : "", bad ? bad : "",
      painted ? "" : "; the effect is not the known one, its colours stay");
  return true;
}

}  // namespace

const char* ParseAura(const char* text, size_t size, AuraColour& out) {
  if (size > kMaxFile) return "larger than 1024 bytes";
  if (size >= 3 && !std::memcmp(text, "\xEF\xBB\xBF", 3)) text += 3, size -= 3;
  const auto blank = [](char c) { return c == ' ' || c == '\t' || c == '\r'; };
  AuraColour c;
  bool has_colour = false, has_strength = false;
  for (size_t at = 0; at < size;) {
    size_t end = at;
    while (end < size && text[end] != '\n') ++end;
    size_t a = at, b = end;
    at = end + 1;
    for (size_t i = a; i < b; ++i)
      if (!blank(text[i]) && (text[i] < 0x20 || text[i] > 0x7E)) return "a character that is not plain text";
    while (a < b && blank(text[a])) ++a;
    while (b > a && blank(text[b - 1])) --b;
    if (a == b || text[a] == '#') continue;
    size_t eq = a;
    while (eq < b && text[eq] != '=') ++eq;
    if (eq == b) return "a line without =";
    size_t key_end = eq, v = eq + 1;
    while (key_end > a && blank(text[key_end - 1])) --key_end;
    while (v < b && blank(text[v])) ++v;
    const std::string key(text + a, key_end - a), value(text + v, b - v);
    const bool flame = key == "flame", main = key == "color";
    if (main || flame || key == "lightning") {
      if (main ? has_colour : (flame ? c.flame : c.lightning) != 0)
        return main ? "color is there twice" : flame ? "flame is there twice" : "lightning is there twice";
      if (value.size() != 6 || value.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos)
        return main    ? "color is not six hexadecimal digits (RRGGBB)"
               : flame ? "flame is not six hexadecimal digits (RRGGBB)"
                       : "lightning is not six hexadecimal digits (RRGGBB)";
      const uint32_t rgb = std::stoul(value, nullptr, 16);
      if (!rgb) return "a colour is black, which cannot glow";
      if (main) {
        c.r = static_cast<uint8_t>(rgb >> 16), c.g = static_cast<uint8_t>(rgb >> 8), c.b = static_cast<uint8_t>(rgb);
        has_colour = true;
      } else {
        (flame ? c.flame : c.lightning) = rgb;
      }
    } else if (key == "strength" || key == "lightning_strength") {
      const bool all = key == "strength";
      if (all ? has_strength : c.lightning_strength != 0) return all ? "strength is there twice" : "lightning_strength is there twice";
      const uint32_t n = value.empty() || value.size() > 3 || value.find_first_not_of("0123456789") != std::string::npos
                             ? 0 : std::stoul(value);
      if (n < 10 || n > 100)
        return all ? "strength is not a number from 10 to 100" : "lightning_strength is not a number from 10 to 100";
      (all ? c.strength : c.lightning_strength) = static_cast<uint8_t>(n);
      has_strength |= all;
    } else {
      return "a name that is not color, flame, strength, lightning or lightning_strength";
    }
  }
  if (!has_colour) return "no color";
  out = c;
  return nullptr;
}

namespace {
bool Wearer(const uint8_t* actor) {
  if (!actor) return false;
  int officer, outfit;
  if (PlayerOutfit(actor, officer, outfit) < 0 || (outfit != kEvolvedSlot && !OwnAuraOf(officer))) return false;
  const uintptr_t a = reinterpret_cast<uintptr_t>(actor);
  return At<uint32_t>(a + 0x34) != 0 && At<float>(a + 0x104) >= 1.0f;  // a model, and alive as in 0x4E8CB8
}

// evolved_aura_when: does the aura of this wearer show now?
bool Due(const uint8_t* actor) {
  if (config::Get().evolved_aura_when != 1) return true;
  static struct {
    const uint8_t* actor;
    MusouWatch musou;
  } watches[4];  // by player bits
  const uintptr_t a = reinterpret_cast<uintptr_t>(actor);
  auto& watch = watches[At<uint32_t>(a + 0xE8) & 3];
  if (watch.actor != actor) watch = {actor, {}};
  const bool musou = watch.musou.Step(At<int16_t>(a + 0x58));
  const float most = At<float>(a + 0x10C);
  return musou || (most > 0.0f && At<float>(a + 0x110) >= most) || At<float>(a + 0xE0) > 0.0f ||
         CalledTransformation(actor);
}

// The bone's place in the model's list, then its matrix, which has the place in row 3 (as FUN_00578340 does it).
// `which`: 0 the root, 1 the hips. Null if there is none.
const float* BonePlace(uintptr_t model, int which) {
  const uintptr_t nodes = At<uintptr_t>(model + 0x40);
  if (!nodes || !At<uintptr_t>(model + 0x3C)) return nullptr;
  const uintptr_t list = At<uintptr_t>(At<uintptr_t>(At<uintptr_t>(model + 0x3C) + 0x30) + 0xC);
  const uintptr_t skeleton = At<uintptr_t>(At<uintptr_t>(list + 4 * At<int>(model + 0x34)));
  if (At<int16_t>(skeleton + 6) <= which) return nullptr;
  const int bone = At<int16_t>(skeleton + 0xC + 2 * which);
  return bone < 0 ? nullptr : &At<float>(nodes + bone * 0x40 + 0x30);
}
}  // namespace

bool EvolvedAuraWanted(const uint8_t* actor) {
  return g_installed && config::Get().evolved_aura & 1 && Wearer(actor) && Due(actor);
}

bool EvolvedGlowPlayer(int player, int view, EvolvedGlow& out) {
  struct Seen {
    uintptr_t model = 0;
    int officer = -1;
    ULONGLONG at = 0, level_at = 0;
    float level = 0;
    AuraColour colour;
  };
  static Seen seen[2];
  uintptr_t base = At<uintptr_t>(kPlayers1);
  if (!base) base = At<uintptr_t>(kPlayers2);
  const uintptr_t units = base ? At<uintptr_t>(base + 8) : 0;
  if (!units || player < 0 || player > 1 || view < 0 || view > 1) return false;
  const uintptr_t actor = units + 0xE30 + player * 0x2F0;
  if (!Wearer(reinterpret_cast<const uint8_t*>(actor))) return false;
  Seen& s = seen[player];
  const ULONGLONG now = GetTickCount64();
  // The flames come in a third of a second and go in two thirds. At the start of a battle they are there at once.
  const bool due = Due(reinterpret_cast<const uint8_t*>(actor));
  const ULONGLONG since = now - s.level_at;
  if (since > 2000) s.level = due ? 1.0f : 0.0f;
  else s.level = std::clamp(s.level + static_cast<float>(since) * (due ? 0.003f : -0.0015f), 0.0f, 1.0f);
  s.level_at = now;
  if (s.level <= 0.0f) return false;
  out.level = s.level;

  const uintptr_t model = At<uintptr_t>(actor + 0x34);
  const float *hips = BonePlace(model, 1), *root = BonePlace(model, 0);
  if (!hips || !root) return false;
  std::copy(hips, hips + 3, out.hips);
  out.feet = root[1];
  out.object = model + 0x30;
  // On horseback the rider's root is in the saddle, one unit below the hips; the ground is at the horse's.
  const uintptr_t horse = At<uintptr_t>(actor + 0x26C), horse_model = horse ? At<uintptr_t>(horse + 0x34) : 0;
  out.horse = horse_model ? horse_model + 0x30 : 0;
  if (const float* under = horse_model ? BonePlace(horse_model, 0) : nullptr) out.feet = (std::min)(out.feet, under[1]);
  out.visible = At<float>(model + 0x52C + 0x10 * view);
  const uintptr_t cameras = At<uintptr_t>(kCameras);
  if (!cameras) return false;
  const uintptr_t camera = cameras + 0x38 + 0x280 * view;
  for (int i = 0; i < 3; ++i) out.eye[i] = At<float>(camera + 4 + 4 * i);
  std::memcpy(out.viewproj, reinterpret_cast<const void*>(camera + 0xF4), sizeof out.viewproj);

  int officer = 0, outfit = 0;
  PlayerOutfit(reinterpret_cast<const uint8_t*>(actor), officer, outfit);
  if (s.model != model || s.officer != officer || now - s.at > 2000) {  // the start of the aura: the file is read again
    s.colour = {};
    const char* bad = ReadAura(officer, s.colour);
    s.model = model, s.officer = officer;
    LOG("evolved_aura: player %d, officer %d: energy flames %02X%02X%02X%s, strength %u%s%s", player + 1, officer,
        s.colour.r, s.colour.g, s.colour.b, s.colour.flame ? " and a colour of their own" : "", s.colour.strength,
        bad ? "; aura.txt not used: " : "", bad ? bad : "");
  }
  s.at = now;
  out.colour = s.colour;
  return true;
}

bool EvolvedAuraFits(const uint8_t* actor) {
  int officer, outfit;
  const int player = g_installed && actor ? PlayerOutfit(actor, officer, outfit) : -1;
  return player < 0 || g_own[player] == EvolvedAuraWanted(actor);
}

void EvolvedAuraFrame() {
  for (uint32_t i = 0; i < kMaxInstances; ++i) {
    if (!g_painted[i].sprites) continue;
    const uintptr_t instance = Instance(kEffect, i);
    if (!instance || !(At<uint32_t>(instance + 8) & 1)) Restore(i);  // +8 bit 0: in use (FUN_00584570)
  }
}

void InstallEvolvedAura() {
  static const uint8_t entry[] = {0xC7, 0x44, 0x24, 0x3C, 0xB0, 0x97, 0x57, 0x00};
  static const uint8_t init[] = {0x8B, 0x44, 0x24, 0x08, 0x8B, 0x4C, 0x24, 0x04, 0x68, 0xAB,
                                 0x00, 0x00, 0x00, 0x50, 0xE8, 0x9D, 0xE0, 0xFF, 0xFF, 0xC2, 0x08, 0x00};
  static const uint8_t in_use[] = {0x83, 0x78, 0x14, 0x00, 0x74, 0x3F, 0xF6, 0x40, 0x08, 0x01};  // in FUN_00584570
  static const uint8_t handle[] = {0x8D, 0x73, 0x0C, 0xE8, 0x70, 0xCD, 0x00, 0x00};  // in FUN_00577860: slot+0xC
  if (!hooks::Matches(kInitEntry, entry, sizeof entry) || !hooks::Matches(kInit, init, sizeof init) ||
      !hooks::Matches(0x005845B6, in_use, sizeof in_use) || !hooks::Matches(0x00577898, handle, sizeof handle)) {
    LOG("evolved_aura: signature mismatch, no aura for the evolved outfit");
    return;
  }
  g_installed = hooks::WriteValue<uint32_t>(kInitEntry + 4, reinterpret_cast<uint32_t>(&Init));
  LOG("evolved_aura: lightning %s (evolved_aura=%u: 0 off, 1 lightning, 2 energy flames, 3 both)",
      g_installed ? "ready" : "failed", config::Get().evolved_aura);
}

}  // namespace dw6::game
