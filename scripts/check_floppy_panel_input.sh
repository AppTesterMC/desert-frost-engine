#!/bin/sh
# Verify the native mouse-state behavior for a click during the panel fold.
set -u
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
recording=0
legacy=0
held=0
new_held=0
for arg in "$@"; do
	case "$arg" in
		--record) recording=1 ;;
		--legacy) legacy=1 ;;
		--held) held=1 ;;
		--new-held) new_held=1 ;;
		*) echo 'usage: check_floppy_panel_input.sh [--record] [--legacy | --held | --new-held]' >&2; exit 2 ;;
	esac
done
[ $((legacy + held + new_held)) -le 1 ] || { echo 'Choose one input case' >&2; exit 2; }
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL panel input: build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/panel-input-XXXXXX") || exit 1
mkdir -p "$run/saves" "$run/frames"
input="$repo_root/tests/regression/floppy-panel-fold-input.script"
marker='button-down left 160 163'
if [ "$legacy" = 1 ]; then
	input="$repo_root/tests/regression/floppy-panel-fold-input-legacy.script"
	marker='click left 160 163'
fi
if [ "$held" = 1 ]; then
	input="$repo_root/tests/regression/floppy-panel-fold-input-held.script"
fi
if [ "$new_held" = 1 ]; then
	input="$repo_root/tests/regression/floppy-panel-fold-input-new-held.script"
fi
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\n' \
	"$run/saves" "$input" "$run/frames" > "$run/game.ini"
if [ "$recording" = 1 ]; then
	mkdir -p "$run/recording"
	printf 'dune_record=%s\n' "$run/recording" >> "$run/game.ini"
fi
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL panel input: engine failed (see $run/stdout.log)" >&2
	exit 1
fi
log="$run/saves/dune-ios.log"
if awk -v marker="$marker" -v newheld="$new_held" -v held="$held" '
 # The talk folds its menu in when it opens, too: this is about its close.
 /Conversation: over/ {over=1}
 over && /Panel: floppy fold begins/ {fold=1}
 index($0, marker) && !queued {if (!fold || end) bad=1; queued=1}
 over && /Panel: floppy fold ends/ {end=1}
 /button-up left 160 163/ && (held || newheld) {if (!end) bad=1; released=1}
 /Command selected: SEE DUNE MAP/ {if (!end || !queued || (!ignored && !newheld)) bad=1; maps++}
 /checkpoint panel-fold-ignored-click/ {if (maps) bad=1; ignored=1}
 /checkpoint panel-fold-fresh-click/ {if (maps != 1) bad=1; checkpoint=1}
 END {exit !(fold && queued && end && (ignored || newheld) && (!(held || newheld) || released) && maps == 1 && checkpoint && !bad)}
' "$log" && { [ "$new_held" = 1 ] || [ -f "$run/frames/panel-fold-ignored-click.png" ]; } &&
		[ -f "$run/frames/panel-fold-fresh-click.png" ]; then
	if [ "$recording" = 1 ]; then
		python3 - "$run/recording" <<'PY' || exit 1
import re
import sys
from pathlib import Path
frames = sorted(Path(sys.argv[1]).glob('f*-d*.bmp'))
durations = [int(re.search(r'-d(\d+)\.bmp$', p.name).group(1)) for p in frames]
fold = [(n + 1) * 2000 // 70 - n * 2000 // 70 for n in range(17)]
if not any(durations[i:i + len(fold)] == fold for i in range(len(durations) - len(fold) + 1)):
    raise SystemExit('FAIL panel input: recorded fold does not contain all 17 timed frames')
print('PASS panel input: recording contains all 17 timed fold frames')
PY
	fi
	if [ "$new_held" = 1 ]; then
		echo "PASS panel input: new held press opens map after fold (evidence: $run)"
	else
		echo "PASS panel input: click during fold ignored; fresh click opens map (evidence: $run)"
	fi
else
	echo "FAIL panel input: missing or misordered input (see $log)" >&2
	exit 1
fi
