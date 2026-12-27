#pragma once
// The menu's "Restart the game": a second copy of the game is started, waits until this one has ended, and goes on.
#include <windows.h>

namespace dw6::restart {

// First thing in the DLL: if this copy was started by Start(), waits for the other one to end. The game itself only looks
// for the window of another copy (0x408D90) and leaves when there is one, so this has to come before its own code.
void WaitForOther();
// Starts the second copy. False: it could not be started, and nothing has changed.
bool Start();
// Ends the game as it does after "Yes" to its own "Quit to Windows?" (0x407C90, WM_CLOSE), without asking. For the thread of
// the window only.
void Quit(HWND window);

}  // namespace dw6::restart
