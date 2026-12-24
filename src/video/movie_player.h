#pragma once

// MP4 movie playback through Windows Media Foundation: decoding, audio output and the clock.
// No game memory and no Direct3D 9 here, so tests/movie_player_test.cpp links the same code.
// The Direct3D side is movie_surface.cpp, the part the game sees movie_shell.cpp. docs/re/movies.md §6.
#include <windows.h>

#include <cstdint>
#include <memory>
#include <string>

namespace dw6::video {

enum class Matrix { kBt601, kBt709, kBt2020 };

struct MovieInfo {
  int width = 0, height = 0;  // visible picture
  double fps = 0;
  bool ten_bit = false;     // P010 frames (else NV12)
  bool full_range = false;  // 0-255 luma (else 16-235)
  Matrix matrix = Matrix::kBt709;
  bool matrix_tagged = false;  // from the file (else chosen by size)
  bool has_audio = false;
  int channels = 0, sample_rate = 0;
  int64_t duration = 0;  // 100 ns
  char codec[8] = {};
  const char* decoder = "";  // which decoder mode was used
};

// Texture sample (0..1) -> R'G'B': rgb = m[i][0]*Y + m[i][1]*Cb + m[i][2]*Cr + m[i][3].
void YuvToRgb(Matrix matrix, bool full_range, bool ten_bit, float m[3][4]);

// The movie's time line: it runs on the performance counter and is steered to the audio device's position, so a
// frame decision does not inherit the jitter of the audio engine's reports. Times in 100 ns. Pure logic.
class MediaClock {
 public:
  void Start(int64_t qpc_100ns, int64_t media);
  void Sync(int64_t qpc_100ns, int64_t audio_media);  // a position the audio device reported
  int64_t At(int64_t qpc_100ns) const;                // never runs backwards between two Starts
  bool started() const { return started_; }

 private:
  bool started_ = false;
  int64_t qpc_ = 0, media_ = 0;
  mutable int64_t last_ = 0;
};

// Address space each decoder mode needs, in MB, from the measurements in docs/re/movies.md §6.
enum class DecoderMode { kSoftware, kHardware, kSoftwareSmall };
int DecoderMegabytes(DecoderMode mode, bool hevc, int width, int height, int processors, bool d3d11_loaded);

struct MovieFrame {
  const uint8_t* luma;    // width x height, NV12 or P010 samples, rows packed
  const uint8_t* chroma;  // width x height/2, CbCr interleaved
  int pitch;
  int64_t pts;  // 100 ns
};

struct MovieStats {
  uint32_t shown = 0, dropped = 0, decoded = 0;
  uint32_t audio_gaps = 0;  // the decoder did not keep the sound supplied
  bool failed = false;      // decoding stopped on an error after the start
};

struct OpenOptions {
  // Tests only: one DecoderMode instead of the automatic choice, and a look at the sound as it goes to the
  // device (before the volume), with the media time of its first sample frame.
  int only_mode = -1;
  void (*audio_tap)(const float* samples, size_t frames, int channels, int64_t media) = nullptr;
};

class MoviePlayer {
 public:
  // Blocks until the first frame is decoded and the sound device is open, so that a file which cannot be
  // played is known before the stock player is skipped. Null on failure, with the reason in *why.
  static std::shared_ptr<MoviePlayer> Open(const wchar_t* path, std::string* why, const OpenOptions& options = {});
  virtual ~MoviePlayer() = default;

  virtual const MovieInfo& Info() const = 0;
  virtual void Run() = 0;
  virtual void Stop() = 0;                     // silences at once; the player cannot be restarted
  virtual void Close() = 0;                    // Stop, then wait for the threads
  virtual void SetVolume(long centibels) = 0;  // 1/100 dB, 0 = full, -10000 = silent (IBasicAudio)
  virtual int64_t Position() const = 0;        // 100 ns
  virtual bool Finished() const = 0;           // picture and sound are over, or decoding failed
  // The newest frame that is due, or null when the one already taken is still current. The memory stays valid
  // until ReleaseFrame. One consumer thread.
  virtual bool AcquireFrame(MovieFrame* out) = 0;
  virtual void ReleaseFrame() = 0;
  virtual MovieStats Stats() const = 0;
};

}  // namespace dw6::video
