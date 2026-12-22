// Host test for src/game/sel_wheel.h: random-walks the select ring the way the
// game drives it (vanilla moves +0xBC by +-1 mod 5, the DLL steps the wheel,
// the pending slot is written mid-rotation) and checks the window invariant.
//   cmake --build build/x86 --config Release --target sel_wheel_test
//   build\x86\Release\sel_wheel_test.exe   (exit code 0 = pass)
#include <cstdio>
#include <cstdlib>
#include <random>

#include "game/sel_wheel.h"

using namespace dw6::game::wheel;

namespace {

int g_failures = 0;
#define CHECK(c, ...)                         \
  do {                                        \
    if (!(c)) {                               \
      std::printf("FAIL %s: ", #c);           \
      std::printf(__VA_ARGS__);               \
      std::printf("\n");                      \
      if (++g_failures > 20) std::exit(1);    \
    }                                         \
  } while (0)

// Idle invariant: rows[(s+d)%5] == list[(p+d)%m] for d = -2..2, all distinct.
void CheckIdle(const Wheel& w, const int* rows, const char* what) {
  for (int d = -2; d <= 2; ++d)
    CHECK(rows[Mod(w.s + d, kSlots)] == w.list[Mod(w.p + d, w.m)], "%s m=%d p=%d s=%d d=%d", what, w.m, w.p, w.s, d);
  for (int a = 0; a < kSlots; ++a) {
    CHECK(IndexOf(w, rows[a]) >= 0, "%s slot %d holds row %d not in list", what, a, rows[a]);
    for (int b = a + 1; b < kSlots; ++b) CHECK(rows[a] != rows[b], "%s slots %d,%d both row %d", what, a, b, rows[a]);
  }
}

Wheel Make(int m) {
  Wheel w;
  w.m = m;
  for (int i = 0; i < m; ++i) w.list[i] = (i < 5 ? i * 3 : 18 + i);  // vanilla-ish ids, then 23, 24
  return w;
}

// One step as the game does it: vanilla moves the slot, SelStep steps, and the
// pending write lands before the next step (SelTick at frame 6, or the next
// SelStep; input only runs while the ring is idle, so the commit timing does
// not change what the next step sees). Returns the slot that changed.
int GameStep(Wheel& w, int* rows, int& slot, int dir) {
  int before[kSlots];
  for (int i = 0; i < kSlots; ++i) before[i] = rows[i];
  slot = Mod(slot + dir, kSlots);  // vanilla: sel = (sel +- 1) mod n, n = 5
  const Pending pend = Step(w, rows, slot, dir);
  CHECK(pend.on, "step from expected slot must not resync");
  // The slot being rewritten is never the front or its neighbours.
  CHECK(Mod(pend.slot - w.s, kSlots) == Mod(2 * dir, kSlots), "pending slot %d, front %d, dir %d", pend.slot, w.s, dir);
  rows[pend.slot] = pend.row;
  int changed = -1, nchanged = 0;
  for (int i = 0; i < kSlots; ++i)
    if (rows[i] != before[i]) changed = i, ++nchanged;
  CHECK(nchanged == 1, "%d slots changed in one step (m=%d)", nchanged, w.m);
  return changed;
}

}  // namespace

int main() {
  std::mt19937 rng(12345);
  for (int m = 6; m <= kMaxList; ++m) {
    for (int start = 0; start < m; ++start) {
      for (int s0 = 0; s0 < kSlots; ++s0) {
        Wheel w = Make(m);
        int rows[kSlots] = {0x11, 0x11, 0x11, 0x11, 0x11};
        w.p = start;
        w.s = s0;
        Fill(w, rows);
        CheckIdle(w, rows, "fill");
        int slot = s0;

        // m steps one way returns to the start; each story comes to the front once.
        for (int dir : {1, -1}) {
          bool seen[kMaxList] = {};
          const int p0 = w.p;
          int r0[kSlots];
          for (int i = 0; i < kSlots; ++i) r0[i] = rows[i];
          for (int k = 0; k < m; ++k) {
            GameStep(w, rows, slot, dir);
            CheckIdle(w, rows, "walk");
            seen[w.p] = true;
            CHECK(rows[slot] == w.list[w.p], "front slot shows the front story");
          }
          CHECK(w.p == p0, "m steps return to p0 (m=%d dir=%d)", m, dir);
          for (int i = 0; i < m; ++i) CHECK(seen[i], "story %d never in front (m=%d dir=%d)", i, m, dir);
          // Physical ring moved m steps: slots rotate, contents match the start
          // only up to rotation; check the visible set is the same.
          for (int i = 0; i < kSlots; ++i) {
            bool found = false;
            for (int j = 0; j < kSlots; ++j) found |= rows[j] == r0[i];
            CHECK(found, "visible set after a full cycle (m=%d)", m);
          }
        }

        // Random walk.
        for (int k = 0; k < 4000; ++k) {
          const int dir = (rng() & 1) ? 1 : -1;
          GameStep(w, rows, slot, dir);
          CheckIdle(w, rows, "random");
        }

        // Resync: something moved +0xBC by 2. The window is rebuilt around the
        // row now in that slot.
        slot = Mod(slot + 2, kSlots);
        const int front_row = rows[slot];
        const Pending pend = Step(w, rows, slot, 1);
        CHECK(!pend.on, "resync has no pending write");
        CHECK(w.list[w.p] == front_row && w.s == slot, "resync keeps the row in front");
        CheckIdle(w, rows, "resync");
      }
    }
  }
  // m <= 5 is never windowed.
  for (int m = 0; m <= kSlots; ++m) CHECK(!Windowed(Make(m)), "m=%d must not be windowed", m);
  CHECK(Windowed(Make(6)) && Windowed(Make(7)), "m=6,7 windowed");

  std::printf("%s (%d failures)\n", g_failures ? "FAIL" : "PASS", g_failures);
  return g_failures ? 1 : 0;
}
