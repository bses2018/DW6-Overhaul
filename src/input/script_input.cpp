// Scripted pad input for automated testing.
//
// Drop a text file at <game>\dw6ov_input.txt. It is read once, deleted, and
// played back on pad slot 0 (merged with any real pad). One command per line:
//   A 120            press A (B X Y LB RB BACK START LS RS UP DOWN LEFT RIGHT) for 120 ms;
//                    chords join with +, e.g. BACK+START 200
//   LT 200 / RT 200  pull a trigger
//   STICK lx ly 500  hold the left stick (-1..1, +y = down) for 500 ms
//   RSTICK rx ry 500 hold the right stick
//   WAIT 1000        idle
// Lines starting with # are ignored. Commands run back to back with a 60 ms gap.
#include "input/script_input.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>

#include "core/config.h"
#include "core/log.h"

namespace dw6::script_input {
namespace {

std::mutex g_mutex;
gamepad::State g_state;  // what is currently injected
std::atomic<bool> g_active{false};
std::thread g_thread;

uint32_t ButtonBit(const std::string& n);

// "A", or a chord such as "BACK+START".
uint32_t Buttons(const std::string& n) {
  uint32_t bits = 0;
  size_t start = 0;
  while (start <= n.size()) {
    const size_t plus = n.find('+', start);
    const uint32_t b = ButtonBit(n.substr(start, plus == std::string::npos ? std::string::npos : plus - start));
    if (!b) return 0;
    bits |= b;
    if (plus == std::string::npos) break;
    start = plus + 1;
  }
  return bits;
}

uint32_t ButtonBit(const std::string& n) {
  struct {
    const char* name;
    uint32_t bit;
  } static const kMap[] = {
      {"A", gamepad::kA},       {"B", gamepad::kB},         {"X", gamepad::kX},       {"Y", gamepad::kY},
      {"LB", gamepad::kLB},     {"RB", gamepad::kRB},       {"BACK", gamepad::kBack}, {"START", gamepad::kStart},
      {"LS", gamepad::kLS},     {"RS", gamepad::kRS},       {"UP", gamepad::kUp},     {"DOWN", gamepad::kDown},
      {"LEFT", gamepad::kLeft}, {"RIGHT", gamepad::kRight},
  };
  for (const auto& m : kMap)
    if (n == m.name) return m.bit;
  return 0;
}

void Set(const gamepad::State& s) {
  std::lock_guard lock(g_mutex);
  g_state = s;
}

void Run(const std::string& script) {
  std::istringstream in(script);
  std::string line;
  while (std::getline(in, line)) {
    if (line.empty() || line[0] == '#') continue;
    std::istringstream ls(line);
    std::string cmd;
    ls >> cmd;
    for (auto& c : cmd) c = static_cast<char>(toupper(static_cast<unsigned char>(c)));
    gamepad::State s;
    s.connected = true;
    int ms = 0;
    if (cmd == "SET") {  // SET <ini key> <value>: change a setting mid-script (A/B tests)
      std::string key;
      double value = 0;
      ls >> key >> value;
      LOG("script: SET %s %g -> %d", key.c_str(), value, config::Set(key.c_str(), value) ? 1 : 0);
      continue;
    }
    if (cmd == "WAIT") {
      ls >> ms;
    } else if (cmd == "STICK") {
      ls >> s.lx >> s.ly >> ms;
    } else if (cmd == "RSTICK") {
      ls >> s.rx >> s.ry >> ms;
    } else if (cmd == "LT") {
      s.lt = 1;
      ls >> ms;
    } else if (cmd == "RT") {
      s.rt = 1;
      ls >> ms;
    } else if (uint32_t bit = Buttons(cmd)) {
      s.buttons = bit;
      ls >> ms;
    } else {
      LOG("script: unknown command '%s'", line.c_str());
      continue;
    }
    Set(s);
    Sleep(std::max(ms, 0));
    Set(gamepad::State{});
    Sleep(60);
  }
}

void Thread() {
  const std::wstring path = config::GameDir() + L"dw6ov_input.txt";
  while (g_active) {
    if (GetFileAttributesW(path.c_str()) != INVALID_FILE_ATTRIBUTES) {
      std::ifstream f(path);
      std::stringstream ss;
      ss << f.rdbuf();
      f.close();
      DeleteFileW(path.c_str());
      LOG("script: running %zu bytes of pad input", ss.str().size());
      Run(ss.str());
      LOG("script: done");
    }
    Sleep(100);
  }
}

}  // namespace

void Start() {
  if (g_active.exchange(true)) return;
  g_thread = std::thread(Thread);
  g_thread.detach();
}

void Merge(gamepad::State* s) {
  std::lock_guard lock(g_mutex);
  if (!g_state.connected) return;
  s->connected = true;
  s->buttons |= g_state.buttons;
  if (g_state.lx || g_state.ly) {
    s->lx = g_state.lx;
    s->ly = g_state.ly;
  }
  if (g_state.rx || g_state.ry) {
    s->rx = g_state.rx;
    s->ry = g_state.ry;
  }
  s->lt = std::max(s->lt, g_state.lt);
  s->rt = std::max(s->rt, g_state.rt);
}

}  // namespace dw6::script_input
