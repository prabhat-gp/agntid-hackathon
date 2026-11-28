#!/bin/zsh
# encode.sh <frames dir> <master.wav> <out.mp4>
# Frames + master audio → H.264 High@5.1 that every phone, Mac and YouTube decodes correctly (1080p or 4K, 16:9 or 9:16).
# Why these settings (2026-11-21): -tune animation at 2160x3840 made x264 pick level 6.0 with many reference frames;
# hardware decoders (QuickTime, iPhone, VideoToolbox) then showed smeared, broken blocks on the TCP vs UDP reel
# while the frames themselves were clean. ref=4 keeps it inside level 5.1's limits; 2 s keyframes help seeking.
set -e
FRAMES=$1 WAV=$2 OUT=$3
FF=~/bin/ffmpeg FP=~/bin/ffprobe
$FF -v error -y -framerate 30 -i "$FRAMES/%05d.png" -i "$WAV" \
  -c:v libx264 -preset slow -crf 14 -profile:v high -level:v 5.1 \
  -x264-params "ref=4:bframes=3:keyint=60:min-keyint=30:vbv-maxrate=60000:vbv-bufsize=120000:colorprim=bt709:transfer=bt709:colormatrix=bt709" \
  -pix_fmt yuv420p -c:a aac -b:a 320k -ar 48000 -shortest -movflags +faststart "$OUT"
$FP -v error -select_streams v -show_entries stream=width,height,profile,level,color_primaries -of compact "$OUT"
LVL=$($FP -v error -select_streams v -show_entries stream=level -of csv=p=0 "$OUT")
[[ $LVL -le 51 ]] || { echo "FAIL: level $LVL > 5.1"; exit 1; }
# Hardware-decode check: decode every frame with VideoToolbox (what QuickTime and iPhones use) and with the software
# decoder, and compare. A correct file decodes identically (inf dB); the broken level-6 file showed smeared blocks here.
LOG=$(mktemp)
# Compare the exact luma planes (no scaling or format conversion): on ffmpeg 9.0 the old "scale,format=gray" path
# converted nv12 (hardware) and yuv420p (software) slightly differently and reported ~57 dB for bit-identical decodes.
$FF -v error -hwaccel videotoolbox -hwaccel_output_format videotoolbox_vld -i "$OUT" -i "$OUT" -lavfi "[0:v]hwdownload,format=nv12,extractplanes=y[a];[1:v]extractplanes=y[b];[a][b]psnr=stats_file=$LOG" -f null -
python3 -I -c "
import re, sys
v = [float(re.search(r'psnr_avg:([0-9.inf]+)', l).group(1).replace('inf', '99')) for l in open('$LOG')]
w = min(v); print(f'hardware vs software decode: {len(v)} frames, worst {w:.1f} dB'); sys.exit(0 if w >= 60 else 1)" || { echo "FAIL: hardware decode differs"; exit 1; }
rm -f "$LOG"
