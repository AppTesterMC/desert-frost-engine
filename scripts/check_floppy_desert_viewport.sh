#!/bin/sh
# Original observation: a center-view click outside does not enter a place.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
seed_dir="${DUNE_NINTH_DEMAND_SAVES:?Set DUNE_NINTH_DEMAND_SAVES to the retained original save directory}"
seed="$seed_dir/DUNE21S1.SAV"
expected=3cb774752ceb8e530d520edb63ceaa4518b79cf389c5b5347521c5fc7d24e126
[ -f "$seed" ] || { echo "Missing Log 1: $seed" >&2; exit 1; }
actual=$(shasum -a 256 "$seed" | cut -d ' ' -f 1)
[ "$actual" = "$expected" ] || { echo 'Log 1 does not match the retained original save' >&2; exit 1; }
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL desert viewport: build failed' >&2; exit 1;
}
mkdir -p "$base"
run=$(mktemp -d "$base/desert-viewport-XXXXXX")
mkdir -p "$run/saves" "$run/frames"
cp "$seed" "$run/saves/DUNE21S1.SAV"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_rng_seed=1\ndune_real_time=true\n' \
	"$run/saves" "$repo_root/tests/regression/floppy-desert-viewport.script" "$run/frames" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL desert viewport: engine failed (see $run/stdout.log)" >&2; exit 1
fi
log="$run/saves/dune-ios.log"
if awk '
 /Desert: Paul walks out of place/ {outside=1}
 /checkpoint before-click/ {before=1}
 before && !after && /Desert: Paul walks back into place/ {early=1}
 /checkpoint after-click/ {after=1; if (!before) bad=1}
 before && !matrix && /Desert: (Paul walks back into place|counted step)/ {early=1}
 /checkpoint after-left-view/ {left=1; if (!after) bad=1}
 /checkpoint after-right-view/ {right=1; if (!left) bad=1}
 /checkpoint after-view-matrix/ {matrix=1; if (!right) bad=1}
 matrix && !done && /Desert: Paul walks back into place/ {entered=1}
 /checkpoint after-compass/ {done=1; if (!entered) bad=1}
 END {exit !(outside && before && after && left && right && matrix && done && entered && !early && !bad)}
' "$log"; then
	echo "PASS desert viewport: view click stays outside, compass enters (evidence: $run)"
else
	echo "FAIL desert viewport: expected outside after view click and inside after compass (see $log)" >&2
	exit 1
fi
