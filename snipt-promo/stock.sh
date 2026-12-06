#!/usr/bin/env bash
# Builds stock/s1..s5.webm: real Pexels footage (free Pexels license) shown inside the phones.
# Cropped to 9:16, 540x960, 30 fps, every frame a keyframe so renders can seek frame-exactly.
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p stock/src
# name  pexels-id  start  length  crop-centre (0-1, for landscape sources)
CLIPS="s1 8048443 0.5 12 0.5
s2 6892735 2 12 0.5
s3 8246857 0 9 0.5
s4 6878208 3 12 0.32
s5 4540101 1 12 0.58"
while read -r name id start len cx; do
  src=stock/src/$id.mp4
  if [ ! -f "$src" ]; then
    url=$(curl -sS -A "Mozilla/5.0" -o /dev/null -w "%{redirect_url}" "https://www.pexels.com/download/video/$id/")
    curl -sS -L -o "$src" "$url"
  fi
  ffmpeg -v error -y -ss "$start" -t "$len" -i "$src" -an \
    -vf "crop='min(iw,ih*9/16)':ih:'max(0,min(iw-ih*9/16,iw*$cx-ih*9/32))':0,scale=540:960,fps=30" \
    -c:v libvpx-vp9 -g 1 -crf 36 -b:v 0 -deadline good -cpu-used 4 -row-mt 1 "stock/$name.webm"
  echo "stock/$name.webm  <- https://www.pexels.com/video/$id/"
done <<< "$CLIPS"
