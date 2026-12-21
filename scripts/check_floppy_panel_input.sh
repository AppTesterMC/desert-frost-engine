#!/bin/sh
# Verify a click during the floppy panel fold is delivered once afterward.
set -u
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
case "${1:-}" in
	'') recording=0 ;;
	--record) recording=1 ;;
	*) echo 'usage: check_floppy_panel_input.sh [--record]' >&2; exit 2 ;;
esac
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL panel input: build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/panel-input-XXXXXX") || exit 1
mkdir -p "$run/saves" "$run/frames"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\n' \
	"$run/saves" "$repo_root/tests/regression/floppy-panel-fold-input.script" "$run/frames" > "$run/game.ini"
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
if awk '
 /Panel: floppy fold begins/ {fold=1}
 /button-down left 160 163/ {if (!fold || end) bad=1; queued=1}
 /Panel: floppy fold ends/ {end=1}
 /Command selected: SEE DUNE MAP/ {if (!end || !queued) bad=1; maps++}
 /checkpoint panel-fold-queued-map/ {checkpoint=1}
 END {exit !(fold && queued && end && maps == 1 && checkpoint && !bad)}
' "$log" && [ -f "$run/frames/panel-fold-queued-map.png" ]; then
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
	echo "PASS panel input: queued click opens the map once (evidence: $run)"
else
	echo "FAIL panel input: missing or misordered input (see $log)" >&2
	exit 1
fi
