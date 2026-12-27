#pragma once
// The animation of the transformation in battle ([Content] transform = 3; docs/re/more_outfits.md 13.13).

#include <cstddef>
#include <cstdint>
#include <vector>

namespace dw6::game {

constexpr int kTransformFrames = 90;       // of 60 a second
constexpr int kTransformChangeFrame = 37;  // the arms fly open: here the body changes

// The clip for an officer who stands as in `stance` (a G1A file, clip 0 of his motion set). Empty if it is no such file.
std::vector<uint8_t> MakeTransformClip(const uint8_t* stance, size_t size);

}  // namespace dw6::game
