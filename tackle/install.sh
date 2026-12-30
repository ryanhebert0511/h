#!/bin/sh
# Tackle Box: one paste installs every public iPhone tool, tests each one,
# and ends with one result. For a-Shell or a-Shell mini (free on the App Store).
# On https://ryanhebert0511.github.io/h/tackle/ tap Install everything, or paste:
#   curl -fsSL https://ryanhebert0511.github.io/h/tackle/install.sh | sh
#
# It downloads one installer file into Documents/tackle and runs it. That file
# fetches each tool from its own public page, checks it, installs it and tests it.
# Run the line again at any time to update. Nothing on the phone is sent anywhere.
#
# a-Shell's sh runs inside the app, so: no exit (it could close the window), no
# cd, no pipes, no heredocs, no python3 -c. Python is started on the last line,
# once sh has read the whole script.
TACKLE_DIR="$HOME/Documents/tackle"
TACKLE_SRC="https://raw.githubusercontent.com/ryanhebert0511/h/main/desk/all.py"
tackle_ok=1
if [ "$TERM_PROGRAM" != "a-Shell" ]; then
  echo "This runs in a-Shell or a-Shell mini, free on the App Store."
  echo "Open one of them and paste the line there."
  tackle_ok=0
fi
if [ "$tackle_ok" = 1 ] && ! mkdir -p "$TACKLE_DIR" 2>/dev/null; then
  echo "Can't write in $TACKLE_DIR."
  tackle_ok=0
fi
if [ "$tackle_ok" = 1 ]; then
  echo "Getting the Tackle Box installer..."
  rm -f "$TACKLE_DIR/all.new"
  # What counts is the file that arrived, not curl's exit code (a-Shell shares one).
  curl -fsSL --connect-timeout 20 --max-time 120 --retry 2 -o "$TACKLE_DIR/all.new" "$TACKLE_SRC"
  if [ -s "$TACKLE_DIR/all.new" ]; then
    mv -f "$TACKLE_DIR/all.new" "$TACKLE_DIR/all.py"
  elif [ -s "$TACKLE_DIR/all.py" ]; then
    echo "Couldn't download it; using the copy already here."
  else
    echo "Couldn't download it. Check the connection and paste the line again."
    tackle_ok=0
  fi
fi
if [ "$tackle_ok" = 1 ]; then
  python3 "$TACKLE_DIR/all.py"
fi
