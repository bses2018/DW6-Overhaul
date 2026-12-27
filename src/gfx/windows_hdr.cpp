#include "gfx/windows_hdr.h"

#include <cwchar>
#include <vector>

#include "gfx/d3d9_hooks.h"

namespace dw6::gfx {
namespace {

bool Look(HWND window) {
  MONITORINFOEXW mi = {};
  mi.cbSize = sizeof(mi);
  if (!GetMonitorInfoW(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &mi)) return false;
  UINT32 path_count = 0, mode_count = 0;
  if (GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, &path_count, &mode_count) != ERROR_SUCCESS) return false;
  std::vector<DISPLAYCONFIG_PATH_INFO> paths(path_count);
  std::vector<DISPLAYCONFIG_MODE_INFO> modes(mode_count);
  if (QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, &path_count, paths.data(), &mode_count, modes.data(), nullptr) !=
      ERROR_SUCCESS)
    return false;
  for (UINT32 i = 0; i < path_count; ++i) {
    DISPLAYCONFIG_SOURCE_DEVICE_NAME source = {};
    source.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME;
    source.header.size = sizeof(source);
    source.header.adapterId = paths[i].sourceInfo.adapterId;
    source.header.id = paths[i].sourceInfo.id;
    if (DisplayConfigGetDeviceInfo(&source.header) != ERROR_SUCCESS) continue;
    if (std::wcscmp(source.viewGdiDeviceName, mi.szDevice) != 0) continue;
    DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO color = {};
    color.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_ADVANCED_COLOR_INFO;
    color.header.size = sizeof(color);
    color.header.adapterId = paths[i].targetInfo.adapterId;
    color.header.id = paths[i].targetInfo.id;
    return DisplayConfigGetDeviceInfo(&color.header) == ERROR_SUCCESS && color.advancedColorSupported &&
           color.advancedColorEnabled;
  }
  return false;
}

}  // namespace

bool HdrAddonLoaded() { return GetModuleHandleW(kHdrAddonFile) != nullptr; }

bool WindowsHdrEnabled(HWND window) {
  static bool enabled = false;
  static DWORD last_check = 0;
  const DWORD now = GetTickCount();
  if (last_check == 0 || now - last_check >= 1000) last_check = now, enabled = Look(window);
  return enabled;
}

}  // namespace dw6::gfx
