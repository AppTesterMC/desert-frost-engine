#!/bin/sh
# Regression fixtures only: exercise a deliberately unmatched dream message.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
case "${1:-plain}" in
 plain) setup=vision-idle-no-line; input="$repo_root/tests/regression/vision-no-line.script" ;;
 scene) setup=vision-idle-no-line-pending-scene; input="$repo_root/tests/regression/vision-no-line-pending-scene.script" ;;
 immediate) setup=vision-idle-no-line-immediate-scene; input="$repo_root/tests/regression/vision-no-line-pending-scene.script" ;;
 immediate-fold) setup=vision-idle-no-line-immediate-scene-fold; input="$repo_root/tests/regression/vision-no-line-pending-scene.script" ;;
 *) echo 'usage: check_floppy_vision_no_line.sh [plain|scene|immediate|immediate-fold]' >&2; exit 2 ;;
esac
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
 echo 'FAIL no-line fixture: build failed' >&2; exit 1;
}
mkdir -p "$base"
run=$(mktemp -d "$base/vision-no-line-XXXXXX")
mkdir -p "$run/saves" "$run/frames"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\ndune_scene_scripts=1\ndune_story_setup=%s\n' \
 "$run/saves" "$input" "$run/frames" "$setup" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
 perl -e 'alarm 90; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
 --no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
 echo "FAIL no-line fixture: engine failed (see $run/stdout.log)" >&2; exit 1
fi
log="$run/saves/dune-ios.log"
if ! awk -v setup="$setup" '
 /Vision: message 0x2ff \(dream\)/ {dream=1}
 dream && /Conversation: character 16, list 4/ {selected=1}
 selected && !ended && /Dialogue: entry/ {bad=1}
 selected && /Conversation: over/ {ended=1}
 /Vision: floppy dream entry begins/ {bad=1}
 /checkpoint after/ {after=1; if (!ended) bad=1}
 /checkpoint settled/ {settled=1; if (!ended) bad=1}
 /Conversation: character 0, list 0/ {laterTalk=1; if (!settled) bad=1}
 /Scene: script 0x128f starts/ {scene=1; if (!ended) bad=1}
 /Scene: script 0x1313 starts/ {immediate=1; if (!ended || after) bad=1}
 /Conversation: character 7, list 7/ {speaker=1; if (!immediate || after) bad=1}
 /Dialogue: entry 2734, condition 347, sentence 69/ {line=1; if (!speaker || after) bad=1}
 END {
   subsequent = setup == "vision-idle-no-line" ? laterTalk : (setup == "vision-idle-no-line-pending-scene" ? scene : immediate && speaker && line)
   exit !(dream && selected && ended && after && !bad && subsequent)
 }
' "$log"; then
 echo "FAIL no-line fixture: unmatched vision did not return (see $log)" >&2; exit 1
fi
if [ "$setup" = vision-idle-no-line ]; then
 baseline=settled
 expected=click-after
else
 baseline=before
 expected=after2
fi
python3 - "$run/frames" "$baseline" "$expected" "$setup" <<'PY'
from pathlib import Path
from PIL import Image, ImageChops
import sys
frames=Path(sys.argv[1])
before=Image.open(frames/(sys.argv[2]+'.png')).convert('RGB')
after=Image.open(frames/(sys.argv[3]+'.png')).convert('RGB')
if sum(pixel != (0,0,0) for pixel in ImageChops.difference(before,after).getdata()) < 1000:
    raise SystemExit('FAIL no-line fixture: expected later talk or staged scene is not visible')
if sys.argv[4] in ('vision-idle-no-line-immediate-scene', 'vision-idle-no-line-immediate-scene-fold'):
    # Chani's conversation box occupies this region in the actual screen, not
    # merely the engine's backing surface. The stale room lacks the tan box.
    box = after.crop((135, 25, 255, 65))
    tan = sum(1 for r, g, b in box.getdata() if r > 140 and g > 90 and b > 60 and r > g > b)
    if tan < 3500:
        raise SystemExit(f'FAIL no-line fixture: Chani dialogue is not visible ({tan} tan pixels)')
PY
echo "PASS no-line fixture ($setup): unmatched dream returned and subsequent view appeared (evidence: $run)"
