#!/bin/sh
# Installs and tests all three tools in one go, for a-Shell or a-Shell mini
# (free on the App Store). Tap Install everything on
# https://ryanhebert0511.github.io/h/ or paste this line into a-Shell:
#   curl -fsSL https://ryanhebert0511.github.io/h/install.sh | sh
#
# It downloads one Python file into Documents/mytools. That file fetches each
# tool from its own page, checks it against its published fingerprint, installs
# it, tests it, and ends with one result. Run it again at any time to update.
#
# a-Shell's sh runs inside the app, so: no exit (it could close the window), no
# cd, no pipes, no heredocs, no python3 -c. Python is started on the last line,
# once sh has read the whole script.
MYTOOLS_BASE="${MYTOOLS_BASE:-https://ryanhebert0511.github.io/h}"
MYTOOLS_DIR="$HOME/Documents/mytools"
mytools_ok=1
if [ "$TERM_PROGRAM" != "a-Shell" ]; then
  echo "This runs in a-Shell or a-Shell mini, free on the App Store."
  echo "Open one of them and paste the line there."
  mytools_ok=0
fi
if [ "$mytools_ok" = 1 ] && ! mkdir -p "$MYTOOLS_DIR" 2>/dev/null; then
  echo "Can't write in $MYTOOLS_DIR."
  mytools_ok=0
fi
if [ "$mytools_ok" = 1 ]; then
  echo "Getting the installer..."
  rm -f "$MYTOOLS_DIR/mytools.new"
  curl -fsSL --connect-timeout 20 -o "$MYTOOLS_DIR/mytools.new" "$MYTOOLS_BASE/mytools.py"
  if [ -s "$MYTOOLS_DIR/mytools.new" ]; then
    mv -f "$MYTOOLS_DIR/mytools.new" "$MYTOOLS_DIR/mytools.py"
  elif [ -s "$MYTOOLS_DIR/mytools.py" ]; then
    echo "Couldn't download it; using the copy already here."
  else
    echo "Couldn't download it. Check the connection and tap Install everything again."
    mytools_ok=0
  fi
fi
if [ "$mytools_ok" = 1 ]; then
  python3 "$MYTOOLS_DIR/mytools.py" install
fi
