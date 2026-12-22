#pragma once
#include "input/gamepad.h"

// Scripted pad input for automated testing (see script_input.cpp).
namespace dw6::script_input {

void Start();
// Merge the injected state into pad slot 0's state.
void Merge(gamepad::State* s);

}  // namespace dw6::script_input
