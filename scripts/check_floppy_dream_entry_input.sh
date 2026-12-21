#!/bin/sh
# Verify a short mouse click is sampled across the blocking dream entry.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
mode="${1:-click}"
case "$mode" in
	click) input="$repo_root/tests/regression/vision-dream-entry-click.script" ;;
	quit) input="$repo_root/tests/regression/vision-dream-entry-quit.script" ;;
	*) echo 'usage: check_floppy_dream_entry_input.sh [click|quit]' >&2; exit 2 ;;
esac
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL dream entry input: build failed' >&2; exit 1;
}
mkdir -p "$base"
run=$(mktemp -d "$base/dream-entry-input-XXXXXX")
mkdir -p "$run/saves" "$run/frames"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\ndune_story_setup=vision-idle-input-edges\n' \
	"$run/saves" "$input" "$run/frames" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL dream entry input: engine failed (see $run/stdout.log)" >&2; exit 1
fi
log="$run/saves/dune-ios.log"
if [ "$mode" = quit ]; then
	if awk '/Vision: floppy dream entry begins/ {begin=1} /Script line.*quit/ {quit=1; if (!begin || end) bad=1} /Vision: floppy dream entry ends/ {end=1; if (!quit) bad=1} END {exit !(begin && quit && end && !bad)}' "$log"; then
		echo "PASS dream entry input: quit processed during effect (evidence: $run)"
		exit 0
	fi
	echo "FAIL dream entry input: quit was not processed during effect (see $log)" >&2; exit 1
fi
if awk '
 /Vision: floppy dream entry begins/ {begin=1}
 /button-down left 1 1/ {down=1; if (!begin || end) bad=1}
 /button-up left 1 1/ {up=1; if (!down || end) bad=1}
 /Vision: floppy dream entry ends/ {end=1; if (!up) bad=1}
 /Tap: the dream ends early/ {bad=1}
 /checkpoint dream-after-hidden-click/ {done=1; if (!end) bad=1}
 END {exit !(begin && down && up && end && done && !bad)}
' "$log"; then
	echo "PASS dream entry input: short click did not dismiss the dream (evidence: $run)"
else
	echo "FAIL dream entry input: unexpected event ordering (see $log)" >&2; exit 1
fi
