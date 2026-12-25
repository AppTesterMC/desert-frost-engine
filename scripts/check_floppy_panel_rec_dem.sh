#!/bin/sh
# Verify the blocking-input decision survives an engine REC/DEM replay.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
case "${1:-}" in
	'') input="$repo_root/tests/regression/floppy-panel-fold-input.script"; marker='button-down left 160 163'; held=0 ;;
	--held) input="$repo_root/tests/regression/floppy-panel-fold-input-held.script"; marker='button-down left 160 163'; held=1 ;;
	--legacy) input="$repo_root/tests/regression/floppy-panel-fold-input-legacy.script"; marker='click left 160 163'; held=0 ;;
	--new-held) input="$repo_root/tests/regression/floppy-panel-fold-input-new-held.script"; marker='button-down left 160 163'; held=1 ;;
	*) echo 'usage: check_floppy_panel_rec_dem.sh [--held | --legacy | --new-held]' >&2; exit 2 ;;
esac
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL panel REC/DEM: build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/panel-rec-dem-XXXXXX")
mkdir -p "$run/rec-saves" "$run/rec-frames" "$run/dem-saves" "$run/dem-frames"
# REC polls during the logo, before the gameplay clock starts. Explicitly
# skip the logo and let the throne room settle before replaying the fixture.
{ printf 'wait 500\nkey ESC\nwait 2000\n'; cat "$input"; } > "$run/rec.script"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_rec=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\n' \
	"$run/rec-saves" "$run/rec.script" "$run/rec-frames" "$run/input.dunerec" > "$run/rec.ini"
printf '[scummvm]\nsavepath=%s\ndune_checkpoint_dir=%s\ndune_dem=%s\ndune_trace_demo_input=true\n' \
	"$run/dem-saves" "$run/dem-frames" "$run/input.dunerec" > "$run/dem.ini"
for mode in rec dem; do
	if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
		perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/$mode.ini" --gfx-mode=surface \
		--no-fullscreen --path="$data" dune >"$run/$mode.stdout" 2>&1); then
		echo "FAIL panel REC/DEM: $mode failed (see $run/$mode.stdout)" >&2
		exit 1
	fi
done
rec_log="$run/rec-saves/dune-ios.log"
dem_log="$run/dem-saves/dune-ios.log"
if ! awk -v marker="$marker" -v held="$held" '
	# The talk folds its menu in when it opens, too: this is about its close.
	/Conversation: over/ {over=1}
	over && /Panel: floppy fold begins/ {begin=1}
	index($0, marker) && !press {if (!begin || end) bad=1; press=1}
	over && /Panel: floppy fold ends/ {end=1}
	/button-up left 160 163/ && held {if (!end) bad=1; released=1}
	END {exit !(begin && press && end && (!held || released) && !bad)}
' "$rec_log"; then
	echo "FAIL panel REC/DEM: tested input did not cross the fold as intended (see $rec_log)" >&2
	exit 1
fi
if ! grep -q 'REC: finalized' "$rec_log" || ! grep -q 'DEM: completed' "$dem_log" ||
		[ "$(grep -c 'Command selected: SEE DUNE MAP' "$rec_log")" != 1 ] ||
		[ "$(grep -c 'Command selected: SEE DUNE MAP' "$dem_log")" != 1 ]; then
	echo "FAIL panel REC/DEM: missing completion or map event (see $run)" >&2
	exit 1
fi
for log in "$rec_log" "$dem_log"; do
	if ! awk '
		/Conversation: over/ {over=1}
		over && /Panel: floppy fold begins/ {begin=1}
		over && /Panel: floppy fold ends/ {if (!begin) bad=1; end=1}
		/Command selected: SEE DUNE MAP/ {if (!end) bad=1; maps++}
		END {exit !(begin && end && maps == 1 && !bad)}
	' "$log"; then
		echo "FAIL panel REC/DEM: fold or map action missing or out of order (see $log)" >&2
		exit 1
	fi
done
if ! awk '
	/DEM delivered mouse:/ {last=$0}
	/Command selected: SEE DUNE MAP/ {if (last !~ /type 4 at 160,163/) bad=1; maps++}
	END {exit !(maps == 1 && !bad)}
' "$dem_log"; then
	echo "FAIL panel REC/DEM: replayed map action did not follow the recorded press (see $dem_log)" >&2
	exit 1
fi
if [ "${1:-}" != --new-held ] && ! awk '
	/Command selected: SEE DUNE MAP/ {maps++}
	/checkpoint panel-fold-ignored-click/ {if (maps) bad=1; seen=1}
	END {exit !(seen && !bad)}
' "$rec_log"; then
	echo "FAIL panel REC/DEM: the blocked click was not ignored during REC (see $rec_log)" >&2
	exit 1
fi
python3 - "$run/input.dunerec" "${1:-}" <<'PY'
import struct
import sys
from pathlib import Path
data = Path(sys.argv[1]).read_bytes()
if data[:8] != b'DUNEREC1':
    raise SystemExit('FAIL panel REC/DEM: unexpected recording format')
_, count = struct.unpack_from('<II', data, 8)
pos = 16
for i in range(count + 1):
    if i:
        pos += 1
    size, = struct.unpack_from('<H', data, pos)
    pos += 2 + size
if (len(data) - pos) % 20:
    raise SystemExit('FAIL panel REC/DEM: truncated event data')
target = []
ended = None
while pos < len(data):
    timestamp, stage, event, x, y, *_ = struct.unpack_from('<IHHhhIHBB', data, pos)
    pos += 20
    if (x, y) == (160, 163) and event in (3, 4, 5):
        target.append((timestamp, stage, event))
    if event == 0xffff:
        ended = (timestamp, stage)
expected = [3, 4, 5] if sys.argv[2] == '--new-held' else [3, 5, 4]
if [event for _, _, event in target] != expected or not ended or any(stage != ended[1] for _, stage, _ in target):
    raise SystemExit(f'FAIL panel REC/DEM: sampled mouse events {target}, expected {expected}')
last_input = target[-1][0]
delay = ended[0] - last_input
window = (100, 550) if sys.argv[2] == '--new-held' else (700, 1500)
if not window[0] <= delay <= window[1]:
    raise SystemExit(f'FAIL panel REC/DEM: final relevant event is {delay} ms before end, expected {window}')
PY
python3 - "$run/rec-frames/panel-fold-fresh-click.png" "$run/dem-frames/demo-end.png" <<'PY'
import sys
from PIL import Image, ImageChops
a, b = [Image.open(p).convert('RGB') for p in sys.argv[1:]]
if a.size != b.size or ImageChops.difference(a, b).getbbox():
    raise SystemExit('FAIL panel REC/DEM: replayed final frame differs from recording')
PY
echo "PASS panel REC/DEM: same single map click and final frame (evidence: $run)"
