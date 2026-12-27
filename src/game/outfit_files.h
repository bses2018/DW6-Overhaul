#pragma once
// A body and its textures from mods\outfits\<officer, 2 digits>\<slot>\ (docs/re/more_outfits.md), or from the folder of
// an added officer.

#include <cstdint>
#include <memory>
#include <string>

namespace dw6::game {

struct OutfitFile {
  std::unique_ptr<uint8_t[]> data;
  uint32_t size = 0;
};
struct OutfitFiles {
  OutfitFile body, texture;  // body.g1m, texture.g1t
};

// Null if the game can use the two files together, else what is wrong. The game itself checks nothing: a cut-off file
// or a number out of range makes it read or write past the end of its memory.
// `base_joints`: how many joints the moves drive, before those of cloth and strings.
constexpr uint32_t kOfficerJoints = 128, kHorseJoints = 40;
const char* CheckOutfit(const uint8_t* body, uint32_t body_size, const uint8_t* texture, uint32_t texture_size,
                        uint32_t base_joints = kOfficerJoints);

// Reads and checks both files. Null if all is well, else what is wrong.
const char* ReadOutfit(const std::wstring& folder, OutfitFiles& out, uint32_t base_joints = kOfficerJoints);

}  // namespace dw6::game
