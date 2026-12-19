#!/usr/bin/env bash
# Bundle the MonkeyGuard v2 deploy subset for the Raspberry Pi 5.
#
# Produces dist/monkeyguard-pi.tar.gz containing only what the Pi needs
# (handoff.md §5b). Run on the dev machine (Git Bash on Windows works):
#
#   bash scripts/bundle_for_pi.sh
#
# Idempotent: overwrites dist/ on each run.
set -euo pipefail

# Resolve repo root regardless of where the script is invoked from.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT"

DIST="$ROOT/dist"
STAGE="$DIST/monkeyguard-pi"
TARBALL="$DIST/monkeyguard-pi.tar.gz"

# Number of sample test images to ship for the on-device FPS measurement.
SAMPLE_IMAGES=${SAMPLE_IMAGES:-50}

echo "[*] repo root: $ROOT"

# --- clean stage -------------------------------------------------------------
rm -rf "$STAGE"
mkdir -p "$STAGE"

# --- copy the deploy subset --------------------------------------------------
# rsync would be cleaner, but cp is reliably available in Git Bash.
copy() {  # copy <src> <dst-dir>
  cp -r "$1" "$2"
}

# Code
copy pi_detector.py "$STAGE"
mkdir -p "$STAGE/monkeyguard"
cp monkeyguard/*.py "$STAGE/monkeyguard/"

# Deployment config + model + sounds + smoke script
copy config.json "$STAGE"
mkdir -p "$STAGE/models"
copy models/monkey_ncnn_model "$STAGE/models"
copy sounds "$STAGE"
# Ensure the clip layout exists on the Pi so it's obvious where CC0 clips go
# later (the deterrent falls back to virtual clips when these are empty).
mkdir -p "$STAGE/sounds/mild" "$STAGE/sounds/strong"
# Placeholder so tar preserves the otherwise-empty dirs.
: > "$STAGE/sounds/mild/.keep"
: > "$STAGE/sounds/strong/.keep"
# smoke script goes into a scripts/ dir (create it first; cp -r of a single file
# into a nonexistent path would otherwise create a file literally named "scripts").
mkdir -p "$STAGE/scripts"
cp scripts/smoke_detect.py "$STAGE/scripts/"

# Deps list + this runbook
copy requirements-pi.txt "$STAGE"
mkdir -p "$STAGE/docs"
copy docs/PI_BRINGUP.md "$STAGE/docs"

# --- sample images for the FPS run ------------------------------------------
# source dataset is at dataset/test/images (476 files); copy ~50 spread across
# the listing for a representative FPS average.
SRC_IMG="$ROOT/dataset/test/images"
DST_IMG="$STAGE/sample_images"
mkdir -p "$DST_IMG"
if [ -d "$SRC_IMG" ]; then
  # ls output may split on spaces in filenames; use find + sort for safety.
  mapfile -t all_imgs < <(find "$SRC_IMG" -maxdepth 1 -type f \
      \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.bmp' \) \
      | sort)
  total=${#all_imgs[@]}
  if [ "$total" -gt 0 ]; then
    step=$(( total / SAMPLE_IMAGES ))
    [ "$step" -lt 1 ] && step=1
    n=0
    for (( i=0; i<total; i+=step )); do
      cp "${all_imgs[$i]}" "$DST_IMG/"
      n=$((n+1))
      [ "$n" -ge "$SAMPLE_IMAGES" ] && break
    done
    echo "[*] sampled $n image(s) from $total -> sample_images/"
  else
    echo "[!] no sample images found under $SRC_IMG (FPS step will need a video)"
  fi
else
  echo "[!] $SRC_IMG not found (FPS step will need a video source)"
fi

# --- scrub pycache / pyc from the stage -------------------------------------
find "$STAGE" -type d -name '__pycache__' -prune -exec rm -rf {} +
find "$STAGE" -type f -name '*.pyc' -delete

# --- build tarball -----------------------------------------------------------
# gzip for max portability; -C so paths are relative to monkeyguard-pi/.
rm -f "$TARBALL"
tar -czf "$TARBALL" -C "$DIST" monkeyguard-pi

# --- report ------------------------------------------------------------------
SIZE=$(du -h "$TARBALL" | cut -f1)
echo
echo "[+] bundle:   $TARBALL"
echo "[+] size:     $SIZE"
echo "[+] contents:"
tar -tzf "$TARBALL" | sed 's#^#    #'
