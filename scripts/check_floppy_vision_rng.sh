#!/bin/sh
# Reproduce the original condition-686 vision's effect on the shared DOS RNG.
set -u
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL vision RNG: build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/vision-rng-XXXXXX") || exit 1
mkdir -p "$run/saves" "$run/frames"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_rng_seed=2\ndune_story_setup=harvester-vision-rng\n' \
	"$run/saves" "$repo_root/tests/regression/harvester-vision-rng.script" "$run/frames" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL vision RNG: engine failed (see $run/stdout.log)" >&2
	exit 1
fi
log="$run/saves/dune-ios.log"
if grep -q 'condition 686,' "$log" && grep -q 'Story setup: harvester vision RNG probe 0xcc46' "$log"; then
	echo "PASS floppy harvester vision: original condition and subsequent RNG value (evidence: $run)"
else
	echo "FAIL floppy harvester vision: missing condition 686 or expected RNG value (see $log)" >&2
	exit 1
fi
