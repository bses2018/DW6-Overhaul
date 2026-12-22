// A DirectInput 8 device backed by an SDL3 gamepad.
//
// It presents itself exactly like Microsoft's legacy DirectInput driver for an
// Xbox 360 pad ("Controller (XBOX 360 For Windows)"), because DW6_WIN.exe has a
// built-in auto-configuration profile for that name (profile 10 in
// FUN_00611c00). Every SDL-supported controller (DualShock 3/4, DualSense,
// Xbox One/Series, Switch Pro...) is therefore auto-configured by the game.
//
// Layout (matches the 360 DirectInput driver, plus two extra trigger buttons):
//   X/Y   left stick       Rx/Ry  right stick     Z  LT/RT combined (LT -> max)
//   buttons 0..9: A B X Y LB RB Back Start LS RS, 10: LT, 11: RT
//   POV 0: d-pad
// Rumble: the game drives a constant-force effect; we translate it to SDL rumble.
#include "input/virtual_pad.h"

#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>

#include "core/config.h"
#include "core/log.h"
#include "game/game.h"
#include "gfx/overlay.h"
#include "input/gamepad.h"

namespace dw6::input {
namespace {

// {D6E60000-0DW6-...}: arbitrary but stable per slot.
const GUID kPadGuids[gamepad::kMaxPads] = {
    {0xd6e60001, 0x0d06, 0x4f56, {0x80, 0x00, 0x44, 0x57, 0x36, 0x4f, 0x56, 0x01}},
    {0xd6e60002, 0x0d06, 0x4f56, {0x80, 0x00, 0x44, 0x57, 0x36, 0x4f, 0x56, 0x02}},
    {0xd6e60003, 0x0d06, 0x4f56, {0x80, 0x00, 0x44, 0x57, 0x36, 0x4f, 0x56, 0x03}},
    {0xd6e60004, 0x0d06, 0x4f56, {0x80, 0x00, 0x44, 0x57, 0x36, 0x4f, 0x56, 0x04}},
};
// guidProduct of a wired 360 pad: PID 028E, VID 045E, "PIDVID".
const GUID kProduct360 = {0x028e045e, 0x0000, 0x0000, {0x00, 0x00, 0x50, 0x49, 0x44, 0x56, 0x49, 0x44}};
const char kProductName[] = "Controller (XBOX 360 For Windows)";
constexpr DWORD kDevType = DI8DEVTYPE_GAMEPAD | (DI8DEVTYPEGAMEPAD_STANDARD << 8) | DIDEVTYPE_HID;

constexpr int kAxes = 5;
constexpr int kButtons = 12;

struct AxisDesc {
  const GUID* guid;
  DWORD offset;  // DIJOYSTATE2 offset
  const char* name;
};
const AxisDesc kAxisDesc[kAxes] = {
    {&GUID_XAxis, DIJOFS_X, "X Axis"},    {&GUID_YAxis, DIJOFS_Y, "Y Axis"},
    {&GUID_ZAxis, DIJOFS_Z, "Z Axis"},    {&GUID_RxAxis, DIJOFS_RX, "X Rotation"},
    {&GUID_RyAxis, DIJOFS_RY, "Y Rotation"},
};
const char* const kButtonNames[kButtons] = {"Button 0 (A)",     "Button 1 (B)",     "Button 2 (X)",
                                            "Button 3 (Y)",     "Button 4 (LB)",    "Button 5 (RB)",
                                            "Button 6 (Back)",  "Button 7 (Start)", "Button 8 (LS)",
                                            "Button 9 (RS)",    "Button 10 (LT)",   "Button 11 (RT)"};

// Object type ids as the real driver reports them (instance in bits 8..23).
DWORD AxisType(int i) { return DIDFT_ABSAXIS | DIDFT_MAKEINSTANCE(i); }
DWORD ButtonType(int i) { return DIDFT_PSHBUTTON | DIDFT_MAKEINSTANCE(i); }
DWORD PovType() { return DIDFT_POV | DIDFT_MAKEINSTANCE(0); }

// ---- force feedback effect --------------------------------------------------
class Effect final : public IDirectInputEffect {
 public:
  Effect(int slot, REFGUID guid) : slot_(slot), guid_(guid) {}
  HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** out) override {
    if (riid == IID_IUnknown || riid == IID_IDirectInputEffect) {
      *out = this;
      AddRef();
      return S_OK;
    }
    *out = nullptr;
    return E_NOINTERFACE;
  }
  ULONG STDMETHODCALLTYPE AddRef() override { return ++refs_; }
  ULONG STDMETHODCALLTYPE Release() override {
    ULONG r = --refs_;
    if (!r) {
      Stop();
      delete this;
    }
    return r;
  }
  HRESULT STDMETHODCALLTYPE Initialize(HINSTANCE, DWORD, REFGUID) override { return DI_OK; }
  HRESULT STDMETHODCALLTYPE GetEffectGuid(LPGUID g) override {
    *g = guid_;
    return DI_OK;
  }
  HRESULT STDMETHODCALLTYPE GetParameters(LPDIEFFECT, DWORD) override { return DI_OK; }
  HRESULT STDMETHODCALLTYPE SetParameters(LPCDIEFFECT eff, DWORD flags) override {
    if (!eff) return DIERR_INVALIDPARAM;
    if ((flags & DIEP_TYPESPECIFICPARAMS) && eff->lpvTypeSpecificParams && eff->cbTypeSpecificParams >= 4) {
      LONG mag = *static_cast<const LONG*>(eff->lpvTypeSpecificParams);  // DICONSTANTFORCE / DIPERIODIC first field
      if (guid_ == GUID_Sine || guid_ == GUID_Square || guid_ == GUID_Triangle)
        mag = static_cast<const DIPERIODIC*>(eff->lpvTypeSpecificParams)->dwMagnitude;
      magnitude_ = std::min(1.0f, std::fabs(static_cast<float>(mag)) / DI_FFNOMINALMAX);
    }
    if (flags & DIEP_DURATION) duration_us_ = eff->dwDuration;
    if ((flags & DIEP_GAIN)) gain_ = eff->dwGain / static_cast<float>(DI_FFNOMINALMAX);
    if (flags & DIEP_START) Start(1, 0);
    return DI_OK;
  }
  HRESULT STDMETHODCALLTYPE Start(DWORD, DWORD) override {
    const float s = magnitude_ * gain_;
    const uint32_t ms = (duration_us_ == INFINITE) ? 0xFFFFFFFFu : std::max<uint32_t>(16, duration_us_ / 1000);
    gamepad::Rumble(slot_, s, s, ms);
    return DI_OK;
  }
  HRESULT STDMETHODCALLTYPE Stop() override {
    gamepad::Rumble(slot_, 0, 0, 0);
    return DI_OK;
  }
  HRESULT STDMETHODCALLTYPE GetEffectStatus(LPDWORD st) override {
    *st = 0;
    return DI_OK;
  }
  HRESULT STDMETHODCALLTYPE Download() override { return DI_OK; }
  HRESULT STDMETHODCALLTYPE Unload() override { return DI_OK; }
  HRESULT STDMETHODCALLTYPE Escape(LPDIEFFESCAPE) override { return DIERR_UNSUPPORTED; }

 private:
  std::atomic<ULONG> refs_{1};
  int slot_;
  GUID guid_;
  float magnitude_ = 0, gain_ = 1;
  DWORD duration_us_ = 100000;
};

// ---- the device -----------------------------------------------------------------
class VirtualPad final : public IDirectInputDevice8A {
 public:
  explicit VirtualPad(int slot) : slot_(slot) {
    for (auto& r : range_) r = {0, 65535};
  }

  // IUnknown
  HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** out) override {
    if (riid == IID_IUnknown || riid == IID_IDirectInputDevice8A || riid == IID_IDirectInputDeviceA ||
        riid == IID_IDirectInputDevice2A || riid == IID_IDirectInputDevice7A) {
      *out = this;
      AddRef();
      return S_OK;
    }
    *out = nullptr;
    return E_NOINTERFACE;
  }
  ULONG STDMETHODCALLTYPE AddRef() override { return ++refs_; }
  ULONG STDMETHODCALLTYPE Release() override {
    ULONG r = --refs_;
    if (!r) delete this;
    return r;
  }

  // IDirectInputDevice8A
  HRESULT STDMETHODCALLTYPE GetCapabilities(LPDIDEVCAPS caps) override {
    if (!caps || caps->dwSize < sizeof(DIDEVCAPS_DX3)) return DIERR_INVALIDPARAM;
    DWORD size = caps->dwSize;
    std::memset(caps, 0, size);
    caps->dwSize = size;
    caps->dwFlags = DIDC_ATTACHED | DIDC_FORCEFEEDBACK;
    caps->dwDevType = kDevType;
    caps->dwAxes = kAxes;
    caps->dwButtons = kButtons;
    caps->dwPOVs = 1;
    if (size >= sizeof(DIDEVCAPS)) {
      caps->dwFFSamplePeriod = 10000;
      caps->dwFFMinTimeResolution = 10000;
    }
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE EnumObjects(LPDIENUMDEVICEOBJECTSCALLBACKA cb, LPVOID ref, DWORD flags) override {
    if (!cb) return DIERR_INVALIDPARAM;
    const bool all = (flags == DIDFT_ALL);
    if (all || (flags & DIDFT_AXIS)) {
      for (int i = 0; i < kAxes; ++i) {
        DIDEVICEOBJECTINSTANCEA o;
        Describe(AxisType(i), &o);
        if (cb(&o, ref) == DIENUM_STOP) return DI_OK;
      }
    }
    if (all || (flags & DIDFT_BUTTON)) {
      for (int i = 0; i < kButtons; ++i) {
        DIDEVICEOBJECTINSTANCEA o;
        Describe(ButtonType(i), &o);
        if (cb(&o, ref) == DIENUM_STOP) return DI_OK;
      }
    }
    if (all || (flags & DIDFT_POV)) {
      DIDEVICEOBJECTINSTANCEA o;
      Describe(PovType(), &o);
      cb(&o, ref);
    }
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE GetProperty(REFGUID prop, LPDIPROPHEADER h) override {
    if (!h) return DIERR_INVALIDPARAM;
    if (&prop == &DIPROP_RANGE) {
      int a = AxisFromHeader(h);
      auto* r = reinterpret_cast<DIPROPRANGE*>(h);
      r->lMin = range_[a < 0 ? 0 : a].min;
      r->lMax = range_[a < 0 ? 0 : a].max;
      return DI_OK;
    }
    if (&prop == &DIPROP_DEADZONE || &prop == &DIPROP_SATURATION || &prop == &DIPROP_BUFFERSIZE ||
        &prop == &DIPROP_AXISMODE || &prop == &DIPROP_FFGAIN || &prop == &DIPROP_AUTOCENTER) {
      reinterpret_cast<DIPROPDWORD*>(h)->dwData = (&prop == &DIPROP_SATURATION || &prop == &DIPROP_FFGAIN) ? 10000 : 0;
      return DI_OK;
    }
    if (&prop == &DIPROP_PRODUCTNAME || &prop == &DIPROP_INSTANCENAME) {
      auto* s = reinterpret_cast<DIPROPSTRING*>(h);
      MultiByteToWideChar(CP_ACP, 0, kProductName, -1, s->wsz, MAX_PATH);
      return DI_OK;
    }
    if (&prop == &DIPROP_VIDPID) {
      reinterpret_cast<DIPROPDWORD*>(h)->dwData = MAKELONG(0x045E, 0x028E);
      return DI_OK;
    }
    return DIERR_UNSUPPORTED;
  }

  HRESULT STDMETHODCALLTYPE SetProperty(REFGUID prop, LPCDIPROPHEADER h) override {
    if (!h) return DIERR_INVALIDPARAM;
    if (&prop == &DIPROP_RANGE) {
      auto* r = reinterpret_cast<const DIPROPRANGE*>(h);
      int a = AxisFromHeader(h);
      if (a < 0) {
        for (auto& x : range_) x = {r->lMin, r->lMax};
      } else {
        range_[a] = {r->lMin, r->lMax};
      }
      return DI_OK;
    }
    // Deadzone/saturation are handled in the SDL layer; everything else is accepted.
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE Acquire() override { return DI_OK; }
  HRESULT STDMETHODCALLTYPE Unacquire() override { return DI_OK; }

  HRESULT STDMETHODCALLTYPE GetDeviceState(DWORD size, LPVOID data) override {
    if (!data) return DIERR_INVALIDPARAM;
    DIJOYSTATE2 js{};
    Fill(&js);
    std::memcpy(data, &js, std::min<DWORD>(size, sizeof(js)));
    if (size > sizeof(js)) std::memset(static_cast<char*>(data) + sizeof(js), 0, size - sizeof(js));
    return DI_OK;
  }

  // DW6 (FUN_00613820) reads buttons and the d-pad ONLY from buffered data
  // (offsets DIJOFS_BUTTON(n) with 0x80, and DIJOFS_POV(0)); GetDeviceState is
  // used for the axes alone. So every change is turned into events here.
  HRESULT STDMETHODCALLTYPE GetDeviceData(DWORD obj_size, LPDIDEVICEOBJECTDATA data, LPDWORD count,
                                          DWORD flags) override {
    if (!count) return DIERR_INVALIDPARAM;
    if (data && obj_size != sizeof(DIDEVICEOBJECTDATA) && obj_size != sizeof(DIDEVICEOBJECTDATA_DX3))
      return DIERR_INVALIDPARAM;
    if (!logged_first_read_) {
      logged_first_read_ = true;
      LOG("dinput: pad %d first GetDeviceData(size=%lu count=%lu flags=%#lx)", slot_, obj_size, *count, flags);
    }
    SampleEvents();
    const DWORD n = std::min<DWORD>(*count, queue_len_);  // INFINITE with null data = flush
    if (data) {
      for (DWORD i = 0; i < n; ++i) {
        auto* out = reinterpret_cast<DIDEVICEOBJECTDATA*>(reinterpret_cast<char*>(data) + i * obj_size);
        std::memset(out, 0, obj_size);
        const DIDEVICEOBJECTDATA& e = queue_[(queue_head_ + i) % kQueue];
        std::memcpy(out, &e, obj_size);
      }
    }
    if (!(flags & DIGDD_PEEK)) {
      queue_head_ = (queue_head_ + n) % kQueue;
      queue_len_ -= n;
    }
    *count = n;
    return overflow_ ? (overflow_ = false, DI_BUFFEROVERFLOW) : DI_OK;
  }

  HRESULT STDMETHODCALLTYPE SetDataFormat(LPCDIDATAFORMAT fmt) override {
    // DW6 uses c_dfDIJoystick2; c_dfDIJoystick is a prefix of it, so both work.
    if (!fmt || fmt->dwDataSize > sizeof(DIJOYSTATE2)) return DIERR_INVALIDPARAM;
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE SetEventNotification(HANDLE) override { return DI_OK; }
  HRESULT STDMETHODCALLTYPE SetCooperativeLevel(HWND, DWORD) override { return DI_OK; }

  HRESULT STDMETHODCALLTYPE GetObjectInfo(LPDIDEVICEOBJECTINSTANCEA o, DWORD obj, DWORD how) override {
    if (!o) return DIERR_INVALIDPARAM;
    DWORD type = 0;
    if (how == DIPH_BYID) {
      type = obj;
    } else if (how == DIPH_BYOFFSET) {
      for (int i = 0; i < kAxes; ++i)
        if (kAxisDesc[i].offset == obj) type = AxisType(i);
      if (obj >= DIJOFS_BUTTON0 && obj < DIJOFS_BUTTON(kButtons)) type = ButtonType(obj - DIJOFS_BUTTON0);
      if (obj == DIJOFS_POV(0)) type = PovType();
    }
    if (!type) return DIERR_OBJECTNOTFOUND;
    Describe(type, o);
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE GetDeviceInfo(LPDIDEVICEINSTANCEA info) override {
    if (!info) return DIERR_INVALIDPARAM;
    DescribeVirtualPad(slot_, info);
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE RunControlPanel(HWND, DWORD) override { return DI_OK; }
  HRESULT STDMETHODCALLTYPE Initialize(HINSTANCE, DWORD, REFGUID) override { return DI_OK; }

  HRESULT STDMETHODCALLTYPE CreateEffect(REFGUID guid, LPCDIEFFECT eff, LPDIRECTINPUTEFFECT* out,
                                         LPUNKNOWN) override {
    if (!out) return DIERR_INVALIDPARAM;
    auto* e = new Effect(slot_, guid);
    if (eff) e->SetParameters(eff, DIEP_ALLPARAMS & ~DIEP_START);
    *out = e;
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE EnumEffects(LPDIENUMEFFECTSCALLBACKA cb, LPVOID ref, DWORD type) override {
    if (!cb) return DIERR_INVALIDPARAM;
    if (type == DIEFT_ALL || DIEFT_GETTYPE(type) == DIEFT_CONSTANTFORCE) {
      DIEFFECTINFOA info{sizeof(info)};
      info.guid = GUID_ConstantForce;
      info.dwEffType = DIEFT_CONSTANTFORCE;
      info.dwStaticParams = info.dwDynamicParams = DIEP_ALLPARAMS;
      std::strcpy(info.tszName, "Constant Force");
      cb(&info, ref);
    }
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE GetEffectInfo(LPDIEFFECTINFOA info, REFGUID guid) override {
    if (!info) return DIERR_INVALIDPARAM;
    info->guid = guid;
    info->dwEffType = DIEFT_CONSTANTFORCE;
    info->dwStaticParams = info->dwDynamicParams = DIEP_ALLPARAMS;
    std::strcpy(info->tszName, "Constant Force");
    return DI_OK;
  }

  HRESULT STDMETHODCALLTYPE GetForceFeedbackState(LPDWORD st) override {
    if (st) *st = DIGFFS_POWERON | DIGFFS_ACTUATORSON;
    return DI_OK;
  }
  HRESULT STDMETHODCALLTYPE SendForceFeedbackCommand(DWORD cmd) override {
    if (cmd == DISFFC_STOPALL || cmd == DISFFC_RESET) gamepad::Rumble(slot_, 0, 0, 0);
    return DI_OK;
  }
  HRESULT STDMETHODCALLTYPE EnumCreatedEffectObjects(LPDIENUMCREATEDEFFECTOBJECTSCALLBACK, LPVOID, DWORD) override {
    return DI_OK;
  }
  HRESULT STDMETHODCALLTYPE Escape(LPDIEFFESCAPE) override { return DIERR_UNSUPPORTED; }
  HRESULT STDMETHODCALLTYPE Poll() override { return DI_NOEFFECT; }
  HRESULT STDMETHODCALLTYPE SendDeviceData(DWORD, LPCDIDEVICEOBJECTDATA, LPDWORD, DWORD) override {
    return DIERR_UNSUPPORTED;
  }
  HRESULT STDMETHODCALLTYPE EnumEffectsInFile(LPCSTR, LPDIENUMEFFECTSINFILECALLBACK, LPVOID, DWORD) override {
    return DIERR_UNSUPPORTED;
  }
  HRESULT STDMETHODCALLTYPE WriteEffectToFile(LPCSTR, DWORD, LPDIFILEEFFECT, DWORD) override {
    return DIERR_UNSUPPORTED;
  }
  HRESULT STDMETHODCALLTYPE BuildActionMap(LPDIACTIONFORMATA, LPCSTR, DWORD) override { return DIERR_UNSUPPORTED; }
  HRESULT STDMETHODCALLTYPE SetActionMap(LPDIACTIONFORMATA, LPCSTR, DWORD) override { return DIERR_UNSUPPORTED; }
  HRESULT STDMETHODCALLTYPE GetImageInfo(LPDIDEVICEIMAGEINFOHEADERA) override { return DIERR_UNSUPPORTED; }

 private:
  struct Range {
    LONG min, max;
  };

  int AxisFromHeader(LPCDIPROPHEADER h) const {
    if (h->dwHow == DIPH_DEVICE) return -1;
    for (int i = 0; i < kAxes; ++i) {
      if (h->dwHow == DIPH_BYOFFSET && h->dwObj == kAxisDesc[i].offset) return i;
      if (h->dwHow == DIPH_BYID && (h->dwObj & 0x00FFFFFF) == (AxisType(i) & 0x00FFFFFF)) return i;
    }
    return -1;
  }

  void Describe(DWORD type, DIDEVICEOBJECTINSTANCEA* o) const {
    std::memset(o, 0, sizeof(*o));
    o->dwSize = sizeof(*o);
    o->dwType = type;
    const int inst = DIDFT_GETINSTANCE(type);
    if (type & DIDFT_AXIS) {
      o->guidType = *kAxisDesc[inst].guid;
      o->dwOfs = kAxisDesc[inst].offset;
      o->dwFlags = DIDOI_ASPECTPOSITION;
      std::strcpy(o->tszName, kAxisDesc[inst].name);
    } else if (type & DIDFT_POV) {
      o->guidType = GUID_POV;
      o->dwOfs = DIJOFS_POV(0);
      std::strcpy(o->tszName, "Hat Switch");
    } else {
      o->guidType = GUID_Button;
      o->dwOfs = DIJOFS_BUTTON(inst);
      std::strcpy(o->tszName, kButtonNames[inst]);
    }
    o->wUsagePage = 1;
  }

  LONG Scale(int axis, float v01) const {  // v01: 0..1
    const Range& r = range_[axis];
    return static_cast<LONG>(std::lround(r.min + (static_cast<double>(r.max) - r.min) * std::clamp(v01, 0.f, 1.f)));
  }

  void Fill(DIJOYSTATE2* js) const {
    gamepad::State s;
    const bool blocked = overlay::BlocksInput();
    if (!blocked) gamepad::Get(slot_, &s);  // neutral while the overlay has focus
    // The game's Xbox 360 profile (FUN_00611c00, profile 10) binds movement and
    // menu navigation to the left stick only - the POV only binds Down (one
    // battle action, bit 29; see docs/re/ui.md, "Game state for input and prompts"), and
    // each action has just two slots (keyboard + stick). So the d-pad is folded
    // into the left stick: a pressed direction reads as full deflection.
    // In live battle gameplay the d-pad does not walk (user 2026-12-18), and its
    // POV keeps only Down: profile 10 binds the horse call (bit 29) to POV Down
    // and to no other pad input, so it stays the pad's horse call. Menus, the
    // pause/camp menu, results and every other screen keep the whole d-pad
    // (game::InLiveBattle, controls.cpp).
    const bool live = game::InLiveBattle();
    const uint32_t fold = live ? 0u : s.buttons;
    if (live) s.buttons &= ~(gamepad::kUp | gamepad::kLeft | gamepad::kRight);
    float lx = s.lx, ly = s.ly;
    if (fold & (gamepad::kLeft | gamepad::kRight))
      lx = (fold & gamepad::kLeft) ? -1.f : 1.f;
    if (fold & (gamepad::kUp | gamepad::kDown))
      ly = (fold & gamepad::kUp) ? -1.f : 1.f;
    js->lX = Scale(0, (lx + 1) * 0.5f);
    js->lY = Scale(1, (ly + 1) * 0.5f);
    js->lZ = Scale(2, 0.5f + (s.lt - s.rt) * 0.5f);  // 360 driver: LT -> max, RT -> min
    js->lRx = Scale(3, (s.rx + 1) * 0.5f);
    js->lRy = Scale(4, (s.ry + 1) * 0.5f);
    uint32_t b = FilterStickClicks(s.buttons, blocked);
    // Console layout: A/Cross reports as button 1 (the profile's Jump) and
    // B/Circle as button 0 (Musou); controls.cpp makes menus confirm with
    // Jump so A/Cross still confirms.
    const bool console_layout = config::Get().console_layout != 0;
    game::ApplyConsoleLayout(console_layout);
    if (console_layout) {
      const uint32_t ab = b & (gamepad::kA | gamepad::kB);
      if (ab == gamepad::kA || ab == gamepad::kB) b ^= gamepad::kA | gamepad::kB;
    }
    const uint32_t order[10] = {gamepad::kA,  gamepad::kB,  gamepad::kX,    gamepad::kY,     gamepad::kLB,
                                gamepad::kRB, gamepad::kBack, gamepad::kStart, gamepad::kLS, gamepad::kRS};
    for (int i = 0; i < 10; ++i) js->rgbButtons[i] = (b & order[i]) ? 0x80 : 0;
    js->rgbButtons[10] = s.lt > 0.35f ? 0x80 : 0;
    js->rgbButtons[11] = s.rt > 0.35f ? 0x80 : 0;
    const bool up = b & gamepad::kUp, down = b & gamepad::kDown, left = b & gamepad::kLeft,
               right = b & gamepad::kRight;
    DWORD pov = 0xFFFFFFFF;
    if (up && right) pov = 4500;
    else if (down && right) pov = 13500;
    else if (down && left) pov = 22500;
    else if (up && left) pov = 31500;
    else if (up) pov = 0;
    else if (right) pov = 9000;
    else if (down) pov = 18000;
    else if (left) pov = 27000;
    js->rgdwPOV[0] = pov;
    js->rgdwPOV[1] = js->rgdwPOV[2] = js->rgdwPOV[3] = 0xFFFFFFFF;
  }

  // L3+R3 opens the overhaul menu (overlay.cpp). The two clicks never land on
  // the same poll, so a lone stick click reaches the game kClickHoldMs late:
  // if the other stick is clicked within that time neither is ever reported.
  // A click released sooner is reported for kClickPulseMs after its release.
  static constexpr DWORD kClickHoldMs = 120, kClickPulseMs = 50;
  uint32_t FilterStickClicks(uint32_t b, bool blocked) const {
    const uint32_t kBoth = gamepad::kLS | gamepad::kRS;
    if (blocked) {  // a menu has the pad (often opened by this very chord): forget the pending click
      click_chord_ = false;
      click_prev_ = 0;
      click_pulse_until_[0] = click_pulse_until_[1] = GetTickCount();
      return b & ~kBoth;
    }
    const uint32_t held = b & kBoth;
    const DWORD now = GetTickCount();
    b &= ~kBoth;
    if (held == kBoth) click_chord_ = true;
    if (click_chord_) {
      if (!held) click_chord_ = false;
      click_prev_ = held;
      return b;
    }
    const uint32_t bits[2] = {gamepad::kLS, gamepad::kRS};
    for (int i = 0; i < 2; ++i) {
      const uint32_t bit = bits[i];
      if (held & bit) {
        if (!(click_prev_ & bit)) click_down_at_[i] = now;
        if (now - click_down_at_[i] >= kClickHoldMs) b |= bit;
      } else {
        if ((click_prev_ & bit) && now - click_down_at_[i] < kClickHoldMs) click_pulse_until_[i] = now + kClickPulseMs;
        if (static_cast<int32_t>(click_pulse_until_[i] - now) > 0) b |= bit;
      }
    }
    click_prev_ = held;
    return b;
  }

  void Push(DWORD ofs, DWORD value) {
    if (queue_len_ == kQueue) {
      overflow_ = true;
      return;
    }
    if (logged_events_ < 8) {
      ++logged_events_;
      LOG("dinput: pad %d event ofs=%#lx data=%#lx", slot_, ofs, value);
    }
    DIDEVICEOBJECTDATA& e = queue_[(queue_head_ + queue_len_) % kQueue];
    e = {};
    e.dwOfs = ofs;
    e.dwData = value;
    e.dwTimeStamp = GetTickCount();
    e.dwSequence = ++sequence_;
    ++queue_len_;
  }

  // Diff the live state against what has been reported and queue the changes.
  void SampleEvents() {
    DIJOYSTATE2 js{};
    Fill(&js);
    for (int i = 0; i < kButtons; ++i) {
      if (js.rgbButtons[i] != last_buttons_[i]) {
        last_buttons_[i] = js.rgbButtons[i];
        Push(DIJOFS_BUTTON(i), js.rgbButtons[i]);
      }
    }
    const DWORD pov = js.rgdwPOV[0];
    if (pov != last_pov_) {
      last_pov_ = pov;
      // The game ORs one direction bit per POV event and clears only on a
      // centred event, matching just 0/9000/18000/27000. Re-centre, then send
      // each held cardinal so diagonals and direct direction changes work.
      Push(DIJOFS_POV(0), 0xFFFFFFFF);
      if (pov != 0xFFFFFFFF) {
        const bool up = pov == 31500 || pov <= 4500, right = pov >= 4500 && pov <= 13500,
                   down = pov >= 13500 && pov <= 22500, left = pov >= 22500 && pov <= 31500;
        if (up) Push(DIJOFS_POV(0), 0);
        if (right) Push(DIJOFS_POV(0), 9000);
        if (down) Push(DIJOFS_POV(0), 18000);
        if (left) Push(DIJOFS_POV(0), 27000);
      }
    }
  }

  static constexpr DWORD kQueue = 64;

  std::atomic<ULONG> refs_{1};
  int slot_;
  Range range_[kAxes];
  DIDEVICEOBJECTDATA queue_[kQueue]{};
  DWORD queue_head_ = 0, queue_len_ = 0, sequence_ = 0;
  bool overflow_ = false;
  BYTE last_buttons_[kButtons]{};
  DWORD last_pov_ = 0xFFFFFFFF;
  // FilterStickClicks state (Fill is const: it runs for GetDeviceState and the event diff alike).
  mutable bool click_chord_ = false;
  mutable uint32_t click_prev_ = 0;
  mutable DWORD click_down_at_[2]{}, click_pulse_until_[2]{};
  bool logged_first_read_ = false;
  int logged_events_ = 0;
};

}  // namespace

const GUID& VirtualPadGuid(int slot) { return kPadGuids[std::clamp(slot, 0, gamepad::kMaxPads - 1)]; }

int VirtualPadSlot(REFGUID guid) {
  for (int i = 0; i < gamepad::kMaxPads; ++i)
    if (guid == kPadGuids[i]) return i;
  return -1;
}

void DescribeVirtualPad(int slot, DIDEVICEINSTANCEA* out) {
  DWORD size = out->dwSize ? out->dwSize : sizeof(DIDEVICEINSTANCEA);
  std::memset(out, 0, size);
  out->dwSize = size;
  out->guidInstance = VirtualPadGuid(slot);
  out->guidProduct = kProduct360;
  out->dwDevType = kDevType;
  std::strcpy(out->tszInstanceName, kProductName);
  std::strcpy(out->tszProductName, kProductName);
  if (size >= sizeof(DIDEVICEINSTANCEA)) {
    out->guidFFDriver = GUID_NULL;
    out->wUsagePage = 1;
    out->wUsage = 5;
  }
}

IDirectInputDevice8A* CreateVirtualPad(int slot) {
  LOG("dinput: virtual pad %d created", slot);
  return new VirtualPad(slot);
}

}  // namespace dw6::input
