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
status=0
run_case() {
	setup=$1 seed=$2 condition=$3 expected=$4
	run=$(mktemp -d "$base/vision-rng-XXXXXX") || return 1
	mkdir -p "$run/saves" "$run/frames"
	printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_rng_seed=%s\ndune_story_setup=%s\n' \
		"$run/saves" "$repo_root/tests/regression/harvester-vision-rng.script" "$run/frames" "$seed" "$setup" > "$run/game.ini"
	if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
		perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
		--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
		echo "FAIL $setup: engine failed (see $run/stdout.log)" >&2
		return 1
	fi
	log="$run/saves/dune-ios.log"
	if grep -q "condition $condition," "$log" && grep -q "Story setup: $setup probe $expected" "$log"; then
		echo "PASS $setup: original condition and subsequent RNG value (evidence: $run)"
	else
		echo "FAIL $setup: missing condition $condition or expected RNG value (see $log)" >&2
		return 1
	fi
}
run_case harvester-vision-rng 2 686 0xcc46 || status=1
run_case arrival-vision-rng 17984 681 0xd201 || status=1
run_case reminder-vision-rng 46510 691 0xc7a7 || status=1
exit "$status"
