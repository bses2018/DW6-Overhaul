#pragma once
#include <dinput.h>

namespace dw6::input {

// GUID of virtual pad `slot` (0..3).
const GUID& VirtualPadGuid(int slot);
// Returns slot for a virtual pad GUID, or -1.
int VirtualPadSlot(REFGUID guid);
// Fill a DIDEVICEINSTANCEA describing virtual pad `slot`.
void DescribeVirtualPad(int slot, DIDEVICEINSTANCEA* out);
// Create the COM object implementing IDirectInputDevice8A for `slot`.
IDirectInputDevice8A* CreateVirtualPad(int slot);

}  // namespace dw6::input
