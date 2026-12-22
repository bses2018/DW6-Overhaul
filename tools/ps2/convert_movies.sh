#!/bin/bash
# Convert PS2 movies (<pss dir>/movieAAA.pss, AAA = LINKMOV archive index as
# written by movies.py extract) to WMV for the PC movie path, named by PC id:
# <out dir>/movieNNN.wmv (copy to <game>\mods\movie\).
# The map file (from movie_ids.py, convert_map.txt) has one "<archive> <pc id>"
# pair per line. Archive index != PC id: see docs/formats/ps2_movies.md.
#
# Audio is PS-ADPCM, decoded by pss_audio.py (ffmpeg's mpeg demuxer does not
# expose it). Video: 640x336 -> 1280x672 lanczos, letterboxed to 1280x720;
# WMV2 12 Mbit/s + WMA2 192k (ffmpeg has no WMV3/VC-1 or WMA Pro encoder).
# One file at a time, low process priority, 2 threads. Existing non-empty
# outputs are skipped, so the script can be stopped and resumed.
#
# usage: convert_movies.sh <ffmpeg.exe> <pss dir> <out dir> <tmp dir> <map file>
set -e
FF="$1"; IN="$2"; OUT="$3"; TMP="$4"; MAP="$5"
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT" "$TMP"
low() { cmd //c start "" //low //b //wait "$@"; }
while read -r a id; do
  id="${id%$'\r'}"; [ -z "$a" ] && continue
  src="$IN/movie$(printf %03d "$a").pss"
  n="movie$(printf %03d "$id")"
  if [ -s "$OUT/$n.wmv" ]; then echo "$n exists"; continue; fi
  low python -I "$HERE/pss_audio.py" "$src" "$TMP/$n.wav" < /dev/null > /dev/null
  low "$FF" -nostdin -hide_banner -loglevel error -y -threads 2 -i "$src" -i "$TMP/$n.wav" -map 0:v -map 1:a \
    -vf "scale=1280:672:flags=lanczos,pad=1280:720:0:24" \
    -filter_threads 2 -threads 2 -c:v wmv2 -b:v 12M -qmin 1 -qmax 6 -c:a wmav2 -b:a 192k "$TMP/$n.wmv" < /dev/null
  [ -s "$TMP/$n.wmv" ] || { echo "$n FAILED"; exit 1; }
  mv "$TMP/$n.wmv" "$OUT/$n.wmv"
  rm -f "$TMP/$n.wav"
  echo "$n <- archive $a done"
done < "$MAP"
