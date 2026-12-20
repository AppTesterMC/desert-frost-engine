#!/bin/sh
# The original floppy returns to the desert after a harvester-loss dream.
set -u
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL desert vision: build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/desert-vision-XXXXXX") || exit 1
mkdir -p "$run/saves" "$run/frames"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_rng_seed=2\ndune_story_setup=harvester-vision-desert\n' \
	"$run/saves" "$repo_root/tests/regression/harvester-vision-desert.script" "$run/frames" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL desert vision: engine failed (see $run/stdout.log)" >&2
	exit 1
fi
log="$run/saves/dune-ios.log"
if ! grep -q 'Desert: Paul walks out of place' "$log" ||
		! grep -q 'Vision: message 0xf06 (dream)' "$log" ||
		! grep -q 'condition 686,' "$log" ||
		! grep -q 'Vision: the dream ends' "$log" ||
		[ ! -f "$run/frames/after-harvester-dream.png" ]; then
	echo "FAIL desert vision: dream did not present and close (see $log)" >&2
	exit 1
fi
if awk '/Vision: the dream ends/{seen=1} seen && /Tap:.*command WAIT FOR /{ok=1} END{exit !ok}' "$log"; then
	echo "PASS desert vision: returned to usable desert commands (evidence: $run)"
else
	echo "FAIL desert vision: desert WAIT command unavailable after dream (see $log)" >&2
	exit 1
fi
