#pragma once
// The auras of the evolved outfit ([Quality] evolved_aura, evolved_aura.cpp; docs/re/renbu_musou.md 3.3,
// docs/re/evolved_glow.md).

#include <cstdint>
#include <string>

namespace dw6::game {

// Is this action (actor+0x58) part of a Musou attack? docs/re/import_orochi.md 2.3: long, short, on a horse, and the
// poses before them.
constexpr bool MusouAttack(int action) {
  return (action >= 0x185 && action <= 0x191) || action == 0x194 || (action >= 0x198 && action <= 0x19A) ||
         action == 0x1A4 || action == 0x1A5 || (action >= 0x1C1 && action <= 0x1C6);
}

// The same, asked tick by tick for one officer. The moveset sets and the added officers have the last blow of a Musou in
// free places behind it (0x1C7-0x1CE, one after the other), which other moves use too: there it counts only when it
// comes out of the attack.
struct MusouWatch {
  int last = -1;
  bool on = false;
  constexpr bool Step(int action) {
    if (action != last) on = MusouAttack(action) || (on && action >= 0x1C0 && action <= 0x1DE);
    last = action;
    return on;
  }
};

struct AuraColour {
  uint8_t r = 255, g = 255, b = 255;
  uint8_t strength = 100;          // percent of the stock opacity, 10-100
  uint32_t flame = 0;              // 0xRRGGBB: the energy flames away from the body; 0: made from the colour above
  uint32_t lightning = 0;          // 0xRRGGBB: the lightning; 0: the colour above
  uint8_t lightning_strength = 0;  // 10-100; 0: the strength above
};

// Reads the text of an aura.txt. Null if all is well, else what is wrong; `out` is untouched then.
const char* ParseAura(const char* text, size_t size, AuraColour& out);

// True while this actor is a living human player in the evolved outfit (Orochi and Orochi X: in any), the setting has the lightning (slot type 12) and
// evolved_aura_when lets it show.
bool EvolvedAuraWanted(const uint8_t* actor);
// The energy flames (gfx/aura_glow.cpp) of player 0 or 1 in view 0 or 1, while the scene is drawn: what is drawn now, with
// the frame interpolation in it. False: this player has none.
struct EvolvedGlow {
  uintptr_t object;    // the player's own body as the list of draws has it (the model object, instance+0x30)
  float hips[3];
  uintptr_t horse;     // the same for the horse under them, or 0
  float feet;          // height of the ground: the root bone, on horseback that of the horse
  float eye[3];
  float viewproj[16];  // row vectors
  float visible;       // 0..1, below 1 while the game fades the body near the camera
  float level;         // 0..1, below 1 while the flames come or go (evolved_aura_when)
  AuraColour colour;
};
bool EvolvedGlowPlayer(int player, int view, EvolvedGlow& out);
// False if this actor's open slot of type 12 shows the wrong one of the two auras (the setting has changed, a Tome
// keeps the slot open, ...). The slot then closes, and the next one gets the right colours.
bool EvolvedAuraFits(const uint8_t* actor);
// Once per frame and player: gives instances that are free again their stock looks back.
void EvolvedAuraFrame();

}  // namespace dw6::game
