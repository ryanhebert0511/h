#!/bin/sh
# Fetches the upstream sources the checks read, at the exact commits the
# checks were written against, into the folder named as $1. Nothing fetched
# here is run: the checks read these files as text.
#
#   sh upstream.sh /tmp/up && ICTRL_UPSTREAM=/tmp/up python3 run_checks.py
set -eu
UP="${1:?usage: upstream.sh FOLDER}"
mkdir -p "$UP/siboot_src" "$UP/ashell_src" "$UP/ictrl_src" "$UP/ictrl"

# name, repository, commit, then the only paths wanted (none: the whole tree)
get() {
  dir="$1"; repo="$2"; commit="$3"; shift 3
  if [ ! -d "$dir/.git" ]; then
    git clone --quiet --filter=blob:none --no-checkout "https://github.com/$repo.git" "$dir"
  fi
  if [ "$#" -gt 0 ]; then
    git -C "$dir" sparse-checkout set --no-cone "$@"
  fi
  git -C "$dir" checkout --quiet "$commit"
}

get "$UP/siboot_src/repo" FrizzleM/siboot 8ca90ee78e04ef40c2e4909c84e878edb42265e6
get "$UP/ictrl_src/repo" OpenMinis/iCTRL bd053710b614963fe9dfd50862b596ec791bc7f6
get "$UP/sidestore_src" SideStore/SideStore 613382511840fe3a8bcbb604eeb16edee492ce8e \
  /SideStore/DeepLinks/URLHandler.swift /AltStore/Info.plist
get "$UP/ashell_src/repo" holzschu/a-shell e6704ec7a3d616c5cf89fb6994c55f8fb374025b \
  /a-Shell/Info.plist /a-Shell/SceneDelegate.swift /a-Shell-mini-Info.plist \
  /a-Shell/ExtraCommands.swift /a-Shell/AppDelegate.swift /Util/CommandEnvironment.swift \
  /a-Shell.xcodeproj/project.pbxproj /en.lproj/Intents.intentdefinition \
  /a-Shell-Intents/PutFileIntentHandler.swift
get "$UP/ashell_src/ios_system" holzschu/ios_system 311c82db5f8b3b5b40595e76af71206fdc979cc9 \
  /ios_system.m /text_cmds_grp/say.m

# The runner package, kept only if it is the one the setup pins.
sum256() { if command -v sha256sum > /dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
IPA="$UP/ictrl/iCTRLUITests-Runner.ipa"
WANT=67450de1524837b137b1ba0175ed16c8850b951ef0127c7c765aa8f3c4702652
if [ ! -f "$IPA" ] || [ "$(sum256 "$IPA")" != "$WANT" ]; then
  curl -fsSL -o "$IPA" "https://github.com/OpenMinis/iCTRL/releases/download/v1.98.16/iCTRLUITests-Runner.ipa"
  if [ "$(sum256 "$IPA")" != "$WANT" ]; then
    echo "the runner package's checksum is not the pinned one" >&2
    exit 1
  fi
fi
echo "upstream sources are in $UP"
