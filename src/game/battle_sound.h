#pragma once
// A battle's sound loading that cannot take the game down (docs/engine_fixes.md 3.10).

namespace dw6::game {

// Call after the officers are installed (slot42_voice.cpp). On a mismatch nothing is changed.
bool InstallBattleSound();

}  // namespace dw6::game
