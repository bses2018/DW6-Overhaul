#pragma once

struct IDirect3DDevice9;

namespace dw6::gfx {
// Patch DW6_WIN.exe's imports of d3d9!Direct3DCreate9 and the user32 window
// functions. Safe to call from DllMain (no LoadLibrary).
void InstallD3D9Hooks();

// The RenoDX HDR addon (built from src/hdr). ReShade loads it by file name.
inline constexpr wchar_t kHdrAddonFile[] = L"renodx-dynastywarriors6.addon32";

// True when the addon file sits in the game folder. Checked before the device
// exists, when the module may not be loaded yet. The addon presents through a
// D3D11 flip swap chain, so exclusive fullscreen and our MSAA upgrade are
// skipped while it is installed.
bool HdrAddonInstalled();

// HDR add-on, one present per frame ([Display] hdr_single_present, ini only; framerate.md 9.7).
// The add-on reports each ReShade present event through DW6OV_OnAddonPresent: api 9 = the game's
// D3D9 swap chain (native_device = the IDirect3DDevice9 under ReShade's wrapper), 11 = the D3D11
// swap chain that is shown.
void OnAddonPresent(int api, void* native_device);
// A third code through the same export (framerate.md 10): native_device is the D3D11 swap chain
// (IDXGISwapChain*), sent at its present event; the core reads its frame statistics for the log.
inline constexpr int kAddonApiSwapChain = 1011;
// The main loop's update is done, the limiter follows (pacing::Mark; game thread). With
// [Display] hdr_sync_handoff=2 the D3D9 queue is flushed here.
void OnUpdateDone();
// Presents the OS (and RivaTuner) sees per game frame: 2 with the HDR add-on, 1 without it or
// while the host D3D9 Present is being skipped.
int PresentsPerFrame();

// SetSamplerState below the forced-anisotropy hook, for the overhaul's own
// post passes that need exact bilinear or point filtering (post_aa.cpp).
long SetSamplerStateDirect(IDirect3DDevice9* dev, unsigned long sampler, unsigned long type,
                           unsigned long value);
}  // namespace dw6::gfx
