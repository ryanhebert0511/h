#!/bin/sh
# One-tap install of OCR Plus for a-Shell (App Store). Tap Install on the page
# https://ryanhebert0511.github.io/h/ocr/ or paste this line into a-Shell:
#   curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/ocr/install.sh | sh
#
# It downloads one Python file into Documents/ocrplus and lets that file check
# itself, swap itself in, make the "ocrplus" command and run its self-test. An
# older copy stays in use until the new one has passed its check. Run it again
# at any time to update.
#
# a-Shell's sh is dash running inside the app, so: no exit (it could close the
# window), no cd, no pipes, no heredocs, no python3 -c. Python is started on
# the last line, once dash has read the whole script.
OCRPLUS_BASE="${OCRPLUS_BASE:-https://raw.githubusercontent.com/ryanhebert0511/h/main/ocr}"
OCRPLUS_DIR="$HOME/Documents/ocrplus"
ocrplus_ok=1
if [ "$TERM_PROGRAM" != "a-Shell" ]; then
  echo "This runs in a-Shell, free on the App Store."
  echo "Open it and paste the line there, or use the web page, which needs no install."
  ocrplus_ok=0
fi
if [ "$ocrplus_ok" = 1 ]; then
  if ! mkdir -p "$OCRPLUS_DIR" 2>/dev/null; then
    echo "Can't write in $HOME/Documents."
    ocrplus_ok=0
  fi
fi
if [ "$ocrplus_ok" = 1 ]; then
  echo "Downloading OCR Plus..."
  rm -f "$OCRPLUS_DIR/ocr_plus.new"
  curl -fsSL --connect-timeout 20 -o "$OCRPLUS_DIR/ocr_plus.new" "$OCRPLUS_BASE/ocr_plus.py"
  if [ ! -s "$OCRPLUS_DIR/ocr_plus.new" ]; then
    echo "Couldn't download it. Check the connection and tap Install again. Nothing was changed."
    ocrplus_ok=0
  fi
fi
if [ "$ocrplus_ok" = 1 ]; then
  python3 "$OCRPLUS_DIR/ocr_plus.new" --finish-install
fi
