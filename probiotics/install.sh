#!/bin/sh
# One-tap install of the Probiotic field guide tool for a-Shell (free on the App Store).
# Tap "Install in a-Shell" on https://ryanhebert0511.github.io/h/probiotics/ or paste this line into a-Shell:
#   curl -fsSL https://ryanhebert0511.github.io/h/probiotics/install.sh | sh
#
# It downloads one file into Documents. That file holds the whole tool, checks itself
# against its own fingerprint, keeps your older copy as a backup, installs
# probiotics.py, runs the built-in checks and removes itself. Run the line again at any
# time to update. Nothing about you is sent, and your plan and log are not touched.
#
# a-Shell's sh runs inside the app, so: no exit (it could close the window), no cd, no
# pipes, no heredocs, no python3 -c. Python is started on the last line.
PFG_BASE="${PFG_BASE:-https://ryanhebert0511.github.io/h/probiotics/}"
PFG_DIR="$HOME/Documents"
if [ ! -d "$PFG_DIR" ]; then
  PFG_DIR="$HOME"
fi
PFG_FILE="$PFG_DIR/install_probiotics.py"
echo "Downloading the Probiotic field guide 2.1.0 ..."
rm -f "$PFG_FILE"
# What counts is that the file arrived whole. It checks its own fingerprint when it runs.
curl -fsSL --connect-timeout 20 --max-time 120 --retry 2 "${PFG_BASE}install_probiotics.py" -o "$PFG_FILE"
if [ ! -s "$PFG_FILE" ]; then
  echo "The download failed, so nothing was changed."
  echo "Check the internet connection, then run the line again."
fi
if [ -s "$PFG_FILE" ]; then python3 "$PFG_FILE" --clean; fi
