// What the game sees of an MP4 movie. See movie_shell.h and docs/re/movies.md §6.
//
// The game touches its movie player only through five COM interfaces and a handful of the renderer filter's
// fields. OpenMp4 fills the player with an object of our own that has them, so starting, skipping, the end of
// the movie, the volume, the subtitle clock and the teardown need no further patches. Everything here runs on
// the game's thread.
#include "video/movie_shell.h"

#include <windows.h>
#include <control.h>
#include <strmif.h>

#include <cstring>
#include <memory>

#include "core/log.h"
#include "video/movie_player.h"
#include "video/movie_surface.h"

namespace dw6::video {
namespace {

constexpr long kEventComplete = 1;  // EC_COMPLETE

// ksg2::CDX9Texture, as its constructor (FUN_00629b90) fills it for a one-level 2D texture. The sprite batcher
// reads the texture pointer and the sampler bytes, the movie draw the size; no method is called.
struct GameTexture {
  void* const* vtable;
  int32_t refs;
  IDirect3DTexture9* d3d;                   // +0x08
  uint32_t unused0c;
  uint16_t filter, address;                 // +0x10: 0x11 each
  uint32_t sampler14, sampler18, unused1c;  // +0x14: 0
  uint16_t width, height;                   // +0x20
  uint16_t depth, levels;                   // +0x24
  uint32_t unused28[4];
};
// The renderer filter's fields the game reads.
struct GameRenderer {
  uint8_t unused[0x160];
  GameTexture* texture;       // +0x160
  int32_t width, height;      // +0x164
  int32_t pitch;              // +0x16C
  void* lock;                 // +0x170: null, the game then takes no lock
  uint8_t tail[0x1A0 - 0x174];
};
static_assert(sizeof(void*) != 4 || (offsetof(GameTexture, width) == 0x20 && offsetof(GameTexture, filter) == 0x10 &&
                                     offsetof(GameRenderer, texture) == 0x160 && offsetof(GameRenderer, lock) == 0x170));

HRESULT STDMETHODCALLTYPE NoMethod() { return E_NOTIMPL; }
void* const kNoMethods[8] = {reinterpret_cast<void*>(&NoMethod)};

class Shell;
Shell* g_current = nullptr;  // the open MP4 movie; the game plays one at a time

class Shell final : public IMediaControl, public IMediaSeeking, public IMediaEvent, public IBasicAudio {
 public:
  Shell(std::shared_ptr<MoviePlayer> movie, const wchar_t* path, GetDeviceFn device)
      : movie_(std::move(movie)), path_(path), device_(device) {
    const MovieInfo& info = movie_->Info();
    texture_.vtable = kNoMethods;
    texture_.refs = 0x10000;
    texture_.filter = texture_.address = 0x11;
    texture_.width = static_cast<uint16_t>(info.width);
    texture_.height = static_cast<uint16_t>(info.height);
    texture_.depth = texture_.levels = 1;
    renderer_.texture = &texture_;
    renderer_.width = info.width;
    renderer_.height = info.height;
    renderer_.pitch = info.width * 3;
  }

  void Attach(GameMoviePlayer* player, float frame_rate) {
    refs_ = 5;  // one per interface slot
    player->state = 1;
    player->graph = static_cast<IMediaControl*>(this);
    player->control = static_cast<IMediaControl*>(this);
    player->seeking = static_cast<IMediaSeeking*>(this);
    player->event = static_cast<IMediaEvent*>(this);
    player->filter = static_cast<IMediaControl*>(this);
    player->renderer = &renderer_;
    player->frame_rate = frame_rate;
    player->rect[2] = renderer_.width;
    player->rect[3] = renderer_.height;
    player->aspect = static_cast<float>(renderer_.width) / static_cast<float>(renderer_.height);
    player->loop = 0;
    g_current = this;
  }

  bool EnsureSurface() {
    if (surface_.texture()) return true;
    IDirect3DDevice9* dev = device_ ? device_() : nullptr;
    if (!dev || dev->TestCooperativeLevel() != D3D_OK) return false;
    if (surface_failures_ >= 3) return false;
    if (!surface_.Create(dev, movie_->Info())) {
      ++surface_failures_;
      return false;
    }
    texture_.d3d = surface_.texture();
    return true;
  }

  QuadState Prepare(IDirect3DDevice9* dev) {
    if (!surface_.texture()) return QuadState::kNothing;
    MovieFrame frame;
    if (movie_->AcquireFrame(&frame)) {
      if (surface_.Update(dev, frame)) drawn_ = true;
      movie_->ReleaseFrame();
    }
    return drawn_ ? QuadState::kReady : QuadState::kNothing;
  }

  void ReleaseSurface() {
    surface_.Release();
    texture_.d3d = nullptr;
    drawn_ = false;
  }

  // IUnknown
  HRESULT STDMETHODCALLTYPE QueryInterface(REFIID iid, void** out) override {
    if (!out) return E_POINTER;
    if (iid == __uuidof(IBasicAudio)) *out = static_cast<IBasicAudio*>(this);
    else if (iid == __uuidof(IMediaControl) || iid == IID_IUnknown) *out = static_cast<IMediaControl*>(this);
    else if (iid == __uuidof(IMediaSeeking)) *out = static_cast<IMediaSeeking*>(this);
    else if (iid == __uuidof(IMediaEvent)) *out = static_cast<IMediaEvent*>(this);
    else return *out = nullptr, E_NOINTERFACE;
    AddRef();
    return S_OK;
  }
  ULONG STDMETHODCALLTYPE AddRef() override { return ++refs_; }
  ULONG STDMETHODCALLTYPE Release() override {
    const ULONG left = --refs_;
    if (!left) delete this;
    return left;
  }

  // IDispatch: the game does not use it.
  HRESULT STDMETHODCALLTYPE GetTypeInfoCount(UINT*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetTypeInfo(UINT, LCID, ITypeInfo**) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetIDsOfNames(REFIID, LPOLESTR*, UINT, LCID, DISPID*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE Invoke(DISPID, REFIID, LCID, WORD, DISPPARAMS*, VARIANT*, EXCEPINFO*, UINT*) override {
    return E_NOTIMPL;
  }

  // IMediaControl: Run after opening; Stop on a skip and before closing.
  HRESULT STDMETHODCALLTYPE Run() override {
    movie_->Run();
    return S_OK;
  }
  HRESULT STDMETHODCALLTYPE Stop() override {
    movie_->Stop();
    return S_OK;
  }
  HRESULT STDMETHODCALLTYPE Pause() override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetState(LONG, OAFilterState*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE RenderFile(BSTR) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE AddSourceFilter(BSTR, IDispatch**) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE get_FilterCollection(IDispatch**) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE get_RegFilterCollection(IDispatch**) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE StopWhenReady() override { return E_NOTIMPL; }

  // IMediaEvent: polled every frame with a zero timeout.
  HRESULT STDMETHODCALLTYPE GetEvent(long* code, LONG_PTR* p1, LONG_PTR* p2, long) override {
    EnsureSurface();
    if (complete_sent_ || !movie_->Finished()) return E_ABORT;
    complete_sent_ = true;
    *code = kEventComplete;
    *p1 = *p2 = 0;
    return S_OK;
  }
  HRESULT STDMETHODCALLTYPE FreeEventParams(long, LONG_PTR, LONG_PTR) override { return S_OK; }
  HRESULT STDMETHODCALLTYPE GetEventHandle(OAEVENT*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE WaitForCompletion(long, long*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE CancelDefaultHandling(long) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE RestoreDefaultHandling(long) override { return E_NOTIMPL; }

  // IMediaSeeking: the position times the subtitles.
  HRESULT STDMETHODCALLTYPE GetCurrentPosition(LONGLONG* now) override {
    *now = movie_->Position();
    return S_OK;
  }
  HRESULT STDMETHODCALLTYPE GetDuration(LONGLONG* duration) override {
    *duration = movie_->Info().duration;
    return S_OK;
  }
  HRESULT STDMETHODCALLTYPE GetCapabilities(DWORD* caps) override { return *caps = 0, S_OK; }
  HRESULT STDMETHODCALLTYPE CheckCapabilities(DWORD*) override { return E_FAIL; }
  HRESULT STDMETHODCALLTYPE IsFormatSupported(const GUID*) override { return S_FALSE; }
  HRESULT STDMETHODCALLTYPE QueryPreferredFormat(GUID*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetTimeFormat(GUID*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE IsUsingTimeFormat(const GUID*) override { return S_FALSE; }
  HRESULT STDMETHODCALLTYPE SetTimeFormat(const GUID*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetStopPosition(LONGLONG*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE ConvertTimeFormat(LONGLONG*, const GUID*, LONGLONG, const GUID*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE SetPositions(LONGLONG*, DWORD, LONGLONG*, DWORD) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetPositions(LONGLONG*, LONGLONG*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetAvailable(LONGLONG*, LONGLONG*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE SetRate(double) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetRate(double*) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE GetPreroll(LONGLONG*) override { return E_NOTIMPL; }

  // IBasicAudio: FUN_00622f60 sets the volume in 1/100 dB.
  HRESULT STDMETHODCALLTYPE put_Volume(long volume) override {
    volume_ = volume;
    movie_->SetVolume(volume);
    return S_OK;
  }
  HRESULT STDMETHODCALLTYPE get_Volume(long* volume) override { return *volume = volume_, S_OK; }
  HRESULT STDMETHODCALLTYPE put_Balance(long) override { return E_NOTIMPL; }
  HRESULT STDMETHODCALLTYPE get_Balance(long*) override { return E_NOTIMPL; }

 private:
  ~Shell() {
    if (g_current == this) g_current = nullptr;
    const double at = movie_->Position() / 1e7;
    movie_->Close();
    ReleaseSurface();
    const MovieStats s = movie_->Stats();
    LOG("movie: %ls closed at %.2f of %.2f s%s: %u frames shown, %u dropped, %u sound gaps", path_.c_str(), at,
        movie_->Info().duration / 1e7, s.failed ? " (decoding failed)" : "", s.shown, s.dropped, s.audio_gaps);
  }

  ULONG refs_ = 0;
  std::shared_ptr<MoviePlayer> movie_;
  std::wstring path_;
  GetDeviceFn device_;
  MovieSurface surface_;
  int surface_failures_ = 0;
  GameTexture texture_{};
  GameRenderer renderer_{};
  long volume_ = 0;
  bool complete_sent_ = false, drawn_ = false;
};

}  // namespace

bool OpenMp4(GameMoviePlayer* player, const wchar_t* path, float frame_rate, GetDeviceFn device, std::string* why,
             const OpenOptions& options) {
  std::shared_ptr<MoviePlayer> movie = MoviePlayer::Open(path, why, options);
  if (!movie) return false;
  const MovieInfo info = movie->Info();
  auto* shell = new Shell(std::move(movie), path, device);
  shell->AddRef();
  if (!shell->EnsureSurface()) {  // no textures, no picture: leave it to the stock player
    *why = "no movie textures";
    shell->Release();
    return false;
  }
  shell->Attach(player, frame_rate);
  static const char* const kMatrix[] = {"BT.601", "BT.709", "BT.2020"};
  LOG("movie: playing %ls: %s %dx%d %.3f fps %s, %s%s %s range, %s decoding, sound %d ch %d Hz, %.2f s", path, info.codec,
      info.width, info.height, info.fps, info.ten_bit ? "10-bit" : "8-bit", kMatrix[static_cast<int>(info.matrix)],
      info.matrix_tagged ? "" : " (untagged)", info.full_range ? "full" : "limited", info.decoder, info.channels,
      info.sample_rate, info.duration / 1e7);
  return true;
}

QuadState PrepareQuad(IDirect3DDevice9* dev) { return g_current && dev ? g_current->Prepare(dev) : QuadState::kStock; }

void OnBeforeReset() {
  if (g_current) g_current->ReleaseSurface();
}

}  // namespace dw6::video
