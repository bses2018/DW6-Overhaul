#define DW6OV_BUILDING_CORE
#include "core/config.h"
#include "dw6ov_api.h"
#include "gfx/d3d9_hooks.h"

extern "C" {

uint32_t __cdecl DW6OV_GetApiVersion(void) { return DW6OV_API_VERSION; }

const DW6OV_Settings* __cdecl DW6OV_GetSettings(void) { return &dw6::config::Get(); }

int __cdecl DW6OV_SetSetting(const char* key, double value) {
  if (!key || !dw6::config::Set(key, value)) return 0;
  dw6::config::Save();
  return 1;
}

void __cdecl DW6OV_OnAddonPresent(int api, void* native_device) { dw6::gfx::OnAddonPresent(api, native_device); }

}  // extern "C"
