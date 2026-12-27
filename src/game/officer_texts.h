#pragma once
// Descriptions of the added officers for the loading screen.

namespace dw6::game {

const char* OfficerText(int officer);  // "Name\nText", null for an officer of the game
bool InstallOfficerTexts();            // on a mismatch nothing is changed

}  // namespace dw6::game
