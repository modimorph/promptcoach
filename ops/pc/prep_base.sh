#!/bin/bash
set -eu
SRC=$1; NAME=$2; DST=$HOME/coach/base/$NAME
[ -f "$SRC/config.json" ] || { echo "PREP_ERROR no config.json in $SRC"; exit 4; }
mkdir -p "$DST"
cp -u "$SRC"/* "$DST"/
fsum() { find -L "$1" -maxdepth 1 -type f -name '[!.]*' -printf '%s\n' | awk '{s+=$1} END {print s+0}'; }
a=$(fsum "$SRC"); b=$(fsum "$DST")
[ "$a" = "$b" ] || { echo "PREP_ERROR size $SRC=$a vs $DST=$b"; exit 5; }
echo "BASE_DIR=$DST"
