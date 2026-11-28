#!/bin/zsh
# mix.sh <voice.wav> <sfx.wav> <music.wav|-> <out.wav>
# 48 kHz stereo mix. The music bed is side-chain compressed by the voice (ducks ~10 dB while Liam speaks), SFX sit on top.
# Feed the result to master.sh (limiter + -14 LUFS).
set -e
FF=~/bin/ffmpeg; V=$1 S=$2 M=$3 OUT=$4
if [[ "$M" == "-" ]]; then
  $FF -v error -y -i "$V" -i "$S" -filter_complex \
    "[0:a]aresample=48000[v];[1:a]aresample=48000,volume=0.9[s];[v][s]amix=inputs=2:normalize=0:duration=longest,aformat=channel_layouts=stereo" \
    -c:a pcm_s16le "$OUT"
else
  $FF -v error -y -i "$V" -i "$S" -i "$M" -filter_complex \
    "[0:a]aresample=48000,asplit=2[v][key];[1:a]aresample=48000,volume=0.9[s];[2:a]aresample=48000,volume=0.55[m];[m][key]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=450:makeup=1[md];[v][s][md]amix=inputs=3:normalize=0:duration=longest,aformat=channel_layouts=stereo" \
    -c:a pcm_s16le "$OUT"
fi
echo "mixed → $OUT"
