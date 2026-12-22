#!/bin/sh
# One-tap start of the iPhone-only iCTRL setup, for a-Shell or a-Shell mini
# (App Store) on iOS 27 or later. Tap the Install button on the page next to
# this file, or paste into a-Shell:
#   curl -fsSL https://raw.githubusercontent.com/ryanhebert0511/h/main/ictrl/install.sh | sh
#
# It downloads ictrl_setup.py (next to this file), installs siboot from its
# author's own install script when it isn't there yet, and starts the setup.
# Run it again at any time: every run carries on from where the setup stands.
#
# Written as siboot's install.sh is, for the same reasons: a-Shell's sh is
# dash running inside the app, so no exit (it could close the window), no cd,
# no pipes, no heredocs, no python3 -c. The setup is started on the last
# line, once dash has read the whole script.
ICTRL_BASE="${ICTRL_BASE:-https://raw.githubusercontent.com/ryanhebert0511/h/main/ictrl}"
ICTRL_SIBOOT="${ICTRL_SIBOOT:-https://raw.githubusercontent.com/FrizzleM/siboot/main/ashell/install.sh}"
ICTRL_DOCS="$HOME/Documents"
ICTRL_DIR="$ICTRL_DOCS/ictrl"
ictrl_ok=1
if [ "$TERM_PROGRAM" != "a-Shell" ]; then
  echo "This runs in a-Shell or a-Shell mini, free on the App Store."
  echo "Open one of them and paste the line there."
  ictrl_ok=0
fi
if [ "$ictrl_ok" = 1 ]; then
  if ! mkdir -p "$ICTRL_DIR" "$ICTRL_DOCS/bin" 2>/dev/null; then
    echo "Can't write in $ICTRL_DOCS."
    ictrl_ok=0
  fi
fi
if [ "$ictrl_ok" = 1 ]; then
  echo "Downloading the setup..."
  rm -f "$ICTRL_DIR/ictrl_setup.new"
  curl -fsSL --connect-timeout 20 -o "$ICTRL_DIR/ictrl_setup.new" "$ICTRL_BASE/ictrl_setup.py"
  if [ -s "$ICTRL_DIR/ictrl_setup.new" ]; then
    mv -f "$ICTRL_DIR/ictrl_setup.new" "$ICTRL_DIR/ictrl_setup.py"
  elif [ -s "$ICTRL_DIR/ictrl_setup.py" ]; then
    echo "Couldn't download it; using the copy already here."
  else
    echo "Couldn't download the setup. Check the connection and try again."
    ictrl_ok=0
  fi
fi
if [ "$ictrl_ok" = 1 ] && [ ! -f "$ICTRL_DOCS/bin/siboot" ]; then
  echo "Getting siboot from its author's install script..."
  rm -f "$ICTRL_DIR/siboot-install.sh"
  curl -fsSL --connect-timeout 20 -o "$ICTRL_DIR/siboot-install.sh" "$ICTRL_SIBOOT"
  if [ -s "$ICTRL_DIR/siboot-install.sh" ]; then
    # Its own script, run in this shell; it checks siboot's SHA-256 itself.
    # SIBOOT_NO_START: the setup opens siboot when it is its turn.
    # shellcheck disable=SC2034  # read by siboot's installer, sourced below
    SIBOOT_NO_START=1
    . "$ICTRL_DIR/siboot-install.sh"
  else
    echo "Couldn't download siboot's install script."
  fi
fi
if [ "$ictrl_ok" = 1 ]; then
  python3 "$ICTRL_DIR/ictrl_setup.py" go
fi
