#include "gfx/menu_items.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string_view>

#include "core/config.h"
#include "core/pacing.h"
#include "game/challenges.h"
#include "game/extra_outfits.h"
#include "game/game.h"
#include "game/king_horses.h"
#include "game/mythic_weapons.h"
#include "game/ps2content.h"
#include "gfx/d3d9_hooks.h"
#include "gfx/scene_msaa.h"
#include "gfx/windows_hdr.h"

namespace dw6::menu {

const char* const kPageNames[kPageCount] = {"Display", "Graphics", "Gameplay", "Controls", "Challenges"};
HWND g_window = nullptr;

namespace {

using S = DW6OV_Settings;

// On stands on the left, as in the game's options.
constexpr Choice kOnOff[] = {{"On", 1}, {"Off", 0}};
constexpr Choice kWindow[] = {{"Full screen", 0}, {"Borderless", 1}, {"Window", 2}};
constexpr Choice kHud[] = {{"16:9", 0}, {"Stretched", 1}};
constexpr Choice kRate[] = {{"60 fps (original)", 0}, {"Match the display", 1}, {"90 fps", 90},  {"120 fps", 120},
                            {"144 fps", 144},         {"165 fps", 165},         {"240 fps", 240}};
constexpr Choice kSmoothing[] = {{"Off", 0}, {"FXAA", 1}, {"SMAA", 2}};
constexpr Choice kMsaa[] = {{"Off", 0}, {"2x", 2}, {"4x", 4}, {"8x", 8}};
constexpr Choice kFilter[] = {{"Original", 0}, {"2x", 2}, {"4x", 4}, {"8x", 8}, {"16x", 16}};
constexpr Choice kShadow[] = {{"1024 (original)", 1}, {"2048", 2}, {"4096", 4}, {"8192", 8}};
constexpr Choice kProps[] = {{"Original", 1}, {"High", 2}, {"Ultra", 3}};
constexpr Choice kCrowd[] = {{"Original", 0}, {"High", 1}, {"Ultra", 2}};
constexpr Choice kMovie[] = {{"Original", 0}, {"FSR 1", 1}};
constexpr Choice kRenbu[] = {{"Original", 0}, {"Always highest", 1}};
constexpr Choice kBars[] = {{"Always on", 1}, {"Button", 0}};
constexpr Choice kRenbuAura[] = {{"Off", 0}, {"Original", 1}, {"Enhanced", 2}};
constexpr Choice kGlow[] = {{"Original", 1}, {"Off", 0}};
constexpr Choice kTome[] = {{"Off", 0}, {"Level 3 (Lu Bu)", 1}, {"Level 2 (Xiahou Yuan)", 2}, {"Level 3, always", 3},
                            {"Level 2, always", 4}};
constexpr Choice kEvolved[] = {{"Off", 0}, {"Lightning", 1}, {"Flames", 2}, {"Both", 3}};
constexpr Choice kWhen[] = {{"Always", 0}, {"Full Musou or Tome", 1}};
// The Nintendo set was added last and is stored as 4.
constexpr Choice kPrompts[] = {{"Automatic", 0}, {"Xbox", 1}, {"PlayStation", 2}, {"Nintendo Switch", 4}, {"Keyboard", 3}};
constexpr Choice kButtons[] = {{"Console", 1}, {"PC original", 0}};
constexpr Choice kPosition[] = {{"Left", 1}, {"Centre", 0}, {"Right", 2}};
constexpr Choice kVoices[] = {{"English", 0}, {"Japanese", 1}};

const char* NeedsAddon(const S&) {
  return gfx::HdrAddonLoaded() ? nullptr : "Needs the HDR add-on: ReShade, and renodx-dynastywarriors6.addon32 next to the game.";
}
const char* NeedsHdr(const S& s) { return NeedsAddon(s) ? NeedsAddon(s) : s.hdr_enabled ? nullptr : "Switch HDR on first."; }
const char* NeedsFsr(const S& s) { return s.movie_filter ? nullptr : "Only with Movie upscaling on FSR 1."; }
const char* NeedsOutfits(const S& s) { return s.extra_outfits ? nullptr : "The extra outfits are switched off (extra_outfits=0)."; }
const char* NeedsWearer(const S& s) { return s.orochi || s.orochix ? nullptr : NeedsOutfits(s); }
const char* NeedsAura(const S& s) {
  return NeedsWearer(s) ? NeedsWearer(s) : s.evolved_aura ? nullptr : "Choose an aura first.";
}

int RateStatus(uint32_t* cap) { return game::IsSupportedBuild() ? game::HighRefreshStatus(cap) : 0; }
bool RateDue() {
  uint32_t cap = 0;
  return RateStatus(&cap) == 1;
}
Note RateNote(const S&) {
  uint32_t cap = 0;
  switch (RateStatus(&cap)) {
    case 1: return {"Restart the game to switch it on.", true};
    case 2: return {"Ready: it runs in battle, not in menus."};
    case 3: return {"Cannot run: the display is at 60 Hz, or see dw6overhaul.log.", true};
    case 4: return {"Running: up to " + std::to_string(cap) + " fps at normal game speed."};
    default: return {};
  }
}
Note WindowNote(const S& s) {
  if (s.window_mode != DW6OV_WINDOW_FULLSCREEN || !gfx::HdrAddonInstalled()) return {};
  return {"With the HDR add-on the game runs borderless. It looks and performs the same."};
}
Note LimitNote(const S& s) {
  if (!s.fps_limit || s.fps_limit >= 60) return {};
  return {"Below 60 the whole game runs in slow motion.", true};
}
Note MsaaNote(const S&) {
  char text[256] = {};
  gfx::scene_msaa::Status(text, sizeof(text));
  return {text, true};  // only when it does not run as it was set
}

const Item kItems[] = {
    // ---- Display -----------------------------------------------------------------------------------------------------
    {Page::kDisplay, "Picture", "window_mode", "Window mode",
     "Borderless fills the screen like full screen does, and Alt+Tab is instant (recommended). Window: a window you can "
     "move. With the HDR add-on the game always runs borderless.",
     kWindow, 0, 0, 0, nullptr, Applies::kScreen, false, nullptr, nullptr, &WindowNote},
    {Page::kDisplay, "Picture", "vsync", "V-Sync",
     "On: no torn picture, with a little more input delay. Off: the least delay; best with a G-Sync or FreeSync display.",
     kOnOff, 0, 0, 0, nullptr, Applies::kScreen},
    {Page::kDisplay, "Picture", "fov_scale", "Field of view",
     "How much of the battlefield the camera shows. x1.00 is the original; higher shows more around your officer. Wide "
     "screens already show more at x1.00.",
     {}, 0.75f, 1.5f, 0.05f, "x%.2f"},
    {Page::kDisplay, "Picture", "hud_mode", "HUD on wide screens",
     "For screens that are not 16:9, such as ultrawide or Steam Deck. 16:9 keeps the HUD and the game's menus in shape in "
     "the middle (recommended). Stretched pulls them across the whole screen. Movies always stay 16:9.",
     kHud},
    {Page::kDisplay, "Frame rate", "high_refresh", "Battle frame rate",
     "Smoother battles at your display's rate, at normal game speed. Costs more processor and graphics power and about 17 ms "
     "of input delay. Effects, cloth and the HUD still move at 60, menus and movies stay at 60. Switching it on needs a "
     "restart, every other change applies at once.",
     kRate, 0, 0, 0, "%.0f fps", Applies::kNow, false, nullptr, &RateDue, &RateNote},
    {Page::kDisplay, "Loading", "fast_loading", "Fast loading",
     "The original game pauses after every megabyte it reads, made for the slow DVD drives of 2008. On leaves that pause out.",
     kOnOff},
    {Page::kDisplay, "Advanced", "fps_limit", "Frame rate limit",
     "An extra limit on top of the game's own 60. Best left unlimited: the game moves one step per frame, so a limit below 60 "
     "slows everything down and one above 60 does nothing. Ignored while Battle frame rate is running.",
     {}, 0, 240, 5, "%.0f fps", Applies::kNow, true, nullptr, nullptr, &LimitNote},
    {Page::kDisplay, "Advanced", "fast_buffer_locks", "Fast effect drawing",
     "On: the game no longer waits for the graphics card when it draws particles and effects, which saves up to 4 ms a frame. "
     "Switch it off only if effects flicker.",
     kOnOff, 0, 0, 0, nullptr, Applies::kNow, true},
    {Page::kDisplay, "Advanced", "unpin_main_thread", "Use any CPU core",
     "The original game stays on the first processor core and stutters when another program is busy there. On: Windows may "
     "move it to a free core.",
     kOnOff, 0, 0, 0, nullptr, Applies::kNow, true},

    // ---- Graphics ----------------------------------------------------------------------------------------------------
    {Page::kGraphics, "Image quality", "post_aa", "Anti-aliasing",
     "Smooths jagged edges in the 3D picture; the HUD and text stay sharp. SMAA is the cleanest (recommended). FXAA is a bit "
     "cheaper and a bit blurrier.",
     kSmoothing},
    {Page::kGraphics, "Image quality", "scene_msaa", "Battle MSAA",
     "Steadier outlines of officers, weapons and buildings when they move. Keep Anti-aliasing on as well. Costs graphics "
     "power and memory: at 4K about 0.2 GB for 2x, 0.4 GB for 4x and 0.8 GB for 8x. Try 4x first.",
     kMsaa, 0, 0, 0, nullptr, Applies::kNow, false, nullptr, nullptr, &MsaaNote},
    {Page::kGraphics, "Image quality", "anisotropy", "Texture filter",
     "Keeps the ground, walls and roads sharp when you look along them. 16x is recommended and costs next to nothing.",
     kFilter},
    {Page::kGraphics, "Shadows", "shadow_scale", "Shadow quality",
     "The resolution of the shadows in battle. 8192 is the sharpest and uses the most graphics memory.", kShadow, 0, 0, 0, nullptr,
     Applies::kStart},
    {Page::kGraphics, "Shadows", "shadow_stable", "Stable shadows",
     "Stops shadows from crawling and shimmering when the camera moves. Shadows close to you get a little softer, so use it "
     "with a shadow quality of 4096 or 8192.",
     kOnOff},
    {Page::kGraphics, "Distance", "draw_distance", "Draw distance",
     "How far buildings and other objects are drawn, and how far ground and hills keep their fine textures. High is about "
     "double the original, Ultra shows buildings up to the horizon and costs the most.",
     kProps, 0, 0, 0, nullptr, Applies::kBattle},
    {Page::kGraphics, "Distance", "crowd_detail", "Crowd detail",
     "How far away soldiers and officers keep their detailed models. In the original all of them get simpler as soon as more "
     "than 20 are in view. Ultra costs the most processor power in big fights.",
     kCrowd, 0, 0, 0, nullptr, Applies::kBattle},
    {Page::kGraphics, "Distance", "fog_scale", "Fog distance",
     "Pushes the haze back so that you see further. x1.00 is the original, x2.00 fits Ultra draw distance. With Original "
     "draw distance, higher values show objects popping up.",
     {}, 1, 3, 0.1f, "x%.2f", Applies::kBattle},
    {Page::kGraphics, "Bloom", "bloom_strength", "Bloom strength",
     "The soft glow around bright places and the flash of a Musou attack. 1.00 is the original, 0 is off. Needs Dynamic "
     "Lighting in the game's own graphics options.",
     {}, 0, 2, 0.05f, "%.2f", Applies::kNow, false, &NeedsAddon},
    {Page::kGraphics, "Bloom", "bloom_threshold", "Bloom threshold",
     "How bright a place must be before it glows. 0 is the original, where much of the picture glows. From 0.30 to 0.50 only "
     "highlights glow and the picture gets clearer.",
     {}, 0, 0.8f, 0.05f, "+%.2f", Applies::kNow, false, &NeedsAddon},
    {Page::kGraphics, "Movies", "movie_filter", "Movie upscaling",
     "The movies were made in a low resolution. FSR 1 gives them cleaner edges on a big screen (recommended).", kMovie},
    {Page::kGraphics, "Movies", "movie_sharpness", "Movie sharpness",
     "How strongly FSR 1 sharpens the movies. High values also bring out the noise in them.", {}, 0, 1, 0.05f, "%.2f",
     Applies::kNow, false, &NeedsFsr},
    {Page::kGraphics, "HDR", "hdr_enabled", "HDR",
     "Brighter highlights and richer colours on an HDR display. HDR must also be on in Windows: Settings > System > Display.",
     kOnOff, 0, 0, 0, nullptr, Applies::kNow, false, &NeedsAddon},
    {Page::kGraphics, "HDR", "hdr_peak_nits", "Peak brightness",
     "The brightest your display can show. Take the value from the Windows HDR Calibration app or from its HDR rating "
     "(DisplayHDR 1000 means 1000 nits). Most displays: 400 to 1500. Up to 4000 is for TVs with dynamic tone mapping.",
     {}, 400, 4000, 50, "%.0f nits", Applies::kNow, false, &NeedsHdr},
    {Page::kGraphics, "HDR", "hdr_paper_white_nits", "Paper white",
     "How bright the whole picture, the HUD and this menu are. 203 nits suits a dim room; go higher in a bright one.", {}, 80,
     500, 5, "%.0f nits", Applies::kNow, false, &NeedsHdr},
    {Page::kGraphics, "HDR", "hdr_highlight_strength", "Highlights",
     "How far sunlit places may rise above paper white. 0 clips them as without HDR, higher values shine more.", {}, 0, 3,
     0.05f, "%.2f", Applies::kNow, false, &NeedsHdr},

    // ---- Gameplay ----------------------------------------------------------------------------------------------------
    {Page::kGameplay, "Battle", "renbu_mode", "Renbu rank",
     "Always highest: your Renbu rank stays at the highest one your officer has learned, from the start of every battle, and "
     "never drops. Original: hits build it up, it runs out, and it falls when you are hit. Other officers do not "
     "change.",
     kRenbu},
    {Page::kGameplay, "Battle", "keep_life_bars", "Names and life bars",
     "In the original game Back / View (Share or Create on PlayStation) hides the names and life bars above officers until "
     "the next battle, which happens easily by accident. Always on: they stay. Button: as in the original.",
     kBars},
    {Page::kGameplay, "Auras of your officer", "renbu_aura", "Renbu aura",
     "The smoke around your officer at Renbu rank 1 to 3. Enhanced is the same smoke in four times the resolution; if it was "
     "off when the game started, it comes with the next battle.",
     kRenbuAura},
    {Page::kGameplay, "Auras of your officer", "musou_glow", "Full Musou glow",
     "The blue glow around your officer while the Musou gauge is full. The gauge and its sound stay when it is off.", kGlow},
    {Page::kGameplay, "Auras of your officer", "tome_aura", "Tome aura",
     "Your officer burns like an enraged enemy while the special attack of a Tome runs: level 3 as Lu Bu at Hu Lao Gate, "
     "level 2 as Xiahou Yuan at Tong Gate. Always: during the whole battle. It is only a look and gives no strength.",
     kTome},
    {Page::kGameplay, "Evolved outfits", "evolved_aura", "Aura",
     "What surrounds an evolved officer in battle, as in Strikeforce. Lightning: sparks run over the body. Flames: burning "
     "energy wraps the whole body and trails behind it. It is only a look and gives no strength. Every officer has their own "
     "colours. Orochi and Orochi X have it in every outfit.",
     kEvolved, 0, 0, 0, nullptr, Applies::kNow, false, &NeedsWearer},
    {Page::kGameplay, "Evolved outfits", "evolved_aura_when", "Aura shows",
     "Always: during the whole battle. Full Musou or Tome: the aura comes when your Musou gauge is full, stays through the "
     "Musou attack, and burns while the special attack of a Tome runs.",
     kWhen, 0, 0, 0, nullptr, Applies::kNow, false, &NeedsAura},
    {Page::kGameplay, "Voices", "voice_language", "Voice language",
     "Japanese: the original cast, in dialogue and in battle. The launcher installs them (English is used without "
     "them). Subtitles, and lines your Japanese copy does not have, stay English. Added officers use their "
     "own voice in this language, or in the other one when only that is installed.",
     kVoices, 0, 0, 0, nullptr, Applies::kStart},

    // ---- Controls ----------------------------------------------------------------------------------------------------
    {Page::kControls, "Controller", "prompt_style", "Button icons",
     "The buttons shown in the game and in this menu. Automatic follows the controller or keyboard you used last "
     "(recommended).",
     kPrompts},
    {Page::kControls, "Controller", "console_layout", "Battle buttons",
     "Console: A / Cross jumps and B / Circle is Musou, as on PlayStation 2 and Xbox 360. PC original swaps the two. Menus "
     "confirm with A / Cross either way.",
     kButtons},
    {Page::kControls, "Controller", "stick_deadzone", "Stick dead zone",
     "How far a stick must move before it counts. Raise it if your officer walks or the camera turns on its own.", {}, 0,
     0.4f, 0.01f, "%.2f"},
    {Page::kControls, "This menu", "menu_position", "Menu position",
     "Left and Right dock the menu to that side, with the battle beside it. Centre puts it in the middle of the screen.",
     kPosition},
    {Page::kControls, "This menu", "menu_pause", "Pause the battle",
     "Holds the battle while this menu is open. New, and not yet tested with the HDR add-on: switch it off again if "
     "something looks wrong.",
     kOnOff},
};

}  // namespace

std::span<const Item> Items() { return kItems; }

namespace {
// The lines of the start message as sentences.
std::string Sentences(const std::string& lines) {
  std::string out;
  for (const char c : lines) {
    if (c != '\n') out += c;
    else out += out.ends_with(':') || out.ends_with(',') ? " " : ". ";
  }
  return out + ".";
}

std::string Where(const game::Challenge& c) {
  std::string battle = c.stage;
  if (const size_t comma = battle.find(", "); comma != battle.npos) battle.replace(comma, 2, ", side: ");
  return battle;
}

// One row of the page: every way to the same reward. Some officers have a second battle for players without the PS2
// stages, it comes after the PS2 one. A horse may have several officers, all with the same conditions.
Challenge Describe(const std::vector<const game::Challenge*>& ways) {
  const game::Challenge& c = *ways[0];
  Challenge out = {c.horse ? "True king horses" : "Mythic weapons", c.name, c.stage};
  out.foot = "In Musou Mode and Free Mode.";
  const std::string conditions = "Master or Chaos. " + Sentences(game::Conditions(c));
  if (c.horse) {
    struct Rider { std::string name, battles; };
    std::vector<Rider> riders;
    for (const game::Challenge* w : ways) {
      if (!riders.empty() && riders.back().name == w->name) riders.back().battles += ", or " + Where(*w);
      else riders.push_back({w->name, Where(*w)});
    }
    out.name = out.officer = game::TrueHorseName(c.horse);
    std::string who;
    for (size_t i = 0; i < riders.size(); ++i) {
      const char* join = i == 0 ? "" : i + 1 == riders.size() ? " or " : ", ";
      who += join + riders[i].name + " (" + riders[i].battles + ")";
    }
    out.battle = riders.size() == 1 ? riders[0].name : std::to_string(riders.size()) + " officers";
    out.help = "Play as " + who + ". " + conditions;
    const uint32_t stat = game::OwnedTrueHorse(c.horse);
    const auto horse = [](uint32_t s) { return std::to_string(s) + " in every stat"; };
    out.won = stat >= game::kChaosHorse;
    out.state = out.won ? "Chaos" : stat ? "Master" : "Not yet";
    out.note = out.won ? "You have the strongest one." : stat ? "You have the one of Master. On Chaos: " + horse(game::kChaosHorse) + "."
               : "Not won yet. Master: " + horse(game::kMasterHorse) + ". Chaos: " + horse(game::kChaosHorse) + ".";
    return out;
  }
  const auto weapon = [](const game::MythicStrength& s) {
    return "attack " + std::to_string(s.attack) + ", " + std::to_string(s.attributes) + " attributes";
  };
  out.name = out.officer + ": " + game::MythicWeaponName(c.officer);
  out.help = Where(c) + ". " + conditions;
  if (ways.size() > 1) out.help += " It can also be won in " + Where(*ways[1]) + ", which names its conditions when it begins.";
  const uint32_t attack = game::OwnedMythicAttack(c.officer);
  out.won = attack >= game::kChaosWeapon.attack;
  out.state = out.won ? "Chaos" : attack ? "Master" : "Not yet";
  out.note = out.won ? "You have the strongest one." : attack ? "You have the one of Master. On Chaos: " + weapon(game::kChaosWeapon) + "."
             : "Not won yet. Master: " + weapon(game::kMasterWeapon) + ". Chaos: " + weapon(game::kChaosWeapon) + ".";
  return out;
}
}  // namespace

const std::vector<Challenge>& Challenges(bool now) {
  static std::vector<Challenge> all;
  static ULONGLONG next = 0;
  if (const ULONGLONG t = GetTickCount64(); now || t >= next) {
    next = t + 500;
    std::vector<std::vector<const game::Challenge*>> rewards;
    for (size_t i = 0; i < game::ChallengeCount(); ++i) {
      const game::Challenge& c = game::ChallengeAt(i);
      if (c.scenario > 50 && !game::Ps2ContentActive()) continue;
      if (!*game::MythicWeaponName(c.officer)) continue;  // an added officer who is not installed
      const auto same = std::find_if(rewards.begin(), rewards.end(), [&c](const auto& ways) {
        return ways[0]->horse == c.horse && (c.horse || ways[0]->officer == c.officer);
      });
      if (same != rewards.end()) same->push_back(&c);
      else rewards.push_back({&c});
    }
    all.clear();
    for (const auto& ways : rewards) all.push_back(Describe(ways));
    std::stable_sort(all.begin(), all.end(), [](const Challenge& a, const Challenge& b) {
      const int section = std::string_view(a.section).compare(b.section);
      return section ? section < 0 : a.officer < b.officer;
    });
  }
  return all;
}

Note PageNote(Page page, const DW6OV_Settings& s) {
  if (page == Page::kChallenges) {
    if (!s.challenges) return {"Challenges are switched off, so nothing can be won now. The launcher switches them on: Content > Officers.", true};
    return {"The personal battle of every officer. This page only shows them: play the battle with that officer to win the reward."};
  }
  if (page == Page::kDisplay) {
    // RivaTuner's frame limit counts both presents of an HDR frame (core/pacing.cpp; framerate.md 9.1).
    double limit = 0, fps = 0;
    if (pacing::RtssHoldsGameBelow60(&limit, &fps)) {
      char text[320];
      std::snprintf(text, sizeof(text),
                    "RivaTuner holds the game at %.1f fps, so it runs %.0f%% slow: its limit of %.1f counts every HDR frame "
                    "twice. In RivaTuner add DW6_WIN.exe and set its Framerate limit to 0. This line goes away at the next "
                    "start.",
                    fps, fps < 60 ? 100 * (1 - fps / 60) : 0.0, limit);
      return {text, true};
    }
    return {"The resolution is in the game's own Options > Graphics, up to 5120x2880. Above your display's, it is a very clean "
            "anti-aliasing."};
  }
  if (page == Page::kGraphics)
    return {"The game's own ANTI-ALIASING option stays grey: KOEI switched it off."};
  return {};
}

Note SectionNote(Page page, const char* section, const DW6OV_Settings& s) {
  const std::string_view name = section;
  if (page == Page::kGameplay && name == "Evolved outfits") {
    if (!s.extra_outfits) return {"The extra outfits are switched off, and the evolved outfits belong to them.", true};
    const int n = game::EvolvedOutfits();
    if (n <= 0) return {"No evolved outfit is installed.", true};
    return {"The evolved outfit is number 8 on the outfit button. Installed for " + std::to_string(n) +
            (n == 1 ? " officer." : " officers.")};
  }
  if (page == Page::kGraphics && name == "HDR") {
    if (!gfx::HdrAddonLoaded())
      return {"The HDR add-on is not loaded. Install ReShade with add-on support as d3d9.dll and put "
              "renodx-dynastywarriors6.addon32 next to the game (see README).",
              true};
    if (!gfx::WindowsHdrEnabled(g_window))
      return {"HDR is off in Windows for this display, so the picture is without HDR. Turn on \"Use HDR\" in Settings > System "
              "> Display.",
              true};
  }
  return {};
}

float Value(const Item& item) { return static_cast<float>(config::Value(item.key)); }

float Default(const Item& item) {
  config::Limits limits;
  return config::Find(item.key, &limits) ? static_cast<float>(limits.def) : 0;
}

int Index(const Item& item, float value) {
  for (size_t i = 0; i < item.choices.size(); ++i)
    if (std::fabs(item.choices[i].value - value) < 1e-3f) return static_cast<int>(i);
  return -1;
}

std::string Shown(const Item& item, float value) {
  char text[64];
  if (!item.choices.empty()) {
    if (const int i = Index(item, value); i >= 0) return item.choices[i].name;
    if (item.format) {
      std::snprintf(text, sizeof(text), item.format, value);
      return text;
    }
    // Written into the ini by hand: what the game does with it is the next lower choice.
    const Choice* below = &item.choices.front();
    for (const Choice& c : item.choices)
      if (c.value <= value && (c.value > below->value || below->value > value)) below = &c;
    return below->name;
  }
  if (value == 0 && std::string_view(item.key) == "fps_limit") return "Unlimited";
  std::snprintf(text, sizeof(text), item.format ? item.format : "%.2f", value);
  return text;
}

float Step(const Item& item, float value, int direction, int by) {
  if (!item.choices.empty()) {
    const int n = static_cast<int>(item.choices.size());
    int i = Index(item, value);
    if (i < 0) {  // a value of the player's: to the nearest choice on that side
      for (int k = 0; k < n; ++k)
        if ((direction > 0 ? item.choices[k].value > value : item.choices[k].value < value) &&
            (i < 0 || std::fabs(item.choices[k].value - value) < std::fabs(item.choices[i].value - value)))
          i = k;
      return i < 0 ? value : item.choices[i].value;
    }
    return item.choices[std::clamp(i + direction, 0, n - 1)].value;
  }
  // On the grid of steps, also from a value between two of them.
  const float at = (value - item.min) / item.step, near_ = std::round(at);
  const float from = std::fabs(at - near_) < 0.01f ? near_ : direction > 0 ? std::floor(at) : std::ceil(at);
  return std::clamp(item.min + (from + static_cast<float>(direction * by)) * item.step, item.min, item.max);
}

const char* When(Applies applies) {
  switch (applies) {
    case Applies::kBattle: return "From the next battle.";
    case Applies::kStart: return "From the next start of the game.";
    case Applies::kScreen: return "From the next start, or when you change the resolution.";
    default: return "Applies at once.";
  }
}

const char* Tag(Applies applies) {
  switch (applies) {
    case Applies::kBattle: return "next battle";
    case Applies::kStart:
    case Applies::kScreen: return "next start";
    default: return nullptr;
  }
}

}  // namespace dw6::menu
