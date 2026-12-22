// dinput8.dll proxy: forwards to the system DLL, wrapping IDirectInput8A so the
// game sees SDL-backed virtual pads instead of raw DirectInput controllers.
#include <windows.h>
#include <dinput.h>

#include <algorithm>
#include <atomic>
#include <cstring>
#include <string>

#include "core/config.h"
#include "core/log.h"
#include "gfx/overlay.h"
#include "input/gamepad.h"
#include "input/virtual_pad.h"

namespace dw6::input {
namespace {

HMODULE g_real = nullptr;
using PFN_DirectInput8Create = HRESULT(WINAPI*)(HINSTANCE, DWORD, REFIID, LPVOID*, LPUNKNOWN);

HMODULE Real() {
  if (!g_real) {
    wchar_t path[MAX_PATH];
    GetSystemDirectoryW(path, MAX_PATH);
    std::wstring p = std::wstring(path) + L"\\dinput8.dll";
    g_real = LoadLibraryW(p.c_str());
    if (!g_real) LOG("dinput: failed to load system dinput8.dll (%lu)", GetLastError());
  }
  return g_real;
}

bool IsGameController(DWORD dev_type) {
  switch (GET_DIDEVICE_TYPE(dev_type)) {
    case DI8DEVTYPE_JOYSTICK:
    case DI8DEVTYPE_GAMEPAD:
    case DI8DEVTYPE_DRIVING:
    case DI8DEVTYPE_FLIGHT:
    case DI8DEVTYPE_1STPERSON:
    case DI8DEVTYPE_SUPPLEMENTAL:
      return true;
    default:
      return false;
  }
}

bool WantsControllers(DWORD dev_type) {
  return dev_type == DI8DEVCLASS_ALL || dev_type == DI8DEVCLASS_GAMECTRL || IsGameController(dev_type);
}

// Pass-through wrapper for the real keyboard/mouse: identical behaviour, except
// that input is withheld from the game while the overlay menu has focus.
class BlockingDevice final : public IDirectInputDevice8A {
 public:
  explicit BlockingDevice(IDirectInputDevice8A* real) : r_(real) {}
  HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** out) override {
    if (riid == IID_IUnknown || riid == IID_IDirectInputDevice8A) {
      *out = this;
      AddRef();
      return S_OK;
    }
    return r_->QueryInterface(riid, out);
  }
  ULONG STDMETHODCALLTYPE AddRef() override { return ++refs_; }
  ULONG STDMETHODCALLTYPE Release() override {
    ULONG n = --refs_;
    if (!n) {
      r_->Release();
      delete this;
    }
    return n;
  }
  HRESULT STDMETHODCALLTYPE GetDeviceState(DWORD size, LPVOID data) override {
    HRESULT hr = r_->GetDeviceState(size, data);
    if (SUCCEEDED(hr) && overlay::BlocksInput()) std::memset(data, 0, size);
    return hr;
  }
  HRESULT STDMETHODCALLTYPE GetDeviceData(DWORD cb, LPDIDEVICEOBJECTDATA od, LPDWORD n, DWORD f) override {
    HRESULT hr = r_->GetDeviceData(cb, od, n, f);
    if (SUCCEEDED(hr) && n && overlay::BlocksInput()) *n = 0;  // events are consumed, not delivered
    return hr;
  }
#define FWD(name, params, args) \
  HRESULT STDMETHODCALLTYPE name params override { return r_->name args; }
  FWD(GetCapabilities, (LPDIDEVCAPS a), (a))
  FWD(EnumObjects, (LPDIENUMDEVICEOBJECTSCALLBACKA a, LPVOID b, DWORD c), (a, b, c))
  FWD(GetProperty, (REFGUID a, LPDIPROPHEADER b), (a, b))
  FWD(SetProperty, (REFGUID a, LPCDIPROPHEADER b), (a, b))
  FWD(Acquire, (), ())
  FWD(Unacquire, (), ())
  FWD(SetDataFormat, (LPCDIDATAFORMAT a), (a))
  FWD(SetEventNotification, (HANDLE a), (a))
  FWD(SetCooperativeLevel, (HWND a, DWORD b), (a, b))
  FWD(GetObjectInfo, (LPDIDEVICEOBJECTINSTANCEA a, DWORD b, DWORD c), (a, b, c))
  FWD(GetDeviceInfo, (LPDIDEVICEINSTANCEA a), (a))
  FWD(RunControlPanel, (HWND a, DWORD b), (a, b))
  FWD(Initialize, (HINSTANCE a, DWORD b, REFGUID c), (a, b, c))
  FWD(CreateEffect, (REFGUID a, LPCDIEFFECT b, LPDIRECTINPUTEFFECT* c, LPUNKNOWN d), (a, b, c, d))
  FWD(EnumEffects, (LPDIENUMEFFECTSCALLBACKA a, LPVOID b, DWORD c), (a, b, c))
  FWD(GetEffectInfo, (LPDIEFFECTINFOA a, REFGUID b), (a, b))
  FWD(GetForceFeedbackState, (LPDWORD a), (a))
  FWD(SendForceFeedbackCommand, (DWORD a), (a))
  FWD(EnumCreatedEffectObjects, (LPDIENUMCREATEDEFFECTOBJECTSCALLBACK a, LPVOID b, DWORD c), (a, b, c))
  FWD(Escape, (LPDIEFFESCAPE a), (a))
  FWD(Poll, (), ())
  FWD(SendDeviceData, (DWORD a, LPCDIDEVICEOBJECTDATA b, LPDWORD c, DWORD d), (a, b, c, d))
  FWD(EnumEffectsInFile, (LPCSTR a, LPDIENUMEFFECTSINFILECALLBACK b, LPVOID c, DWORD d), (a, b, c, d))
  FWD(WriteEffectToFile, (LPCSTR a, DWORD b, LPDIFILEEFFECT c, DWORD d), (a, b, c, d))
  FWD(BuildActionMap, (LPDIACTIONFORMATA a, LPCSTR b, DWORD c), (a, b, c))
  FWD(SetActionMap, (LPDIACTIONFORMATA a, LPCSTR b, DWORD c), (a, b, c))
  FWD(GetImageInfo, (LPDIDEVICEIMAGEINFOHEADERA a), (a))
#undef FWD
 private:
  std::atomic<ULONG> refs_{1};
  IDirectInputDevice8A* r_;
};

class DInput8 final : public IDirectInput8A {
 public:
  explicit DInput8(IDirectInput8A* real) : real_(real) {}

  HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** out) override {
    if (riid == IID_IUnknown || riid == IID_IDirectInput8A) {
      *out = this;
      AddRef();
      return S_OK;
    }
    return real_->QueryInterface(riid, out);
  }
  ULONG STDMETHODCALLTYPE AddRef() override { return ++refs_; }
  ULONG STDMETHODCALLTYPE Release() override {
    ULONG r = --refs_;
    if (!r) {
      real_->Release();
      delete this;
    }
    return r;
  }

  HRESULT STDMETHODCALLTYPE CreateDevice(REFGUID guid, LPDIRECTINPUTDEVICE8A* out, LPUNKNOWN outer) override {
    int slot = VirtualPadSlot(guid);
    if (slot >= 0) {
      if (!out) return DIERR_INVALIDPARAM;
      *out = CreateVirtualPad(slot);
      return DI_OK;
    }
    HRESULT hr = real_->CreateDevice(guid, out, outer);
    if (SUCCEEDED(hr) && out && *out && (guid == GUID_SysKeyboard || guid == GUID_SysMouse))
      *out = new BlockingDevice(*out);
    return hr;
  }

  HRESULT STDMETHODCALLTYPE EnumDevices(DWORD type, LPDIENUMDEVICESCALLBACKA cb, LPVOID ref, DWORD flags) override {
    if (!cb) return DIERR_INVALIDPARAM;
    if (WantsControllers(type)) {
      gamepad::Start();
      // Always offer at least one pad so a controller plugged in after launch
      // works without restarting; two for the game's split-screen co-op.
      const int n = std::max(2, std::min(gamepad::kMaxPads, gamepad::ConnectedCount()));
      for (int i = 0; i < n; ++i) {
        DIDEVICEINSTANCEA inst{sizeof(inst)};
        DescribeVirtualPad(i, &inst);
        if (cb(&inst, ref) == DIENUM_STOP) return DI_OK;
      }
      LOG("dinput: EnumDevices(type=%lu flags=%#lx) offered %d virtual pads", type, flags, n);
    }
    // Real devices: keyboards/mice pass through; physical controllers are
    // hidden because SDL already drives them through the virtual pads.
    struct Ctx {
      LPDIENUMDEVICESCALLBACKA cb;
      LPVOID ref;
      bool stopped;
    } ctx{cb, ref, false};
    HRESULT hr = real_->EnumDevices(
        type,
        [](LPCDIDEVICEINSTANCEA inst, LPVOID p) -> BOOL {
          auto* c = static_cast<Ctx*>(p);
          if (IsGameController(inst->dwDevType)) return DIENUM_CONTINUE;
          if (c->cb(inst, c->ref) == DIENUM_STOP) {
            c->stopped = true;
            return DIENUM_STOP;
          }
          return DIENUM_CONTINUE;
        },
        &ctx, flags);
    return hr;
  }

  HRESULT STDMETHODCALLTYPE GetDeviceStatus(REFGUID guid) override {
    if (VirtualPadSlot(guid) >= 0) return DI_OK;
    return real_->GetDeviceStatus(guid);
  }
  HRESULT STDMETHODCALLTYPE RunControlPanel(HWND h, DWORD f) override { return real_->RunControlPanel(h, f); }
  HRESULT STDMETHODCALLTYPE Initialize(HINSTANCE h, DWORD v) override { return real_->Initialize(h, v); }
  HRESULT STDMETHODCALLTYPE FindDevice(REFGUID g, LPCSTR n, LPGUID o) override { return real_->FindDevice(g, n, o); }
  HRESULT STDMETHODCALLTYPE EnumDevicesBySemantics(LPCSTR u, LPDIACTIONFORMATA a, LPDIENUMDEVICESBYSEMANTICSCBA cb,
                                                   LPVOID r, DWORD f) override {
    return real_->EnumDevicesBySemantics(u, a, cb, r, f);
  }
  HRESULT STDMETHODCALLTYPE ConfigureDevices(LPDICONFIGUREDEVICESCALLBACK cb, LPDICONFIGUREDEVICESPARAMSA p, DWORD f,
                                             LPVOID r) override {
    return real_->ConfigureDevices(cb, p, f, r);
  }

 private:
  std::atomic<ULONG> refs_{1};
  IDirectInput8A* real_;
};

}  // namespace
}  // namespace dw6::input

using namespace dw6::input;

extern "C" HRESULT WINAPI Proxy_DirectInput8Create(HINSTANCE inst, DWORD version, REFIID riid, LPVOID* out,
                                                   LPUNKNOWN outer) {
  auto fn = reinterpret_cast<PFN_DirectInput8Create>(GetProcAddress(Real(), "DirectInput8Create"));
  if (!fn) return DIERR_GENERIC;
  HRESULT hr = fn(inst, version, riid, out, outer);
  if (SUCCEEDED(hr) && out && *out && riid == IID_IDirectInput8A) {
    *out = static_cast<IDirectInput8A*>(new DInput8(static_cast<IDirectInput8A*>(*out)));
    LOG("dinput: DirectInput8Create wrapped (version %#lx)", version);
  }
  return hr;
}

#define FORWARD(name, ret, params, args)                                     \
  extern "C" ret WINAPI Proxy_##name params {                                \
    using fn_t = ret(WINAPI*) params;                                        \
    auto fn = reinterpret_cast<fn_t>(GetProcAddress(Real(), #name));         \
    return fn ? fn args : (ret)E_FAIL;                                       \
  }
FORWARD(DllCanUnloadNow, HRESULT, (void), ())
FORWARD(DllGetClassObject, HRESULT, (REFCLSID a, REFIID b, LPVOID* c), (a, b, c))
FORWARD(DllRegisterServer, HRESULT, (void), ())
FORWARD(DllUnregisterServer, HRESULT, (void), ())

extern "C" LPCDIDATAFORMAT WINAPI Proxy_GetdfDIJoystick() {
  using fn_t = LPCDIDATAFORMAT(WINAPI*)();
  auto fn = reinterpret_cast<fn_t>(GetProcAddress(Real(), "GetdfDIJoystick"));
  return fn ? fn() : nullptr;
}
