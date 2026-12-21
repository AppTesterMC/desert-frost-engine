#!/bin/sh
# Real game-screen check for the observed floppy dream-entry effect.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL dream entry: build failed' >&2; exit 1;
}
mkdir -p "$base"
run=$(mktemp -d "$base/dream-entry-XXXXXX")
mkdir -p "$run/saves" "$run/frames"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\ndune_story_setup=vision-idle-input-edges\n' \
	"$run/saves" "$repo_root/tests/regression/vision-dream-entry.script" "$run/frames" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL dream entry: engine failed (see $run/stdout.log)" >&2; exit 1
fi
log="$run/saves/dune-ios.log"
if ! awk '
 /Vision: floppy dream entry begins/ {begin=1}
 /checkpoint dream-entry-early/ {early=1; if (!begin || end) bad=1}
 /checkpoint dream-entry-middle/ {middle=1; if (!early || end) bad=1}
 /Vision: floppy dream entry ends/ {end=1; if (!middle) bad=1}
 /checkpoint dream-entry-complete/ {complete=1; if (!end) bad=1}
 END {exit !(begin && early && middle && end && complete && !bad)}
' "$log"; then
	echo "FAIL dream entry: effect missing or checkpoints out of order (see $log)" >&2; exit 1
fi
python3 - "$run/frames" <<'PY'
from pathlib import Path
from PIL import Image, ImageChops
import json
import sys
frames = Path(sys.argv[1])
def view(name):
    return Image.open(frames / (name + '.png')).convert('RGB').crop((0, 0, 320, 152))
room = view('room-before-dream')
early = view('dream-entry-early')
middle = view('dream-entry-middle')
complete = view('dream-entry-complete')
def changed(a, b):
    return sum(pixel != (0, 0, 0) for pixel in ImageChops.difference(a, b).getdata())
if min(changed(room, early), changed(early, middle), changed(middle, complete)) < 1000:
    raise SystemExit('FAIL dream entry: view did not visibly progress')
def uniform_blocks(image, size):
    return sum(len({image.getpixel((x + dx, y + dy)) for dy in range(size) for dx in range(size)}) == 1
               for y in range(0, 152, size) for x in range(0, 320, size))
if uniform_blocks(early, 2) < 12100 or uniform_blocks(middle, 8) < 750:
    raise SystemExit('FAIL dream entry: expected 2x2 then 8x8 mosaic phases')
if uniform_blocks(complete, 2) >= 12000:
    raise SystemExit('FAIL dream entry: final view remains pixelated')
cursor = lambda name: json.loads((frames / (name + '.json')).read_text())['cursor_visible']
if cursor('dream-entry-early') or cursor('dream-entry-middle') or not cursor('dream-entry-complete'):
    raise SystemExit('FAIL dream entry: cursor was not hidden and restored')
panel = lambda name: Image.open(frames / (name + '.png')).convert('RGB').crop((0, 152, 320, 200))
if changed(panel('dream-entry-early'), panel('dream-entry-middle')) < 1000 or \
        changed(panel('dream-entry-middle'), panel('dream-entry-complete')) < 100:
    raise SystemExit('FAIL dream entry: palette or final panel did not change')
print('PASS dream entry: room, intermediate transition and dream are visibly distinct')
PY
echo "Evidence: $run"
