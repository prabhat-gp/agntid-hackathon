#!/bin/zsh
# master.sh <mix.wav> <master.wav>: peak-limit (at 192 kHz, so inter-sample peaks are caught), then gain to -14 LUFS (YouTube's level).
set -e
FF=~/bin/ffmpeg; TMP=$(mktemp -d)
$FF -v error -y -i "$1" -af "aresample=192000,alimiter=limit=0.4:attack=2:release=60:level=false,aresample=48000" -c:a pcm_s16le "$TMP/lim.wav"
I=$($FF -hide_banner -nostats -i "$TMP/lim.wav" -af ebur128 -f null - 2>&1 | grep -A1 "Integrated loudness" | awk '/I:/ {print $2}')
G=$(python3 -c "print(-14 - ($I))")
$FF -v error -y -i "$TMP/lim.wav" -af "volume=${G}dB" -c:a pcm_s16le "$2"
$FF -hide_banner -nostats -i "$2" -af ebur128=peak=true -f null - 2>&1 | sed -n '/Summary/,$p' | awk '/ I:|Peak:/' | tr -s ' ' | tr '\n' ' '; echo
rm -rf "$TMP"
