#pragma once
#include <windows.h>

namespace dw6::gfx {

bool HdrAddonLoaded();  // running, not only installed

// Windows' own HDR switch for the monitor this window is on, looked up at most once a second. The HDR add-on needs it and
// shows the picture without HDR while it is off.
bool WindowsHdrEnabled(HWND window);

}  // namespace dw6::gfx
