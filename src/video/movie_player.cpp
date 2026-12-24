// MP4 movie playback through Media Foundation. See movie_player.h and docs/re/movies.md §6.
//
// Two threads per movie. The decode thread owns the source reader: it keeps about a second of sound and a few
// frames ahead, and drops frames that are already late, so it follows the clock even when nothing draws (a lost
// device, a stalled window). The audio thread feeds a shared-mode WASAPI stream and steers the clock from the
// device's own position. The game's thread only takes finished frames.
//
// Media Foundation is loaded at run time: Windows N editions lack it, and the DLL must still load there.
#include "video/movie_player.h"

#include <audioclient.h>
#include <d3d10_1.h>  // ID3D10Multithread
#include <d3d11.h>
#include <mfapi.h>
#include <mferror.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <mmdeviceapi.h>
#include <wrl/client.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <exception>
#include <mutex>
#include <thread>
#include <vector>

#include "core/log.h"
#include "video/mp4_edits.h"

namespace dw6::video {

using Microsoft::WRL::ComPtr;

namespace {

constexpr int64_t kSecond = 10'000'000;  // 100 ns units
constexpr int64_t kMs = kSecond / 1000;
constexpr DWORD kVideo = static_cast<DWORD>(MF_SOURCE_READER_FIRST_VIDEO_STREAM);
constexpr DWORD kAudio = static_cast<DWORD>(MF_SOURCE_READER_FIRST_AUDIO_STREAM);
constexpr DWORD kAll = static_cast<DWORD>(MF_SOURCE_READER_ALL_STREAMS);
constexpr int kMaxWidth = 4096, kMaxHeight = 2304;
constexpr int kReserveMb = 400;                       // address space left to the game while a movie plays
constexpr int64_t kSmallModePixelRate = 1920LL * 1088 * 61;  // the single-threaded mode's limit
constexpr DWORD kOpenTimeoutMs = 10000;
constexpr DWORD kCloseTimeoutMs = 3000;

int64_t Now() {
  static const int64_t freq = [] {
    LARGE_INTEGER f;
    QueryPerformanceFrequency(&f);
    return f.QuadPart;
  }();
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  return t.QuadPart / freq * kSecond + t.QuadPart % freq * kSecond / freq;
}

struct MfApi {
  decltype(&::MFStartup) Startup;
  decltype(&::MFShutdown) Shutdown;
  decltype(&::MFCreateAttributes) CreateAttributes;
  decltype(&::MFCreateMediaType) CreateMediaType;
  decltype(&::MFCreateDXGIDeviceManager) CreateDXGIDeviceManager;
  decltype(&::MFCreateSourceReaderFromURL) CreateSourceReaderFromURL;
  bool ok = false;
};

template <typename T>
bool Resolve(HMODULE module, const char* name, T* out) {
  *out = module ? reinterpret_cast<T>(reinterpret_cast<void*>(GetProcAddress(module, name))) : nullptr;
  return *out != nullptr;
}

const MfApi& Mf() {
  static const MfApi api = [] {
    MfApi a{};
    const HMODULE plat = LoadLibraryExW(L"mfplat.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    const HMODULE rw = LoadLibraryExW(L"mfreadwrite.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    a.ok = Resolve(plat, "MFStartup", &a.Startup) && Resolve(plat, "MFShutdown", &a.Shutdown) &&
           Resolve(plat, "MFCreateAttributes", &a.CreateAttributes) &&
           Resolve(plat, "MFCreateMediaType", &a.CreateMediaType) &&
           Resolve(rw, "MFCreateSourceReaderFromURL", &a.CreateSourceReaderFromURL);
    Resolve(plat, "MFCreateDXGIDeviceManager", &a.CreateDXGIDeviceManager);  // Windows 8+; hardware mode only
    return a;
  }();
  return api;
}

std::string Hr(const char* what, HRESULT hr) {
  char text[128];
  const char* hint = hr == MF_E_TOPO_CODEC_NOT_FOUND || hr == MF_E_INVALIDMEDIATYPE ? ", no codec installed for it"
                     : hr == MF_E_UNSUPPORTED_BYTESTREAM_TYPE                       ? ", not a known media file"
                                                                                    : "";
  std::snprintf(text, sizeof(text), "%s: %08lX%s", what, static_cast<unsigned long>(hr), hint);
  return text;
}

// Interleaved float samples between the two threads.
class SampleRing {
 public:
  void Init(int channels, size_t frames) {
    channels_ = channels;
    data_.assign(frames * channels, 0.f);
  }
  void Clear() {
    std::lock_guard lock(mutex_);
    head_ = count_ = 0;
  }
  size_t Fill() const {
    std::lock_guard lock(mutex_);
    return count_ / channels_;
  }
  size_t Room() const {
    std::lock_guard lock(mutex_);
    return (data_.size() - count_) / channels_;
  }
  void Write(const float* src, size_t frames) {  // src null: silence. The caller has checked Room.
    std::lock_guard lock(mutex_);
    size_t n = (std::min)(frames * channels_, data_.size() - count_);
    while (n) {
      const size_t at = (head_ + count_) % data_.size();
      const size_t run = (std::min)(n, data_.size() - at);
      if (src) std::memcpy(&data_[at], src, run * sizeof(float)), src += run;
      else std::memset(&data_[at], 0, run * sizeof(float));
      count_ += run;
      n -= run;
    }
  }
  size_t Read(float* dst, size_t frames) {
    std::lock_guard lock(mutex_);
    size_t n = (std::min)(frames * channels_, count_);
    const size_t got = n / channels_;
    while (n) {
      const size_t run = (std::min)(n, data_.size() - head_);
      std::memcpy(dst, &data_[head_], run * sizeof(float));
      dst += run;
      head_ = (head_ + run) % data_.size();
      count_ -= run;
      n -= run;
    }
    return got;
  }

 private:
  mutable std::mutex mutex_;
  std::vector<float> data_;
  size_t channels_ = 1, head_ = 0, count_ = 0;
};

struct Slot {
  std::unique_ptr<uint8_t[]> data;
  int64_t pts = 0;
  enum { kFree, kReady, kHeld } state = kFree;
};

const char* ModeName(DecoderMode mode) {
  switch (mode) {
    case DecoderMode::kSoftware: return "software";
    case DecoderMode::kHardware: return "hardware (D3D11)";
    default: return "software, low memory";
  }
}

class Player final : public MoviePlayer {
 public:
  Player(const wchar_t* path, const OpenOptions& options) : path_(path), options_(options) {
    opened_ = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    decode_done_ = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    audio_ready_ = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    audio_done_ = CreateEventW(nullptr, TRUE, TRUE, nullptr);  // reset when the thread starts
    audio_wake_ = CreateEventW(nullptr, FALSE, FALSE, nullptr);
  }
  ~Player() override {
    for (HANDLE h : {opened_, decode_done_, audio_ready_, audio_done_, audio_wake_})
      if (h) CloseHandle(h);
  }

  bool Start(const std::shared_ptr<Player>& self, std::string* why) {
    // The threads hold a reference: a thread that outlives its timeout never touches freed memory.
    std::thread([self] { self->DecodeThread(self); }).detach();
    if (WaitForSingleObject(opened_, kOpenTimeoutMs) != WAIT_OBJECT_0) {
      Stop();
      *why = "timed out while opening";
      return false;
    }
    if (!open_ok_) {
      Close();
      *why = error_;
    }
    return open_ok_;
  }

  const MovieInfo& Info() const override { return info_; }

  void Run() override {
    std::lock_guard lock(mutex_);
    if (running_ || stop_) return;
    running_ = true;
    if (!audio_ok_) clock_.Start(Now(), 0);  // with sound, the audio thread starts it
    SetEvent(audio_wake_);
    wake_.notify_all();
  }

  void Stop() override {
    std::lock_guard lock(mutex_);
    if (!stop_) stopped_at_ = clock_.started() ? clock_.At(Now()) : 0;
    stop_ = true;
    SetEvent(audio_wake_);
    wake_.notify_all();
  }

  void Close() override {
    Stop();
    const HANDLE threads[] = {decode_done_, audio_done_};
    if (WaitForMultipleObjects(2, threads, TRUE, kCloseTimeoutMs) == WAIT_TIMEOUT)
      LOG("movie: a decoder thread did not stop in time, left behind");
  }

  void SetVolume(long centibels) override {
    gain_ = centibels <= -10000 ? 0.f : std::pow(10.f, static_cast<float>((std::min)(centibels, 0L)) / 2000.f);
  }

  int64_t Position() const override {
    std::lock_guard lock(mutex_);
    return PositionLocked();
  }

  bool Finished() const override {
    std::lock_guard lock(mutex_);
    if (stop_ || stats_.failed) return true;
    return video_eos_ && (!info_.has_audio || audio_eos_) && PositionLocked() >= (std::max)(video_end_, audio_end_);
  }

  bool AcquireFrame(MovieFrame* out) override {
    std::lock_guard lock(mutex_);
    if (stop_) return false;
    const int64_t due = PositionLocked() + 8 * kMs;  // half a 60 Hz frame: the nearest one, not the previous one
    Slot* best = nullptr;
    for (Slot& s : slots_) {
      if (s.state != Slot::kReady) continue;
      if (!first_taken_ ? (!best || s.pts < best->pts)  // the first picture, whatever its time is
                        : (s.pts <= due && (!best || s.pts > best->pts)))
        best = &s;
    }
    if (!best) return false;
    for (Slot& s : slots_)
      if (&s != best && s.state == Slot::kReady && s.pts < best->pts) s.state = Slot::kFree, ++stats_.dropped;
    first_taken_ = true;
    best->state = Slot::kHeld;
    ++stats_.shown;
    out->luma = best->data.get();
    out->pitch = info_.width * (info_.ten_bit ? 2 : 1);
    out->chroma = out->luma + static_cast<size_t>(out->pitch) * info_.height;
    out->pts = best->pts;
    wake_.notify_all();
    return true;
  }

  void ReleaseFrame() override {
    std::lock_guard lock(mutex_);
    for (Slot& s : slots_)
      if (s.state == Slot::kHeld) s.state = Slot::kFree;
    wake_.notify_all();
  }

  MovieStats Stats() const override {
    std::lock_guard lock(mutex_);
    return stats_;
  }

 private:
  int64_t PositionLocked() const {
    if (stop_) return stopped_at_;
    return clock_.started() ? clock_.At(Now()) : 0;
  }
  bool Stopped() const {
    std::lock_guard lock(mutex_);
    return stop_;
  }

  // ---- decode thread ----

  void DecodeThread(const std::shared_ptr<Player>& self) {
    const HRESULT com = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    bool started = false;
    if (!Mf().ok) {
      error_ = "Media Foundation is not installed (Windows N: add the Media Feature Pack)";
    } else if (const HRESULT hr = Mf().Startup(MF_VERSION, MFSTARTUP_LITE); FAILED(hr)) {
      error_ = Hr("MFStartup", hr);
    } else {
      started = true;
      try {
        open_ok_ = OpenFile(self);
      } catch (const std::exception& e) {  // no memory or no thread
        open_ok_ = Fail(e.what());
        if (audio_ready_ && WaitForSingleObject(audio_ready_, 0) != WAIT_OBJECT_0) SetEvent(audio_done_);
      }
    }
    SetEvent(opened_);
    if (open_ok_) DecodeLoop();
    reader_.Reset();
    dxgi_manager_.Reset();
    if (started) Mf().Shutdown();
    if (SUCCEEDED(com)) CoUninitialize();
    SetEvent(decode_done_);
  }

  bool OpenFile(const std::shared_ptr<Player>& self) {
    // A reader without a decoder: what is in the file.
    if (!CreateReader(DecoderMode::kSoftware)) return false;
    ComPtr<IMFMediaType> native;
    HRESULT hr = reader_->GetNativeMediaType(kVideo, 0, &native);
    if (FAILED(hr)) return Fail(Hr("no video stream", hr));
    GUID sub{};
    native->GetGUID(MF_MT_SUBTYPE, &sub);
    const bool hevc = sub == MFVideoFormat_HEVC || sub == MFVideoFormat_HEVC_ES;
    std::snprintf(info_.codec, sizeof(info_.codec), "%.4s", reinterpret_cast<const char*>(&sub.Data1));
    UINT32 w = 0, h = 0, num = 0, den = 0, profile = 0;
    MFGetAttributeSize(native.Get(), MF_MT_FRAME_SIZE, &w, &h);
    if (SUCCEEDED(MFGetAttributeRatio(native.Get(), MF_MT_FRAME_RATE, &num, &den)) && den)
      info_.fps = static_cast<double>(num) / den;
    native->GetUINT32(MF_MT_MPEG2_PROFILE, &profile);
    native->GetUINT32(MF_MT_YUV_MATRIX, &file_matrix_);
    native->GetUINT32(MF_MT_VIDEO_NOMINAL_RANGE, &file_range_);
    native->GetUINT32(MF_MT_TRANSFER_FUNCTION, &file_transfer_);
    want_ten_bit_ = hevc && profile == 2;  // Main 10
    if (w < 16 || h < 16 || w > kMaxWidth || h > kMaxHeight) {
      char text[96];
      std::snprintf(text, sizeof(text), "%ux%u is outside the supported sizes (up to %dx%d)", w, h, kMaxWidth, kMaxHeight);
      return Fail(text);
    }
    PROPVARIANT dur;
    PropVariantInit(&dur);
    if (SUCCEEDED(reader_->GetPresentationAttribute(static_cast<DWORD>(MF_SOURCE_READER_MEDIASOURCE), MF_PD_DURATION, &dur)) &&
        dur.vt == VT_UI8)
      info_.duration = static_cast<int64_t>(dur.uhVal.QuadPart);
    PropVariantClear(&dur);
    ComPtr<IMFMediaType> audio;
    info_.has_audio = SUCCEEDED(reader_->GetNativeMediaType(kAudio, 0, &audio));
    reader_.Reset();
    offsets_ = mp4::ReadOffsets(path_.c_str());

    // The decoder modes in order of preference: the first one that fits in the address space and decodes a frame.
    MEMORYSTATUSEX mem{sizeof(mem)};
    GlobalMemoryStatusEx(&mem);
    const int free_mb = static_cast<int>(mem.ullAvailVirtual >> 20);
    SYSTEM_INFO si;
    GetSystemInfo(&si);
    const int slot_mb = static_cast<int>((static_cast<int64_t>(w) * h * 3 / 2 * (want_ten_bit_ ? 2 : 1) * SlotCount(w, h)) >> 20);
    std::string reasons;
    for (DecoderMode mode : {DecoderMode::kSoftware, DecoderMode::kHardware, DecoderMode::kSoftwareSmall}) {
      if (Stopped()) return Fail("stopped");
      if (options_.only_mode >= 0 && options_.only_mode != static_cast<int>(mode)) continue;
      const int need = slot_mb + DecoderMegabytes(mode, hevc, w, h, static_cast<int>(si.dwNumberOfProcessors),
                                                  GetModuleHandleW(L"d3d11.dll") != nullptr);
      char text[160];
      if (free_mb < need + kReserveMb) {
        std::snprintf(text, sizeof(text), "%s%s decoding needs %d MB, %d MB free", reasons.empty() ? "" : "; ",
                      ModeName(mode), need, free_mb);
        reasons += text;
        continue;
      }
      if (mode == DecoderMode::kSoftwareSmall && static_cast<double>(w) * h * info_.fps > kSmallModePixelRate) {
        reasons += "; too large for low-memory decoding";
        continue;
      }
      error_.clear();
      if (OpenWith(mode, self)) {
        info_.decoder = ModeName(mode);
        LOG("movie: %d MB of address space free, %s decoding needs about %d MB", free_mb, info_.decoder, need);
        return true;
      }
      reasons += (reasons.empty() ? "" : "; ") + std::string(ModeName(mode)) + ": " + error_;
      ResetDecodeState();
    }
    return Fail(reasons);
  }

  bool Fail(const std::string& why) {
    error_ = why;
    return false;
  }

  static int SlotCount(int w, int h) { return w * h > 1920 * 1088 ? 3 : 4; }

  bool CreateReader(DecoderMode mode) {
    ComPtr<IMFAttributes> attr;
    HRESULT hr = Mf().CreateAttributes(&attr, 2);
    if (FAILED(hr)) return Fail(Hr("MFCreateAttributes", hr));
    if (mode == DecoderMode::kSoftwareSmall) attr->SetUINT32(MF_LOW_LATENCY, TRUE);
    if (mode == DecoderMode::kHardware) {
      if (!CreateDeviceManager()) return false;
      attr->SetUnknown(MF_SOURCE_READER_D3D_MANAGER, dxgi_manager_.Get());
    }
    hr = Mf().CreateSourceReaderFromURL(path_.c_str(), attr.Get(), &reader_);
    return SUCCEEDED(hr) || Fail(Hr("cannot open the file", hr));
  }

  bool CreateDeviceManager() {
    const HMODULE d3d11 = LoadLibraryExW(L"d3d11.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    decltype(&::D3D11CreateDevice) create;
    if (!Mf().CreateDXGIDeviceManager || !Resolve(d3d11, "D3D11CreateDevice", &create)) return Fail("no Direct3D 11");
    ComPtr<ID3D11Device> device;
    HRESULT hr = create(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, D3D11_CREATE_DEVICE_VIDEO_SUPPORT, nullptr, 0,
                        D3D11_SDK_VERSION, &device, nullptr, nullptr);
    if (FAILED(hr)) return Fail(Hr("D3D11CreateDevice", hr));
    ComPtr<ID3D10Multithread> guard;
    if (SUCCEEDED(device.As(&guard))) guard->SetMultithreadProtected(TRUE);
    UINT token = 0;
    hr = Mf().CreateDXGIDeviceManager(&token, &dxgi_manager_);
    if (SUCCEEDED(hr)) hr = dxgi_manager_->ResetDevice(device.Get(), token);
    return SUCCEEDED(hr) || Fail(Hr("DXGI device manager", hr));
  }

  bool OpenWith(DecoderMode mode, const std::shared_ptr<Player>& self) {
    if (!CreateReader(mode)) return false;
    reader_->SetStreamSelection(kAll, FALSE);
    reader_->SetStreamSelection(kVideo, TRUE);
    HRESULT hr = MF_E_INVALIDMEDIATYPE;
    if (want_ten_bit_) hr = SetVideoFormat(MFVideoFormat_P010);
    if (FAILED(hr)) hr = SetVideoFormat(MFVideoFormat_NV12);
    if (FAILED(hr)) return Fail(Hr("video decoder", hr));
    if (!ReadVideoFormat()) return false;
    if (info_.has_audio && !SetAudioFormat()) return false;

    // One decoded frame proves the decoder; the sound's first moments come along.
    for (int k = 0; k < 2000 && !AnyReady(); ++k) {
      if (Stopped()) return Fail("stopped");
      if (video_eos_) return Fail("no picture in the file");
      if (!ReadVideo(true)) return false;
    }
    if (!AnyReady()) return Fail("no picture in the file");
    while (info_.has_audio && !audio_eos_ && ring_.Fill() < static_cast<size_t>(info_.sample_rate) / 2)
      if (!ReadAudio()) return false;
    if (info_.has_audio && WaitForSingleObject(audio_ready_, 0) != WAIT_OBJECT_0) {
      ResetEvent(audio_done_);
      std::thread([self] { self->AudioThread(); }).detach();
      WaitForSingleObject(audio_ready_, kOpenTimeoutMs / 2);
      if (!audio_ok_) {  // the picture runs on the performance counter
        LOG("movie: no sound device (%08lX), playing without sound", static_cast<unsigned long>(audio_hr_));
        reader_->SetStreamSelection(kAudio, FALSE);
        info_.has_audio = false;
      }
    }
    return true;
  }

  void ResetDecodeState() {  // before the next decoder mode
    std::lock_guard lock(mutex_);
    reader_.Reset();
    dxgi_manager_.Reset();
    slots_.clear();
    video_eos_ = audio_eos_ = false;
    video_end_ = audio_end_ = 0;
    audio_written_ = 0;
    size_known_ = false;
    stats_ = {};
    ring_.Clear();
  }

  HRESULT SetVideoFormat(const GUID& sub) {
    ComPtr<IMFMediaType> type;
    HRESULT hr = Mf().CreateMediaType(&type);
    if (FAILED(hr)) return hr;
    type->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Video);
    type->SetGUID(MF_MT_SUBTYPE, sub);
    return reader_->SetCurrentMediaType(kVideo, nullptr, type.Get());
  }

  // The decoder's output type: again after each change it reports (a 1080p stream turns out to be 1088 lines
  // with a 1080-line aperture only once the first frame is decoded).
  bool ReadVideoFormat() {
    ComPtr<IMFMediaType> type;
    HRESULT hr = reader_->GetCurrentMediaType(kVideo, &type);
    if (FAILED(hr)) return Fail(Hr("video type", hr));
    GUID sub{};
    type->GetGUID(MF_MT_SUBTYPE, &sub);
    const bool ten = sub == MFVideoFormat_P010;
    if (!ten && sub != MFVideoFormat_NV12) return Fail("unexpected decoder output format");
    UINT32 w = 0, h = 0, stride = 0, value = 0;
    MFGetAttributeSize(type.Get(), MF_MT_FRAME_SIZE, &w, &h);
    int x0 = 0, y0 = 0, vw = static_cast<int>(w), vh = static_cast<int>(h);
    MFVideoArea area{};
    if (SUCCEEDED(type->GetBlob(MF_MT_MINIMUM_DISPLAY_APERTURE, reinterpret_cast<UINT8*>(&area), sizeof(area), nullptr)) &&
        area.Area.cx > 0 && area.Area.cy > 0) {
      x0 = area.OffsetX.value & ~1;
      y0 = area.OffsetY.value & ~1;
      vw = area.Area.cx;
      vh = area.Area.cy;
    }
    vw &= ~1;
    vh &= ~1;
    if (vw < 16 || vh < 16 || x0 < 0 || y0 < 0 || x0 + vw > static_cast<int>(w) || y0 + vh > static_cast<int>(h))
      return Fail("bad picture size");
    if (FAILED(type->GetUINT32(MF_MT_DEFAULT_STRIDE, &stride)) || static_cast<int>(stride) <= 0)
      stride = w * (ten ? 2 : 1);
    if (stride < w * (ten ? 2u : 1u)) return Fail("bad stride");
    // The HEVC decoder reports only some of the colour tags; the file's own type then has the rest.
    if (FAILED(type->GetUINT32(MF_MT_TRANSFER_FUNCTION, &value)) || !value) value = file_transfer_;
    if (value == MFVideoTransFunc_2084 || value == MFVideoTransFunc_HLG)
      return Fail("HDR video (PQ / HLG) is not supported, use an SDR file");

    std::lock_guard lock(mutex_);
    if (size_known_ && (vw != info_.width || vh != info_.height || ten != info_.ten_bit))
      return Fail("the picture size changes inside the file");
    coded_height_ = static_cast<int>(h);
    stride_ = static_cast<int>(stride);
    crop_x_ = x0;
    crop_y_ = y0;
    info_.width = vw;
    info_.height = vh;
    info_.ten_bit = ten;
    info_.matrix_tagged = true;
    if (FAILED(type->GetUINT32(MF_MT_YUV_MATRIX, &value)) || !value) value = file_matrix_;
    if (value == MFVideoTransferMatrix_BT709) info_.matrix = Matrix::kBt709;
    else if (value == MFVideoTransferMatrix_BT601) info_.matrix = Matrix::kBt601;
    else if (value == MFVideoTransferMatrix_BT2020_10 || value == MFVideoTransferMatrix_BT2020_12) info_.matrix = Matrix::kBt2020;
    else info_.matrix_tagged = false, info_.matrix = vh > 576 ? Matrix::kBt709 : Matrix::kBt601;
    if (FAILED(type->GetUINT32(MF_MT_VIDEO_NOMINAL_RANGE, &value)) || !value) value = file_range_;
    info_.full_range = value == MFNominalRange_0_255;
    return true;
  }

  bool SetAudioFormat() {
    ComPtr<IMFMediaType> type;
    HRESULT hr = reader_->SetStreamSelection(kAudio, TRUE);
    if (SUCCEEDED(hr)) hr = Mf().CreateMediaType(&type);
    if (FAILED(hr)) return Fail(Hr("audio stream", hr));
    type->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Audio);
    type->SetGUID(MF_MT_SUBTYPE, MFAudioFormat_Float);
    hr = reader_->SetCurrentMediaType(kAudio, nullptr, type.Get());
    if (FAILED(hr)) return Fail(Hr("audio decoder", hr));
    ComPtr<IMFMediaType> out;
    hr = reader_->GetCurrentMediaType(kAudio, &out);
    if (FAILED(hr)) return Fail(Hr("audio type", hr));
    UINT32 channels = 0, rate = 0, mask = 0;
    out->GetUINT32(MF_MT_AUDIO_NUM_CHANNELS, &channels);
    out->GetUINT32(MF_MT_AUDIO_SAMPLES_PER_SECOND, &rate);
    if (FAILED(out->GetUINT32(MF_MT_AUDIO_CHANNEL_MASK, &mask))) mask = 0;
    if (channels < 1 || channels > 8 || rate < 8000 || rate > 192000) return Fail("unsupported audio format");
    if (info_.channels) return true;  // a later decoder mode: the ring and its device are set up already
    info_.channels = static_cast<int>(channels);
    info_.sample_rate = static_cast<int>(rate);
    channel_mask_ = mask;
    ring_.Init(channels, rate * 2);
    return true;
  }

  bool AnyReady() const {
    std::lock_guard lock(mutex_);
    for (const Slot& s : slots_)
      if (s.state == Slot::kReady) return true;
    return false;
  }

  // Reads and stores one video sample; false on an error. The caller made sure a slot is free.
  bool ReadVideo(bool opening) {
    DWORD flags = 0;
    LONGLONG pts = 0;
    ComPtr<IMFSample> sample;
    const HRESULT hr = reader_->ReadSample(kVideo, 0, nullptr, &flags, &pts, &sample);
    if (FAILED(hr) || (flags & MF_SOURCE_READERF_ERROR)) return Fail(Hr("video decoding", FAILED(hr) ? hr : E_FAIL));
    if ((flags & MF_SOURCE_READERF_CURRENTMEDIATYPECHANGED) && !ReadVideoFormat()) return false;
    if (flags & MF_SOURCE_READERF_ENDOFSTREAM) {
      std::lock_guard lock(mutex_);
      video_eos_ = true;
    }
    if (!sample) return true;
    if (!first_seen_ && mp4::AlreadyApplied(offsets_, pts)) offsets_ = {};
    first_seen_ = true;
    pts += offsets_.video;
    LONGLONG length = 0;
    if (FAILED(sample->GetSampleDuration(&length)) || length <= 0)
      length = static_cast<LONGLONG>(info_.fps > 1 ? kSecond / info_.fps : kSecond / 30);
    if (pts + length / 2 <= 0) return true;  // before the start: a file cut without re-encoding
    Slot* slot = nullptr;
    {
      std::lock_guard lock(mutex_);
      ++stats_.decoded;
      video_end_ = (std::max)(video_end_, static_cast<int64_t>(pts + length));
      // Far behind (the decoder is catching up): do not spend time on a picture nobody will see, but let one
      // through now and then in case the machine never catches up.
      if (!opening && pts + length + 50 * kMs < PositionLocked() && pts - last_stored_ < kSecond / 4) {
        ++stats_.dropped;
        return true;
      }
      if (slots_.empty()) {
        slots_.resize(SlotCount(info_.width, info_.height));
        const size_t bytes = static_cast<size_t>(info_.width) * info_.height * 3 / 2 * (info_.ten_bit ? 2 : 1);
        for (Slot& s : slots_) {
          s.data.reset(new (std::nothrow) uint8_t[bytes]);
          if (!s.data) return Fail("out of memory");
        }
        size_known_ = true;
      }
      for (Slot& s : slots_)
        if (s.state == Slot::kFree) slot = &s;
      last_stored_ = pts;
    }
    if (!slot) return true;
    ComPtr<IMFMediaBuffer> buffer;
    if (FAILED(sample->ConvertToContiguousBuffer(&buffer))) return Fail("frame buffer");
    BYTE* src = nullptr;
    DWORD bytes = 0;
    if (const HRESULT lock_hr = buffer->Lock(&src, nullptr, &bytes); FAILED(lock_hr)) return Fail(Hr("frame lock", lock_hr));
    const int bpp = info_.ten_bit ? 2 : 1;
    const size_t row = static_cast<size_t>(info_.width) * bpp;
    const bool fits = bytes >= static_cast<size_t>(stride_) * (coded_height_ + coded_height_ / 2);
    if (fits) {
      uint8_t* dst = slot->data.get();
      const uint8_t* luma = src + static_cast<size_t>(stride_) * crop_y_ + crop_x_ * bpp;
      const uint8_t* chroma = src + static_cast<size_t>(stride_) * (coded_height_ + crop_y_ / 2) + crop_x_ * bpp;
      for (int y = 0; y < info_.height; ++y, dst += row) std::memcpy(dst, luma + static_cast<size_t>(stride_) * y, row);
      for (int y = 0; y < info_.height / 2; ++y, dst += row) std::memcpy(dst, chroma + static_cast<size_t>(stride_) * y, row);
    }
    buffer->Unlock();
    if (!fits) return Fail("frame smaller than its format says");
    std::lock_guard lock(mutex_);
    slot->pts = pts;
    slot->state = Slot::kReady;
    return true;
  }

  // Reads one audio sample into the ring, placed by its time stamp: gaps are filled with silence.
  bool ReadAudio() {
    DWORD flags = 0;
    LONGLONG pts = 0;
    ComPtr<IMFSample> sample;
    const HRESULT hr = reader_->ReadSample(kAudio, 0, nullptr, &flags, &pts, &sample);
    if (FAILED(hr) || (flags & MF_SOURCE_READERF_ERROR)) return Fail(Hr("audio decoding", FAILED(hr) ? hr : E_FAIL));
    if (sample) {
      pts += offsets_.audio;
      ComPtr<IMFMediaBuffer> buffer;
      BYTE* src = nullptr;
      DWORD bytes = 0;
      if (FAILED(sample->ConvertToContiguousBuffer(&buffer)) || FAILED(buffer->Lock(&src, nullptr, &bytes)))
        return Fail("audio buffer");
      size_t frames = bytes / (sizeof(float) * info_.channels);
      const auto* data = reinterpret_cast<const float*>(src);
      const int64_t want = std::llround(static_cast<double>(pts) * info_.sample_rate / kSecond);
      const int64_t gap = want - audio_written_;
      const int64_t slack = audio_written_ ? info_.sample_rate / 50 : 0;  // 20 ms; the start is placed exactly
      if (gap > slack) {
        const size_t fill = (std::min)(static_cast<size_t>(gap), ring_.Room());
        ring_.Write(nullptr, fill);
        audio_written_ += fill;
      } else if (gap < -slack) {
        const size_t skip = (std::min)(static_cast<size_t>(-gap), frames);
        data += skip * info_.channels;
        frames -= skip;
      }
      frames = (std::min)(frames, ring_.Room());
      ring_.Write(data, frames);
      audio_written_ += frames;
      buffer->Unlock();
    }
    std::lock_guard lock(mutex_);
    audio_end_ = audio_written_ * kSecond / info_.sample_rate;
    if (flags & MF_SOURCE_READERF_ENDOFSTREAM) audio_eos_ = true;
    return true;
  }

  void DecodeLoop() {
    while (true) {
      const bool want_audio =
          info_.has_audio && !audio_eos_ && ring_.Fill() < static_cast<size_t>(info_.sample_rate);
      {
        std::unique_lock lock(mutex_);
        if (stop_) return;
        if (!want_audio) {
          int ready = 0, free = 0;
          Slot* oldest = nullptr;
          for (Slot& s : slots_) {
            free += s.state == Slot::kFree;
            if (s.state != Slot::kReady) continue;
            ++ready;
            if (!oldest || s.pts < oldest->pts) oldest = &s;
          }
          // Nothing draws: make room by dropping what is over, so that the picture is current when drawing resumes.
          if (!free && ready > 1 && clock_.started()) {
            const int64_t length = info_.fps > 1 ? static_cast<int64_t>(kSecond / info_.fps) : kSecond / 30;
            if (oldest->pts + length + 20 * kMs < PositionLocked()) oldest->state = Slot::kFree, ++free, ++stats_.dropped;
          }
          if (video_eos_ || !free) {
            wake_.wait_for(lock, std::chrono::milliseconds(5));
            continue;
          }
        }
      }
      if (want_audio ? ReadAudio() : ReadVideo(false)) continue;
      LOG("movie: stopped, %s", error_.c_str());
      std::lock_guard lock(mutex_);
      stats_.failed = true;
      return;
    }
  }

  // ---- audio thread ----

  struct Output {
    ComPtr<IAudioClient> client;
    ComPtr<IAudioRenderClient> render;
    ComPtr<IAudioClock> clock;
    UINT32 frames = 0;
    UINT64 clock_freq = 0;
  };

  HRESULT OpenOutput(Output* out) {
    ComPtr<IMMDeviceEnumerator> devices;
    ComPtr<IMMDevice> device;
    HRESULT hr = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, IID_PPV_ARGS(&devices));
    if (SUCCEEDED(hr)) hr = devices->GetDefaultAudioEndpoint(eRender, eConsole, &device);
    if (SUCCEEDED(hr)) hr = device->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, reinterpret_cast<void**>(out->client.GetAddressOf()));
    if (FAILED(hr)) return hr;
    static const DWORD kMasks[9] = {0, 0x4, 0x3, 0x7, 0x33, 0x37, 0x3F, 0x13F, 0x63F};
    WAVEFORMATEXTENSIBLE wf{};
    wf.Format.wFormatTag = WAVE_FORMAT_EXTENSIBLE;
    wf.Format.nChannels = static_cast<WORD>(info_.channels);
    wf.Format.nSamplesPerSec = info_.sample_rate;
    wf.Format.wBitsPerSample = 32;
    wf.Format.nBlockAlign = static_cast<WORD>(info_.channels * sizeof(float));
    wf.Format.nAvgBytesPerSec = wf.Format.nBlockAlign * wf.Format.nSamplesPerSec;
    wf.Format.cbSize = sizeof(wf) - sizeof(WAVEFORMATEX);
    wf.Samples.wValidBitsPerSample = 32;
    wf.dwChannelMask = channel_mask_ ? channel_mask_ : kMasks[info_.channels];
    wf.SubFormat = {0x00000003, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71}};  // IEEE float
    // Shared mode, default session: Windows' volume mixer shows it as the game, like the stock player's
    // DirectSound. The engine converts rate and channels (5.1 to stereo) as DirectSound does.
    hr = out->client->Initialize(AUDCLNT_SHAREMODE_SHARED,
                                 AUDCLNT_STREAMFLAGS_EVENTCALLBACK | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM |
                                     AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY,
                                 100 * kMs, 0, &wf.Format, nullptr);
    if (SUCCEEDED(hr)) hr = out->client->SetEventHandle(audio_wake_);
    if (SUCCEEDED(hr)) hr = out->client->GetBufferSize(&out->frames);
    if (SUCCEEDED(hr)) hr = out->client->GetService(IID_PPV_ARGS(&out->render));
    if (SUCCEEDED(hr)) hr = out->client->GetService(IID_PPV_ARGS(&out->clock));
    if (SUCCEEDED(hr)) hr = out->clock->GetFrequency(&out->clock_freq);
    return hr;
  }

  void AudioThread() {
    const HRESULT com = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_HIGHEST);
    {
      Output out;
      audio_hr_ = OpenOutput(&out);
      audio_ok_ = SUCCEEDED(audio_hr_);
      SetEvent(audio_ready_);
      if (audio_ok_) AudioLoop(&out);
      if (out.client) out.client->Stop();
    }
    if (SUCCEEDED(com)) CoUninitialize();
    SetEvent(audio_done_);
  }

  void AudioLoop(Output* out) {
    while (true) {
      {
        std::lock_guard lock(mutex_);
        if (stop_) return;
        if (running_) break;
      }
      WaitForSingleObject(audio_wake_, 100);
    }
    int64_t fed = 0;   // frames given to this device
    int64_t base = 0;  // media time (frames) of this device's first frame
    float gain = gain_;
    HRESULT hr = Feed(out, &fed, &gain);
    if (SUCCEEDED(hr)) hr = out->client->Start();
    {
      std::lock_guard lock(mutex_);
      clock_.Start(Now(), 0);
    }
    while (true) {
      WaitForSingleObject(audio_wake_, 50);
      if (Stopped()) return;
      if (SUCCEEDED(hr)) hr = Feed(out, &fed, &gain);
      if (SUCCEEDED(hr)) {
        UINT64 pos = 0, qpc = 0;
        if (out->clock->GetPosition(&pos, &qpc) == S_OK && pos > 0) {
          const int64_t played = static_cast<int64_t>(static_cast<double>(pos) / out->clock_freq * kSecond);
          std::lock_guard lock(mutex_);
          clock_.Sync(static_cast<int64_t>(qpc), base * kSecond / info_.sample_rate + played);
        }
        continue;
      }
      // The device went away (unplugged, format changed): go on with the new default one, else in silence.
      LOG("movie: sound device lost (%08lX)", static_cast<unsigned long>(hr));
      base += fed;
      fed = 0;
      Output next;
      hr = OpenOutput(&next);
      if (SUCCEEDED(hr)) hr = Feed(&next, &fed, &gain);
      if (SUCCEEDED(hr)) hr = next.client->Start();
      if (FAILED(hr)) {
        LOG("movie: no other sound device (%08lX), the movie goes on without sound", static_cast<unsigned long>(hr));
        DrainSilently();
        return;
      }
      *out = std::move(next);
      std::lock_guard lock(mutex_);
      clock_.Start(Now(), (std::max)(base * kSecond / info_.sample_rate, clock_.At(Now())));
    }
  }

  HRESULT Feed(Output* out, int64_t* fed, float* gain) {
    UINT32 queued = 0;
    HRESULT hr = out->client->GetCurrentPadding(&queued);
    if (FAILED(hr)) return hr;
    UINT32 room = out->frames - queued;
    if (!room) return S_OK;
    bool over;
    {
      std::lock_guard lock(mutex_);
      over = audio_eos_;
    }
    // Before the end of the sound, only what is there is written: if the decoder falls behind, the device's
    // position waits and the picture with it. After the end, silence keeps the clock running for the picture.
    const UINT32 have = static_cast<UINT32>((std::min)(static_cast<size_t>(room), ring_.Fill()));
    if (!over) {
      if (!have && !queued && *fed) {
        std::lock_guard lock(mutex_);
        ++stats_.audio_gaps;
      }
      room = have;
    }
    if (!room) return S_OK;
    BYTE* data = nullptr;
    hr = out->render->GetBuffer(room, &data);
    if (FAILED(hr)) return hr;
    auto* samples = reinterpret_cast<float*>(data);
    const size_t got = ring_.Read(samples, room);
    std::memset(samples + got * info_.channels, 0, (room - got) * info_.channels * sizeof(float));
    if (options_.audio_tap) options_.audio_tap(samples, got, info_.channels, audio_read_ * kSecond / info_.sample_rate);
    audio_read_ += got;
    const float target = gain_;
    if (*gain != 1.f || target != 1.f) {
      const float step = room ? (target - *gain) / room : 0.f;  // no click when the volume changes
      for (UINT32 i = 0; i < room; ++i) {
        *gain += step;
        for (int c = 0; c < info_.channels; ++c) samples[i * info_.channels + c] *= *gain;
      }
      *gain = target;
    }
    *fed += room;
    return out->render->ReleaseBuffer(room, 0);
  }

  // No device left: take the samples at the speed of the clock, so the decoder keeps going.
  void DrainSilently() {
    std::vector<float> sink(static_cast<size_t>(info_.sample_rate) / 10 * info_.channels);
    while (!Stopped()) {
      Sleep(20);
      ring_.Read(sink.data(), info_.sample_rate / 20);  // faster than real time: Sleep may take 30 ms
    }
  }

  const std::wstring path_;
  const OpenOptions options_;
  HANDLE opened_, decode_done_, audio_ready_, audio_done_, audio_wake_;
  std::string error_;  // decode thread; read by the opener after opened_
  bool open_ok_ = false;
  std::atomic<bool> audio_ok_{false};
  HRESULT audio_hr_ = S_OK;
  std::atomic<float> gain_{1.f};

  int64_t audio_read_ = 0;  // audio thread: sample frames taken from the ring

  // Decode thread only.
  ComPtr<IMFSourceReader> reader_;
  ComPtr<IMFDXGIDeviceManager> dxgi_manager_;
  bool want_ten_bit_ = false, size_known_ = false, first_seen_ = false;
  mp4::TrackOffsets offsets_;
  UINT32 file_matrix_ = 0, file_range_ = 0, file_transfer_ = 0;
  int stride_ = 0, coded_height_ = 0, crop_x_ = 0, crop_y_ = 0;
  int64_t audio_written_ = 0;  // frames
  int64_t last_stored_ = 0;
  DWORD channel_mask_ = 0;

  MovieInfo info_;  // constant once opened
  SampleRing ring_;

  mutable std::mutex mutex_;  // everything below
  std::condition_variable wake_;
  std::vector<Slot> slots_;
  MediaClock clock_;
  MovieStats stats_;
  int64_t video_end_ = 0, audio_end_ = 0, stopped_at_ = 0;
  bool running_ = false, stop_ = false, video_eos_ = false, audio_eos_ = false, first_taken_ = false;
};

}  // namespace

void YuvToRgb(Matrix matrix, bool full_range, bool ten_bit, float m[3][4]) {
  const double kr = matrix == Matrix::kBt601 ? 0.299 : matrix == Matrix::kBt709 ? 0.2126 : 0.2627;
  const double kb = matrix == Matrix::kBt601 ? 0.114 : matrix == Matrix::kBt709 ? 0.0722 : 0.0593;
  const double kg = 1.0 - kr - kb;
  // Texture sample -> code value: UNORM8 holds the 8-bit code, UNORM16 the 10-bit code in the top bits.
  const double code = ten_bit ? 65535.0 / 64.0 : 255.0;
  const double unit = ten_bit ? 4.0 : 1.0;  // 10-bit levels are 4x the 8-bit ones
  const double peak = ten_bit ? 1023.0 : 255.0;
  const double y_scale = code / (full_range ? peak : 219.0 * unit);
  const double y_offset = full_range ? 0.0 : -16.0 / 219.0;
  const double c_scale = code / (full_range ? peak : 224.0 * unit);
  const double c_offset = full_range ? -128.0 * unit / peak : -128.0 / 224.0;
  const double cb[3] = {0.0, -2.0 * kb * (1.0 - kb) / kg, 2.0 * (1.0 - kb)};
  const double cr[3] = {2.0 * (1.0 - kr), -2.0 * kr * (1.0 - kr) / kg, 0.0};
  for (int i = 0; i < 3; ++i) {
    m[i][0] = static_cast<float>(y_scale);
    m[i][1] = static_cast<float>(cb[i] * c_scale);
    m[i][2] = static_cast<float>(cr[i] * c_scale);
    m[i][3] = static_cast<float>(y_offset + (cb[i] + cr[i]) * c_offset);
  }
}

void MediaClock::Start(int64_t qpc, int64_t media) {
  started_ = true;
  qpc_ = qpc;
  media_ = last_ = media;
}

void MediaClock::Sync(int64_t qpc, int64_t audio) {
  if (!started_) return;
  const int64_t error = audio - (media_ + (qpc - qpc_));
  // Small differences are report jitter and the drift between two crystals: a 5 % correction per report. A
  // large one is real (the start-up delay of the device, a stall): take the device's word.
  media_ += error > 40 * kMs || error < -40 * kMs ? error : error / 20;
}

int64_t MediaClock::At(int64_t qpc) const {
  if (!started_) return 0;
  last_ = (std::max)(last_, media_ + (qpc - qpc_));
  return last_;
}

int DecoderMegabytes(DecoderMode mode, bool hevc, int width, int height, int processors, bool d3d11_loaded) {
  const double mp = width * static_cast<double>(height) / 1e6;
  const int t = (std::clamp)(processors, 1, 32);
  switch (mode) {
    case DecoderMode::kSoftware:  // H.264: one set of frames per processor; HEVC: a fixed pool
      return static_cast<int>(hevc ? 125 + 72 * mp : 70 + 24 * mp + t * (2.4 + 4.9 * mp));
    case DecoderMode::kHardware:
      return static_cast<int>(95 + 30 * mp + (d3d11_loaded ? 10 : 210));
    default:
      return static_cast<int>(hevc ? 125 + 49 * mp : 107 + 17 * mp);
  }
}

std::shared_ptr<MoviePlayer> MoviePlayer::Open(const wchar_t* path, std::string* why, const OpenOptions& options) {
  try {
    auto player = std::make_shared<Player>(path, options);
    if (player->Start(player, why)) return player;
  } catch (const std::exception& e) {  // no memory or no thread
    *why = e.what();
  }
  return nullptr;
}

}  // namespace dw6::video
