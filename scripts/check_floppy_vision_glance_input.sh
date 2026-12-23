#!/bin/sh
# Mouse state sampled across a blocking vision glance.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
mode="${1:-short}"
case "$mode" in short|held) ;; *) echo 'usage: check_floppy_vision_glance_input.sh [short|held]' >&2; exit 2 ;; esac
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL vision glance input: build failed' >&2; exit 1;
}
mkdir -p "$base"
run=$(mktemp -d "$base/vision-glance-input-XXXXXX")
mkdir -p "$run/saves" "$run/frames"
if [ "$mode" = held ]; then
	sed 's/wait 90/wait 1000/' "$repo_root/tests/regression/vision-glance-mouse.script" > "$run/input.script"
else
	cp "$repo_root/tests/regression/vision-glance-mouse.script" "$run/input.script"
fi
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\ndune_story_setup=vision-idle-input-edges\n' \
	"$run/saves" "$run/input.script" "$run/frames" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL vision glance input: engine failed (see $run/stdout.log)" >&2; exit 1
fi
log="$run/saves/dune-ios.log"
if awk -v mode="$mode" '
 /Vision: floppy fine glance begins/ {started=1}
 /button-down left 1 1/ {down=1; if (!started || ended) bad=1}
 /button-up left 1 1/ {up=1; if (!down) bad=1; if (mode == "short" && ended) bad=1}
 /Vision: floppy glance ends/ {ended=1; if (!down) bad=1}
 /Tap: room .* view at \(1, 1\)/ {tap++; if (!ended || (mode == "held" && up)) bad=1}
 /checkpoint finished/ {finished=1}
 END {exit !(started && down && up && ended && finished && !bad && ((mode == "short" && tap == 0) || (mode == "held" && tap == 1)))}
' "$log"; then
	echo "PASS vision glance input: $mode mouse state (evidence: $run)"
else
	echo "FAIL vision glance input: $mode event order (see $log)" >&2; exit 1
fi
