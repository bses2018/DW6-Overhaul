#pragma once
// How a weapon of a WeaponData group (row / 3) leaves its trail and where extra reach goes.
//
// The exe knows by number that group 16 (Lu Bu's) has a blade at both ends and that group 39 (Xiao Qiao's) are fans, and
// that 1, 2, 13, 15 and 38 (Dian Wei, Sima Yi, Zhuge Liang, Diao Chan, Zhen Ji) have joints: a chain, threads, a whip.
// Group 7 (Sun Shang Xiang's) is the bow whose arrows become a fan with each rank of the Renbu.
// Another weapon in such a group, or such a weapon in another group, needs those places to ask a table instead.
// Nothing is patched as long as nobody differs from the exe.

namespace dw6::game {

enum class WeaponKind : unsigned char {
  kStock,    // what the exe does for the number of the group
  kPlain,    // one end
  kTwoEnds,  // held in the middle: a trail and half of the extra reach at each end
  kFans,     // the wide trail
};

// Whether the code of the exe that knows this group is the expected one. If not, another weapon must not go into it: the
// game would look for joints that such a weapon does not have.
bool CanChangeWeaponKind(int group);
// Before or after InstallWeaponKinds.
void SetWeaponKind(int group, WeaponKind kind);
// Writes what the groups set so far need. May be called again after more were set. False: the code is not the expected
// one, and those weapons look like the usual ones of their group.
bool InstallWeaponKinds();

}  // namespace dw6::game
