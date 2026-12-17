#!/bin/sh
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
out=${1:-${TMPDIR:-$HOME/Library/Caches/Cryogenic-local/tmp}/dune-dosbox-input/bridge.dylib}
mkdir -p "$(dirname -- "$out")"
clang++ -std=c++17 -dynamiclib -I/opt/homebrew/include/SDL2 -undefined dynamic_lookup \
	"$script_dir/dosbox_input_bridge.cpp" -o "$out"
printf '%s\n' "$out"
