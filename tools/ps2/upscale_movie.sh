#!/bin/bash
# AI-upscale one PS2 movie offline: PSS (640x336) -> PNG frames -> Real-ESRGAN x4plus (2560x1344) ->
# 1920x1008 lanczos, letterboxed to 1920x1080, WMV2 20 Mbit/s + WMA2 192k (ASF, as the game's DirectShow
# path needs; docs/formats/ps2_movies.md). The audio comes from pss_audio.py (ffmpeg doesn't see the PS-ADPCM).
# First run 2026-12-20: movie254 (archive 114, 40 s, 1,208 frames): ~7 min of GPU, 97 MB (lanczos 720p: 48 MB).
# The work folder keeps the frames (delete it after checking).
#
# An output name ending in .mp4 gives H.264 (libx264 CRF 14) + AAC 256k instead, for the overhaul's own movie player
# (docs/re/movies.md section 6). That player takes up to 4096x2304: with .mp4, HEIGHT=1440 or HEIGHT=2160 in the
# environment keeps more of the upscaled 2560x1344 picture (default 1080).
#
# usage: upscale_movie.sh <ffmpeg.exe> <archive index> <pc id> <work dir> <out.wmv|out.mp4>
#   e.g. upscale_movie.sh C:/msys64/clang64/bin/ffmpeg.exe 114 254 extracted/movie_up/254 extracted/movie_up/254/movie254.wmv
set -e
FF="$1"; A="$2"; ID="$3"; T="$4"; OUT="$5"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
SRC="$ROOT/extracted/ps2_movies/movie$(printf %03d "$A").pss"
ESRGAN="$ROOT/external/realesrgan/realesrgan-ncnn-vulkan.exe"
mkdir -p "$T/in" "$T/up"
"$FF" -nostdin -hide_banner -loglevel warning -y -i "$SRC" -map 0:v -fps_mode passthrough "$T/in/%05d.png"
python -I "$HERE/pss_audio.py" "$SRC" "$T/a.wav"
"$ESRGAN" -i "$T/in" -o "$T/up" -n realesrgan-x4plus -f png > "$T/esrgan.log" 2>&1
[ "$(ls "$T/up" | wc -l)" = "$(ls "$T/in" | wc -l)" ] || { echo "ESRGAN frame count mismatch"; exit 1; }
case "$OUT" in *.mp4)
  H="${HEIGHT:-1080}"; W=$((H * 16 / 9)); P=$((H * 14 / 15))   # the picture is 1.905:1 in a 16:9 frame
  "$FF" -nostdin -hide_banner -loglevel warning -y -framerate 30000/1001 -i "$T/up/%05d.png" -i "$T/a.wav" \
    -map 0:v -map 1:a -vf "scale=$W:$P:flags=lanczos+accurate_rnd:out_color_matrix=bt709:out_range=tv,pad=$W:$H:0:$(((H - P) / 4 * 2)),format=yuv420p,setsar=1,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv" \
    -c:v libx264 -preset slow -crf 14 -c:a aac -b:a 256k -movflags +faststart "$OUT"
  echo "movie$ID <- archive $A: $OUT"
  exit 0;;
esac
"$FF" -nostdin -hide_banner -loglevel warning -y -framerate 30000/1001 -i "$T/up/%05d.png" -i "$T/a.wav" \
  -map 0:v -map 1:a -vf "scale=1920:1008:flags=lanczos,pad=1920:1080:0:36" \
  -c:v wmv2 -b:v 20M -qmin 1 -qmax 6 -c:a wmav2 -b:a 192k "$OUT"
echo "movie$ID <- archive $A: $OUT"
