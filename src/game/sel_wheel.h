// Musou select ring, "5 visible of m" (docs/re/story_select.md, design A).
//
// The vanilla ring has 5 physical slots (+0x54[col][5], +0xBC[col] = front
// slot). A kingdom with m = 6 or 7 stories keeps those 5 slots; this holds the
// full list and, on every step, rewrites the one slot that passes the back of
// the ring so that, when idle:
//     rows[(s + d) mod 5] == list[(p + d) mod m]   for d = -2..2
//
// Pure logic on plain ints: no game memory, so tests/sel_wheel_test.cpp can
// compile and random-walk the same code on the host.
#pragma once

namespace dw6::game::wheel {

constexpr int kSlots = 5;
constexpr int kMaxList = 7;

struct Wheel {
  int m = 0;               // stories in the list; the window is used only when m > kSlots
  int list[kMaxList] = {};  // row ids, vanilla order then new rows
  int p = 0;               // list index of the front story
  int s = 0;               // physical slot of the front story
};

// One slot write deferred to the middle of the rotation (frame 7 = 180 deg).
struct Pending {
  bool on = false;
  int slot = 0;
  int row = 0;
};

inline int Mod(int a, int n) {
  a %= n;
  return a < 0 ? a + n : a;
}

inline int IndexOf(const Wheel& w, int row) {
  for (int i = 0; i < w.m; ++i)
    if (w.list[i] == row) return i;
  return -1;
}

inline bool Windowed(const Wheel& w) { return w.m > kSlots && w.m <= kMaxList; }

// Writes all 5 slots from (p, s).
inline void Fill(const Wheel& w, int* rows) {
  for (int d = -2; d <= 2; ++d) rows[Mod(w.s + d, kSlots)] = w.list[Mod(w.p + d, w.m)];
}

// The ring has moved its front to new_slot (dir +1 = next, -1 = prev); vanilla
// has already stored new_slot in +0xBC. Returns the slot write to make once the
// rotation passes its midpoint. If new_slot is not the expected neighbour
// (something else changed +0xBC), the window is rebuilt around the row now in
// front and no write is pending.
inline Pending Step(Wheel& w, int* rows, int new_slot, int dir) {
  if (new_slot == Mod(w.s + dir, kSlots)) {
    w.s = new_slot;
    w.p = Mod(w.p + dir, w.m);
    return {true, Mod(w.s + 2 * dir, kSlots), w.list[Mod(w.p + 2 * dir, w.m)]};
  }
  const int i = IndexOf(w, rows[Mod(new_slot, kSlots)]);
  w.s = Mod(new_slot, kSlots);
  w.p = i < 0 ? 0 : i;
  Fill(w, rows);
  return {};
}

}  // namespace dw6::game::wheel
