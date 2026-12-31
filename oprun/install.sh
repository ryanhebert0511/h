#!/bin/sh
# One-paste install of oprun for a-Shell (free on the App Store).
# Tap Set up oprun on https://ryanhebert0511.github.io/h/oprun/ or paste this line into a-Shell:
#   curl -fsSL https://ryanhebert0511.github.io/h/oprun/install.sh | sh
#
# It downloads oprun.py and a small helper into Documents. The helper checks
# oprun.py against the fingerprint below, tries it, and only then puts it in
# place. An older copy stays until the new one has passed. The helper removes
# itself. Run the line again at any time to update. No key is asked for here.
#
# a-Shell's sh runs inside the app, so: no exit (it could close the window), no
# cd, no pipes, no heredocs, no python3 -c. Python is started on the last line,
# once sh has read the whole script.
OP_BASE="${OP_BASE:-https://ryanhebert0511.github.io/h/oprun}"
OP_SHA="70f94161a3b2b166a37d731d2b7f0f831c2d6eaeb0e6b5df862534f221d5ee86"
OP_DIR="$HOME/Documents"
op_ok=0
if [ ! -d "$OP_DIR" ]; then
  OP_DIR="$HOME"
fi
echo "Downloading oprun 3.0 ..."
rm -f "$OP_DIR/oprun.new" "$OP_DIR/oprun-finish.py"
# What counts is that a file arrived, not curl's exit code: some a-Shell versions
# share one exit code between commands that run at the same time, as these do.
curl -fsSL --connect-timeout 20 --max-time 90 --retry 2 "$OP_BASE/oprun.py" -o "$OP_DIR/oprun.new"
if [ -s "$OP_DIR/oprun.new" ]; then
  curl -fsSL --connect-timeout 20 --max-time 90 --retry 2 "$OP_BASE/finish.py" -o "$OP_DIR/oprun-finish.py"
  if [ -s "$OP_DIR/oprun-finish.py" ]; then
    op_ok=1
  fi
fi
if [ "$op_ok" = 0 ]; then
  rm -f "$OP_DIR/oprun.new" "$OP_DIR/oprun-finish.py"
  echo "The download failed, so nothing was changed."
  echo "Check the internet connection, then paste the line again."
else
  echo "Checking it ..."
fi
if [ "$op_ok" = 1 ]; then python3 "$OP_DIR/oprun-finish.py" "$OP_SHA" "$OP_DIR"; fi
