#!/bin/sh
# A processed mouse release resets the original floppy's vision idle timer.
# DUNE_DATA_FLOPPY may also name the DOS CD folder (DUNE.DAT and DNCDPRG.EXE): the CD
# keeps the same idle rule (CD db4c-db66, d87d-d897), and this check fails on the CD before it.
set -u
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
test_case="${1:-left}"
button="$test_case"
case "$button" in left|right|right-press|held-left|held-right|held-both|legacy-click) ;; *) echo 'usage: check_floppy_vision_input_idle.sh [left|right|right-press|held-left|held-right|held-both|legacy-click]' >&2; exit 2 ;; esac
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL vision input idle: build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/vision-input-idle-XXXXXX") || exit 1
mkdir -p "$run/saves" "$run/frames"
require_up=1
require_held=0
if [ "$button" = held-both ]; then
	button=right
	require_held=1
	cp "$repo_root/tests/regression/vision-idle-held-both.script" "$run/input.script"
elif [ "$button" = held-left ] || [ "$button" = held-right ]; then
	button="${button#held-}"
	require_held=1
	sed "s/button-down left /button-down $button /; s/button-up left /button-up $button /" \
		"$repo_root/tests/regression/vision-idle-held-input.script" > "$run/input.script"
elif [ "$button" = legacy-click ]; then
	cp "$repo_root/tests/regression/vision-idle-legacy-click.script" "$run/input.script"
elif [ "$button" = right-press ]; then
	button=right
	require_up=0
	cp "$repo_root/tests/regression/vision-idle-right-press.script" "$run/input.script"
else
	sed "s/button-down left /button-down $button /; s/button-up left /button-up $button /" \
		"$repo_root/tests/regression/vision-idle-input-edges.script" > "$run/input.script"
fi
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\ndune_story_setup=vision-idle-input-edges\n' \
	"$run/saves" "$run/input.script" "$run/frames" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL vision input idle: engine failed (see $run/stdout.log)" >&2
	exit 1
fi
log="$run/saves/dune-ios.log"
if [ "$button" = legacy-click ]; then
	if awk '/click left 1 1/ {click=1} /Vision: message 0x201 \(dream\)/ {dream=1} /checkpoint after-dream/ {after=1; if (!dream) missing=1} END {exit !(click && dream && after && !missing)}' "$log"; then
		echo "PASS vision input idle: legacy click remains momentary (evidence: $run)"
		exit 0
	fi
	echo "FAIL vision input idle: legacy click kept the button held (see $log)" >&2
	exit 1
fi
if awk -v button="$button" -v require_up="$require_up" -v require_held="$require_held" '
 index($0, "button-down " button " 1 1") {down=1}
 index($0, "button-up " button " 1 1") {if (!down) bad=1; up=1}
 /Vision: message 0x201 \(dream\)/ {dream=1; if (!before) early=1}
 /checkpoint while-held/ {held=1; if (dream) early=1; if (!down || up) bad=1}
 /checkpoint before-dream/ {before=1; if (require_up && !up) bad=1}
 /checkpoint after-dream/ {after=1; if (!dream) missing=1}
 END {exit !(down && (up || !require_up) && (held || !require_held) && before && after && dream && !early && !missing && !bad)}
' "$log"; then
	echo "PASS vision input idle: $test_case timing (evidence: $run)"
else
	echo "FAIL vision input idle: dream was early or missing (see $log)" >&2
	exit 1
fi
