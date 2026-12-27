#pragma once
// PS2 content engine extension (new Musou rows 18-23, scenarios 51-63, movie
// ids >= 0xC1, PS2 starting roster, save_ps2.dat side save).
//
// TODO(ps2content): UNWIRED. Not listed in CMakeLists.txt and not called from
// dllmain.cpp. Design and patch list: docs/re/engine_extension.md. Needs the
// loose_files virtual-file API declared in ps2content.cpp before it can link.

#include <cstdint>
#include <string>

namespace dw6::game {

// Verifies every patch site (bytes read from DW6_WIN.exe, see the doc) and
// applies all of them, or none if any site differs. Must run before the game
// opens LINKDATA_UK.BIN (the scenario files are registered as virtual entries)
// and before the first save load.
void InstallPs2Content();

// Save hooks owned by roster.cpp call these (no-ops until PS2 content is active).
void Ps2OnNewSave(uint8_t* save);
void Ps2OnSaveLoaded(uint8_t* live);

bool Ps2ContentActive();
// The music pack of 43 streams is in use: tracks 40-42 exist and may be asked for.
bool Ps2MusicPackActive();
// For slot42.cpp: the hooks of the PS2 content that the added officers need, on their own when [Content] ps2_content is 0.
// True if they are in place, also as part of the PS2 content. False: nothing was patched, or see the log.
bool InstallOfficerSites();
// roster.cpp's three save hooks (new save, both staging -> live copies) are in place.
bool SaveHooksInstalled();

// A file next to save.dat, "" if the folder is unknown; CRC32 as the files there use it.
std::wstring SaveFolderFile(const wchar_t* name);
uint32_t SaveCrc32(const void* data, size_t n);

}  // namespace dw6::game
