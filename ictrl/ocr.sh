#!/bin/sh
# Installs ictrl-ocr alone, for a-Shell or a-Shell mini: it reads the text in
# pictures, PDFs and screenshots on the iPhone itself. It needs none of the
# rest (no siboot, no SideStore, no runner). Paste into a-Shell:
#   curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/ictrl/ocr.sh | sh
# Written as install.sh is: a-Shell's sh runs inside the app, so no exit, no
# cd, no pipes, no heredocs.
ICTRL_BASE="${ICTRL_BASE:-https://raw.githubusercontent.com/ryanhebert0511/h/main/ictrl}"
OCR_BIN="$HOME/Documents/bin"
ocr_ok=1
if [ "$TERM_PROGRAM" != "a-Shell" ]; then
  echo "This runs in a-Shell or a-Shell mini, free on the App Store."
  echo "Open one of them and paste the line there."
  ocr_ok=0
fi
if [ "$ocr_ok" = 1 ] && ! mkdir -p "$OCR_BIN" 2>/dev/null; then
  echo "Can't write in $OCR_BIN."
  ocr_ok=0
fi
if [ "$ocr_ok" = 1 ]; then
  echo "Downloading ictrl-ocr..."
  rm -f "$OCR_BIN/ictrl-ocr.new"
  curl -fsSL --connect-timeout 20 -o "$OCR_BIN/ictrl-ocr.new" "$ICTRL_BASE/ictrl_ocr.py"
  if [ -s "$OCR_BIN/ictrl-ocr.new" ]; then
    chmod 755 "$OCR_BIN/ictrl-ocr.new"
    mv -f "$OCR_BIN/ictrl-ocr.new" "$OCR_BIN/ictrl-ocr"
    echo "Installed. Take a screenshot, share it to a-Shell's folder in Files, then type:"
    echo "  ictrl-ocr last"
    echo "All 100 features: ictrl-ocr features"
  else
    echo "Couldn't download it. Check the connection and try again."
  fi
fi
