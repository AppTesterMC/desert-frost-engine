#!/bin/sh
# Verify the input harness accepts distinct mouse down/up events.
set -u
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL input edges: build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/input-edges-XXXXXX") || exit 1
mkdir -p "$run/saves" "$run/frames"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\n' \
	"$run/saves" "$repo_root/tests/regression/input-button-edges.script" "$run/frames" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL input edges: engine failed (see $run/stdout.log)" >&2
	exit 1
fi
log="$run/saves/dune-ios.log"
if grep -q 'button-down left 160 163' "$log" && grep -q 'button-up left 160 163' "$log" &&
		[ "$(grep -c 'Command selected: SEE DUNE MAP' "$log")" = 1 ] &&
		! grep -q 'Map command: EXIT MAPS' "$log" &&
		[ -f "$run/frames/button-edges-map.png" ]; then
	echo "PASS input edges: separate press/release, one map command (evidence: $run)"
else
	echo "FAIL input edges: missing edge, map command or checkpoint (see $log)" >&2
	exit 1
fi
