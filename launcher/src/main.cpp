// SPDX-License-Identifier: GPL-2.0-or-later
// DW6 Overhaul Launcher: the window, Direct3D 11 and the command line. Dear ImGui on Win32, one program without any DLL of
// its own. Adapted from the launcher of the author's Dynasty Warriors 8 port (dw8_launcher.cpp, GPL-2.0-or-later), which is
// modelled on OCTR's launcher (github.com/Ryu7w7/OCTR-NitroFueled-PC, launcher/windows/launcher.cpp, GPL-2.0-or-later).
// What was changed is in README.md.
//
//   DW6Launcher.exe                         the window
//   DW6Launcher.exe --play [--dry-run]      starts the game with its settings, without the window; --dry-run only writes to
//                                           launcher.log what would be started
//   DW6Launcher.exe --screenshot <folder>   draws every page to PNG files without a window, and changes nothing
//        [--size 1920x1080] [--scale 1.25] [--first-start] [--no-search] [--only-pc]
//        [--do "content/officers click:on.orochi=Off shot:after"]   clicks for tests; then it may write, so give all folders:
//   --game, --data, --saves, --backups, --root, --bin-dir <folder>  instead of the player's own
//   DW6Launcher.exe --window-test           makes the real window without showing it, draws, resizes and closes it
#include <windows.h>
#include <windowsx.h>
#include <d3d11.h>
#include <dwmapi.h>
#include <shellapi.h>
#include <wincodec.h>

#include <algorithm>
#include <cfloat>
#include <cstdio>
#include <map>
#include <sstream>

#include "app.h"
#include "imgui_impl_dx11.h"
#include "imgui_impl_win32.h"
#include "look.h"

int TextureTool(const std::vector<std::string>& argv);  // tools/upscale/dw6tex.cpp

extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler(HWND, UINT, WPARAM, LPARAM);

namespace {

ID3D11Device* g_device = nullptr;
ID3D11DeviceContext* g_context = nullptr;
IDXGISwapChain* g_swap = nullptr;
ID3D11RenderTargetView* g_view = nullptr;
std::map<std::wstring, ID3D11ShaderResourceView*> g_icons;
const float kClear[4] = {0.05f, 0.11f, 0.13f, 1};

template <class T> void Release(T*& p) {
  if (p) p->Release();
  p = nullptr;
}

bool CreateDevice(HWND window) {
  const D3D_FEATURE_LEVEL levels[] = {D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_0};
  D3D_FEATURE_LEVEL level;
  DXGI_SWAP_CHAIN_DESC sd{};
  sd.BufferCount = 2, sd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM, sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
  sd.OutputWindow = window, sd.SampleDesc.Count = 1, sd.Windowed = TRUE, sd.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
  for (const D3D_DRIVER_TYPE type : {D3D_DRIVER_TYPE_HARDWARE, D3D_DRIVER_TYPE_WARP}) {
    const HRESULT hr = window ? D3D11CreateDeviceAndSwapChain(nullptr, type, nullptr, 0, levels, 2, D3D11_SDK_VERSION, &sd, &g_swap, &g_device, &level, &g_context)
                              : D3D11CreateDevice(nullptr, type, nullptr, 0, levels, 2, D3D11_SDK_VERSION, &g_device, &level, &g_context);
    if (FAILED(hr)) continue;
    IDXGIDevice* dxgi = nullptr;
    IDXGIAdapter* adapter = nullptr;
    DXGI_ADAPTER_DESC desc{};
    if (type == D3D_DRIVER_TYPE_HARDWARE && SUCCEEDED(g_device->QueryInterface(IID_PPV_ARGS(&dxgi))) && SUCCEEDED(dxgi->GetAdapter(&adapter)) && SUCCEEDED(adapter->GetDesc(&desc))) app.card = Narrow(desc.Description);
    if (adapter) adapter->Release();
    if (dxgi) dxgi->Release();
    return true;
  }
  return false;
}

void CreateView() {
  ID3D11Texture2D* back = nullptr;
  if (SUCCEEDED(g_swap->GetBuffer(0, IID_PPV_ARGS(&back)))) g_device->CreateRenderTargetView(back, nullptr, &g_view), back->Release();
}

LRESULT WINAPI WindowProc(HWND window, UINT msg, WPARAM wp, LPARAM lp) {
  if (ImGui_ImplWin32_WndProcHandler(window, msg, wp, lp)) return TRUE;
  switch (msg) {
    case WM_NCCALCSIZE:
      if (!wp) break;
      if (IsZoomed(window)) {  // Windows puts the frame of a maximised window outside the screen
        RECT& r = reinterpret_cast<NCCALCSIZE_PARAMS*>(lp)->rgrc[0];
        const int frame = GetSystemMetrics(SM_CXFRAME) + GetSystemMetrics(SM_CXPADDEDBORDER);
        InflateRect(&r, -frame, -frame);
      }
      return 0;
    case WM_NCHITTEST: {
      POINT pt{GET_X_LPARAM(lp), GET_Y_LPARAM(lp)};
      ScreenToClient(window, &pt);
      RECT rc;
      GetClientRect(window, &rc);
      const int b = int(look::Px(6));
      if (!IsZoomed(window)) {
        const int x = pt.x < b ? 0 : pt.x >= rc.right - b ? 2 : 1, y = pt.y < b ? 0 : pt.y >= rc.bottom - b ? 2 : 1;
        static const LRESULT kEdge[3][3] = {{HTTOPLEFT, HTTOP, HTTOPRIGHT}, {HTLEFT, HTCLIENT, HTRIGHT}, {HTBOTTOMLEFT, HTBOTTOM, HTBOTTOMRIGHT}};
        if (kEdge[y][x] != HTCLIENT) return kEdge[y][x];
      }
      return PtInRect(&g_drag, pt) ? HTCAPTION : HTCLIENT;
    }
    case WM_GETMINMAXINFO:
      reinterpret_cast<MINMAXINFO*>(lp)->ptMinTrackSize = {LONG(look::Px(1060)), LONG(look::Px(680))};
      return 0;
    case WM_SIZE:
      if (g_swap && wp != SIZE_MINIMIZED) Release(g_view), g_swap->ResizeBuffers(0, LOWORD(lp), HIWORD(lp), DXGI_FORMAT_UNKNOWN, 0), CreateView();
      return 0;
    case WM_DPICHANGED: {
      look::canvas.scale = float(HIWORD(wp)) / 96;
      SetUpStyle();
      const RECT* r = reinterpret_cast<RECT*>(lp);
      SetWindowPos(window, nullptr, r->left, r->top, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE);
      return 0;
    }
    case WM_ACTIVATE:
      if (LOWORD(wp) != WA_INACTIVE && ImGui::GetCurrentContext() && ImGui::GetTime() - app.scanned > 3) Rescan(), RefreshSaves();
      break;
    case WM_SYSCOMMAND:
      if ((wp & 0xFFF0) == SC_KEYMENU) return 0;
      break;
    case WM_CLOSE:
      if (!app.job.Running()) break;
      app.ask_close = true, app.page = kInstall;  // the page asks
      return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    default: break;
  }
  return DefWindowProcW(window, msg, wp, lp);
}

HWND MakeWindow(WNDPROC proc, DWORD style, const RECT& r, const wchar_t* title) {
  WNDCLASSEXW wc{};
  wc.cbSize = sizeof wc, wc.style = CS_CLASSDC, wc.lpfnWndProc = proc, wc.hInstance = GetModuleHandleW(nullptr);
  wc.hCursor = LoadCursorW(nullptr, MAKEINTRESOURCEW(32512)), wc.lpszClassName = L"DW6Launcher";
  RegisterClassExW(&wc);
  return CreateWindowExW(0, wc.lpszClassName, title, style, r.left, r.top, r.right - r.left, r.bottom - r.top, nullptr, nullptr, wc.hInstance, nullptr);
}

void Begin(HWND window) {
  ImGui::CreateContext();
  ImGui::GetIO().ConfigFlags |= ImGuiConfigFlags_NavEnableKeyboard | ImGuiConfigFlags_NavEnableGamepad;
  SetUpFonts();
  SetUpStyle();
  ImGui_ImplWin32_Init(window);
  ImGui_ImplDX11_Init(g_device, g_context);
}

void End() {
  for (auto& [_, view] : g_icons) Release(view);
  ImGui_ImplDX11_Shutdown();
  ImGui_ImplWin32_Shutdown();
  ImGui::DestroyContext();
  Release(g_view), Release(g_swap), Release(g_context), Release(g_device);
}

bool SavePng(ID3D11Texture2D* texture, const fs::path& path) {
  D3D11_TEXTURE2D_DESC d{};
  texture->GetDesc(&d);
  const UINT w = d.Width, h = d.Height;
  d.Usage = D3D11_USAGE_STAGING, d.BindFlags = 0, d.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
  ID3D11Texture2D* copy = nullptr;
  if (FAILED(g_device->CreateTexture2D(&d, nullptr, &copy))) return false;
  g_context->CopyResource(copy, texture);
  D3D11_MAPPED_SUBRESOURCE map{};
  if (FAILED(g_context->Map(copy, 0, D3D11_MAP_READ, 0, &map))) return copy->Release(), false;
  std::vector<BYTE> pixels(size_t(w) * h * 3);
  for (UINT y = 0; y < h; ++y)
    for (UINT x = 0; x < w; ++x)
      for (UINT k = 0; k < 3; ++k) pixels[(size_t(y) * w + x) * 3 + k] = static_cast<const BYTE*>(map.pData)[size_t(y) * map.RowPitch + x * 4 + k];
  g_context->Unmap(copy, 0);
  copy->Release();
  IWICImagingFactory* factory = nullptr;
  IWICStream* stream = nullptr;
  IWICBitmapEncoder* encoder = nullptr;
  IWICBitmapFrameEncode* frame = nullptr;
  WICPixelFormatGUID format = GUID_WICPixelFormat24bppBGR;
  HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory));
  if (SUCCEEDED(hr)) hr = factory->CreateStream(&stream);
  if (SUCCEEDED(hr)) hr = stream->InitializeFromFilename(path.c_str(), GENERIC_WRITE);
  if (SUCCEEDED(hr)) hr = factory->CreateEncoder(GUID_ContainerFormatPng, nullptr, &encoder);
  if (SUCCEEDED(hr)) hr = encoder->Initialize(stream, WICBitmapEncoderNoCache);
  if (SUCCEEDED(hr)) hr = encoder->CreateNewFrame(&frame, nullptr);
  if (SUCCEEDED(hr)) hr = frame->Initialize(nullptr);
  if (SUCCEEDED(hr)) hr = frame->SetSize(w, h);
  if (SUCCEEDED(hr)) hr = frame->SetPixelFormat(&format);
  if (SUCCEEDED(hr)) hr = frame->WritePixels(h, w * 3, UINT(pixels.size()), pixels.data());
  if (SUCCEEDED(hr)) hr = frame->Commit();
  if (SUCCEEDED(hr)) hr = encoder->Commit();
  Release(frame), Release(encoder), Release(stream), Release(factory);
  return SUCCEEDED(hr);
}

struct Shots {
  fs::path folder;
  int w = 1920, h = 1080;
  ID3D11Texture2D* target = nullptr;
  ID3D11RenderTargetView* view = nullptr;
  ImVec2 mouse{-FLT_MAX, -FLT_MAX};
  int bad = 0;

  void Draw(int frames) {
    for (int i = 0; i < frames; ++i) {
      ImGui_ImplDX11_NewFrame();
      ImGui_ImplWin32_NewFrame();
      ImGuiIO& io = ImGui::GetIO();
      io.DisplaySize = ImVec2(float(w), float(h)), io.DeltaTime = 1 / 60.f;
      io.AddMousePosEvent(mouse.x, mouse.y);
      ImGui::NewFrame();
      Frame();
      ImGui::Render();
      g_context->OMSetRenderTargets(1, &view, nullptr);
      g_context->ClearRenderTargetView(view, kClear);
      ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData());
    }
  }
  void Shot(const std::string& name) {
    Draw(4);
    if (!SavePng(target, folder / (name + ".png"))) ++bad;
  }
  void Wait(double seconds) {  // until nothing runs any more, or that long
    const ULONGLONG start = GetTickCount64();
    do Draw(1), Sleep(100);
    while ((app.busy || app.worker.joinable()) && double(GetTickCount64() - start) < seconds * 1000);
  }
  bool Click(const std::string& id) {
    app.places.clear(), app.clicked.clear(), app.bring = id;
    Draw(3);
    app.bring.clear();
    Draw(1);
    const auto at = app.places.find(id);
    if (at == app.places.end()) return AddLog("test: no button " + id), ++bad, false;
    mouse = ImVec2((at->second.x + at->second.z) / 2, (at->second.y + at->second.w) / 2);
    Draw(2);
    ImGui::GetIO().AddMouseButtonEvent(0, true);
    Draw(2);
    ImGui::GetIO().AddMouseButtonEvent(0, false);
    Draw(2);
    mouse = ImVec2(-FLT_MAX, -FLT_MAX);
    if (app.clicked != id) return AddLog("test: the click did not reach " + id), ++bad, false;
    AddLog("test: clicked " + id);
    return true;
  }
};

void GoTo(const std::string& name) {
  const std::string page = name.substr(0, name.find('/')), tab = name.find('/') == std::string::npos ? "" : name.substr(name.find('/') + 1);
  static const char* const kNames[kPageCount] = {"play", "games", "content", "hd", "saves", "help", "install"};
  for (int i = 0; i < kPageCount; ++i)
    if (page == kNames[i]) app.page = i;
  if (page == "content")
    for (size_t i = 0; i < app.tabs.size(); ++i)
      if (app.tabs[i].id == tab) app.tab = int(i);
  if (page == "saves") app.saves_tab = tab == "edit" ? kEditor : tab == "ps2" ? kFromPs2 : kBackups;
  if (page == "help") app.help_tab = tab == "log" ? kLogs : tab == "uninstall" ? kUninstall : kProblems;
}

int Screenshots(Shots s, const std::string& script) {
  std::error_code ec;
  fs::create_directories(s.folder, ec);
  if (!CreateDevice(nullptr)) return 90;
  app.window = MakeWindow(DefWindowProcW, WS_POPUP, RECT{0, 0, 64, 64}, L"");  // never shown
  HWND window = app.window;
  Begin(window);
  D3D11_TEXTURE2D_DESC d{};
  d.Width = UINT(s.w), d.Height = UINT(s.h), d.MipLevels = 1, d.ArraySize = 1, d.Format = DXGI_FORMAT_B8G8R8A8_UNORM, d.SampleDesc.Count = 1, d.BindFlags = D3D11_BIND_RENDER_TARGET;
  g_device->CreateTexture2D(&d, nullptr, &s.target);
  g_device->CreateRenderTargetView(s.target, nullptr, &s.view);
  if (!script.empty()) {
    std::stringstream words(script);
    for (std::string one; std::getline(words, one, ';');) {
      one = Trim(one);
      if (one.rfind("click:", 0) == 0) s.Click(one.substr(6));
      else if (one.rfind("shot:", 0) == 0) s.Shot(one.substr(5));
      else if (one.rfind("wait:", 0) == 0) s.Wait(std::atof(one.c_str() + 5));
      else if (one == "wait") s.Wait(1e9);
      else GoTo(one);
    }
  } else if (app.first_start) {
    int n = 0;
    for (const char* name : {"games", "content/officers", "install"}) GoTo(name), s.Shot("first_start_" + std::to_string(++n));
  } else {
    std::vector<std::string> pages = {"play", "games"};
    for (const Tab& t : app.tabs) pages.push_back(t.id == "hd" ? t.id : "content/" + t.id);
    for (const char* name : {"saves", "saves/edit", "saves/ps2", "help", "help/log", "help/uninstall", "install"}) pages.push_back(name);
    int n = 0;
    for (std::string name : pages) {
      GoTo(name);
      std::replace(name.begin(), name.end(), '/', '_');
      char number[8];
      std::snprintf(number, sizeof number, "%02d_", ++n);
      s.Shot(number + name);
    }
  }
  Release(s.view), Release(s.target);
  End();
  DestroyWindow(window);
  return s.bad ? s.bad : app.problem.empty() && !app.python.empty() ? 0 : 91;
}

int Window(bool test) {
  POINT origin{};
  look::canvas.scale = ImGui_ImplWin32_GetDpiScaleForMonitor(MonitorFromPoint(origin, MONITOR_DEFAULTTOPRIMARY));
  RECT work{};
  SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0);
  const int w = std::min(int(look::Px(1380)), int(work.right - work.left)), h = std::min(int(look::Px(880)), int(work.bottom - work.top));
  const int x = work.left + (work.right - work.left - w) / 2, y = work.top + (work.bottom - work.top - h) / 2;
  app.window = MakeWindow(WindowProc, WS_POPUP | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU | WS_CAPTION, RECT{x, y, x + w, y + h}, L"DW6 Overhaul");
  const MARGINS shadow{0, 0, 0, 1};
  DwmExtendFrameIntoClientArea(app.window, &shadow);
  const BOOL dark = TRUE;
  DwmSetWindowAttribute(app.window, 20, &dark, sizeof dark);
  SetWindowPos(app.window, nullptr, 0, 0, 0, 0, SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER);
  if (!CreateDevice(app.window)) return test || MessageBoxW(nullptr, L"Direct3D 11 is not available on this PC.", L"DW6 Overhaul", MB_OK | MB_ICONERROR), 1;
  CreateView();
  Begin(app.window);
  if (HICON icon = nullptr; app.game_there && PrivateExtractIconsW((GameFolder() / L"DW6_WIN.exe").c_str(), 0, 48, 48, &icon, nullptr, 1, 0) == 1 && icon)
    SendMessageW(app.window, WM_SETICON, ICON_BIG, LPARAM(icon)), SendMessageW(app.window, WM_SETICON, ICON_SMALL, LPARAM(icon));
  if (!test) ShowWindow(app.window, SW_SHOWDEFAULT);
  LookForGames(false);
  int frames = 0;
  HRESULT shown = S_OK;
  for (bool done = false; !done;) {
    if (test && ++frames == 30) SetWindowPos(app.window, nullptr, 0, 0, w - 100, h - 60, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
    if (test && frames == 60) SendMessageW(app.window, WM_DPICHANGED, MAKEWPARAM(192, 192), LPARAM(&work));
    if (test && frames >= 120 && !app.busy) PostMessageW(app.window, WM_CLOSE, 0, 0);
    // Nothing moves by itself: draw when there is input, and now and then for the state of the game.
    if (!app.busy) MsgWaitForMultipleObjects(0, nullptr, FALSE, GetForegroundWindow() == app.window ? 50 : 500, QS_ALLINPUT);
    MSG msg;
    while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) TranslateMessage(&msg), DispatchMessageW(&msg), done |= msg.message == WM_QUIT;
    if (done) break;
    if (IsIconic(app.window)) {
      Sleep(50);
      continue;
    }
    ImGui_ImplDX11_NewFrame();
    ImGui_ImplWin32_NewFrame();
    ImGui::NewFrame();
    Frame();
    ImGui::Render();
    g_context->OMSetRenderTargets(1, &g_view, nullptr);
    g_context->ClearRenderTargetView(g_view, kClear);
    ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData());
    if (const HRESULT hr = g_swap->Present(1, 0); FAILED(hr)) shown = hr;
  }
  if (test) AddLog("window test: " + std::to_string(frames) + " frames, " + (SUCCEEDED(shown) ? "good" : "Present failed"));
  if (app.worker.joinable()) app.worker.join();
  End();
  return FAILED(shown);
}

}  // namespace

ImTextureID IconOf(const fs::path& exe) {
  const auto known = g_icons.find(exe.wstring());
  if (known != g_icons.end()) return ImTextureID(intptr_t(known->second));
  ID3D11ShaderResourceView*& view = g_icons[exe.wstring()];
  HICON icon = nullptr;
  if (!Exists(exe) || PrivateExtractIconsW(exe.c_str(), 0, 256, 256, &icon, nullptr, 1, 0) != 1 || !icon) return 0;
  IWICImagingFactory* factory = nullptr;
  IWICBitmap* bitmap = nullptr;
  IWICFormatConverter* rgba = nullptr;
  UINT w = 0, h = 0;
  HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory));
  if (SUCCEEDED(hr)) hr = factory->CreateBitmapFromHICON(icon, &bitmap);
  if (SUCCEEDED(hr)) hr = factory->CreateFormatConverter(&rgba);
  if (SUCCEEDED(hr)) hr = rgba->Initialize(bitmap, GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone, nullptr, 0, WICBitmapPaletteTypeCustom);
  if (SUCCEEDED(hr)) hr = rgba->GetSize(&w, &h);
  std::vector<BYTE> pixels(size_t(w) * h * 4);
  if (SUCCEEDED(hr) && w) hr = rgba->CopyPixels(nullptr, w * 4, UINT(pixels.size()), pixels.data());
  if (SUCCEEDED(hr) && w) {
    D3D11_TEXTURE2D_DESC d{};
    d.Width = w, d.Height = h, d.MipLevels = 1, d.ArraySize = 1, d.Format = DXGI_FORMAT_R8G8B8A8_UNORM, d.SampleDesc.Count = 1, d.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    const D3D11_SUBRESOURCE_DATA data{pixels.data(), w * 4, 0};
    ID3D11Texture2D* t = nullptr;
    if (SUCCEEDED(g_device->CreateTexture2D(&d, &data, &t))) g_device->CreateShaderResourceView(t, nullptr, &view), t->Release();
  }
  Release(rgba), Release(bitmap), Release(factory);
  DestroyIcon(icon);
  return ImTextureID(intptr_t(view));
}

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR, int) {
  int count = 0;
  LPWSTR* list = CommandLineToArgvW(GetCommandLineW(), &count);
  std::vector<std::wstring> args(list + 1, list + count);
  LocalFree(list);
  // Not the launcher at all then, but the tool that packs and unpacks textures for tools/upscale: nothing else is touched.
  if (!args.empty() && args[0] == L"--texture-tool") {
    std::vector<std::string> words;
    for (size_t i = 1; i < args.size(); ++i) {
      std::string word(args[i].size() * 4 + 1, '\0');  // in the code page its file functions take
      word.resize(size_t(WideCharToMultiByte(CP_ACP, 0, args[i].c_str(), int(args[i].size()), word.data(), int(word.size()), nullptr, nullptr)));
      words.push_back(word);
    }
    return TextureTool(words);
  }
  (void)CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
  bool play = false, dry = false, first = false, search = true, test = false;
  std::string script, game;
  Shots shots;
  app.folders = FindFolders();
  int folders = 0;
  for (size_t i = 0; i < args.size(); ++i) {
    const std::wstring& a = args[i];
    const auto next = [&]() -> std::wstring { return i + 1 < args.size() ? args[++i] : L""; };
    if (a == L"--play") play = true;
    else if (a == L"--dry-run") dry = true;
    else if (a == L"--first-start") first = true;
    else if (a == L"--no-search") search = false;
    else if (a == L"--only-pc") app.only_pc = true;
    else if (a == L"--window-test") test = true;
    else if (a == L"--screenshot") shots.folder = next();
    else if (a == L"--game-closed") app.game_closed = true;
    else if (a == L"--do") script = Narrow(next());
    else if (a == L"--size") std::swscanf(next().c_str(), L"%dx%d", &shots.w, &shots.h);
    else if (a == L"--scale") look::canvas.scale = float(_wtof(next().c_str()));
    else if (a == L"--game") game = Narrow(next()), ++folders;
    else if (a == L"--data") app.folders.data = next(), ++folders;
    else if (a == L"--pick") app.test_pick = next();
    else if (a == L"--saves") app.folders.saves = next(), ++folders;
    else if (a == L"--backups") app.folders.backups = next(), ++folders;
    else if (a == L"--root") app.folders.root = next();
    else if (a == L"--bin-dir") app.bin_dir = next();
    else return 2;                              // a word it does not know must not open the window (docs/launcher.md)
  }
  app.still = !shots.folder.empty();
  app.may_write = app.still && !script.empty() && folders == 4;
  app.game_closed &= app.may_write;
  LoadAll();
  if (!game.empty())
    if (Game* g = FindGame("pc")) g->path = app.only_game = game, app.settings.Set("game", Json::Of(game)), SaveSettings(), Rescan();  // the manager reads the path from the settings
  if (play) return PlayHeadless(dry) ? 0 : 1;
  if (first) app.first_start = true;
  if (!game.empty() && !first) app.first_start = !app.overhaul;
  if (app.still) {
    if (search) LookForGames(true);
    return Screenshots(shots, script);
  }
  if (app.first_start) app.page = kGames;
  ImGui_ImplWin32_EnableDpiAwareness();
  return Window(test);
}
