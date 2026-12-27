// Tests of planned features ([Tests] in the ini, "Tests" on the menu's Gameplay page). They let the author judge an
// idea in one battle before it is built properly: all off by default.
// test_true_horse and test_mythic_weapon are in challenges.cpp: they give a real horse and a real weapon, which are saved.
// test_orochi_chain is a loose file (loose_files.cpp) with a small hook (test_orochi.cpp).
#include "game/game.h"

namespace dw6::game {

void InstallFeatureTests() {
  InstallTestOrochi();
}

}  // namespace dw6::game
