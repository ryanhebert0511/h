#!/bin/sh
# Everything in one tap, for a-Shell or a-Shell mini (free on the App Store).
# Tap Install everything on https://ryanhebert0511.github.io/h/ocr/#install
# or paste this line into a-Shell:
#   curl -fsSL https://ryanhebert0511.github.io/h/ocr/all.sh | sh
#
# It gets two Python files. One is the installer of the three tools: it checks
# each download against its published fingerprint, installs it and tests it.
# The other runs that installer and then opens the page again with the result,
# so the page can finish the rest by itself. Run it again any time to update.
#
# a-Shell's sh runs inside the app, so: no exit (it could close the window), no
# cd, no pipes, no heredocs, no python3 -c. Python is started on the last line,
# once sh has read the whole script.
ALL_BASE="${ALL_BASE:-https://ryanhebert0511.github.io/h}"
ALL_DIR="$HOME/Documents/mytools"
all_ok=1
if [ "$TERM_PROGRAM" != "a-Shell" ]; then
  echo "This runs in a-Shell or a-Shell mini, free on the App Store."
  echo "Open one of them and paste the line there."
  all_ok=0
fi
if [ "$all_ok" = 1 ] && ! mkdir -p "$ALL_DIR" 2>/dev/null; then
  echo "Can't write in $ALL_DIR."
  all_ok=0
fi
if [ "$all_ok" = 1 ]; then
  echo "Getting the installer..."
  rm -f "$ALL_DIR/mytools.new" "$ALL_DIR/all.new"
  curl -fsSL --connect-timeout 20 -o "$ALL_DIR/mytools.new" "$ALL_BASE/mytools.py"
  curl -fsSL --connect-timeout 20 -o "$ALL_DIR/all.new" "$ALL_BASE/ocr/all.py"
  if [ -s "$ALL_DIR/mytools.new" ]; then
    mv -f "$ALL_DIR/mytools.new" "$ALL_DIR/mytools.py"
  fi
  if [ -s "$ALL_DIR/all.new" ]; then
    mv -f "$ALL_DIR/all.new" "$ALL_DIR/all.py"
  fi
  if [ ! -s "$ALL_DIR/mytools.py" ] || [ ! -s "$ALL_DIR/all.py" ]; then
    echo "Couldn't download it. Check the connection and tap Install everything again."
    all_ok=0
  fi
fi
if [ "$all_ok" = 1 ]; then
  python3 "$ALL_DIR/all.py" app
fi
