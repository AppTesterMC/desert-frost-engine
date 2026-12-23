#!/bin/sh
# An absent sender must cause a real glance before its floppy dream.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
case "${1:-absent}" in
	absent) setup=vision-idle-input-edges ;;
	present) setup=vision-idle-present ;;
	none) setup=vision-idle-no-queue ;;
	*) echo 'usage: check_floppy_vision_glance.sh [absent|present|none]' >&2; exit 2 ;;
esac
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL vision glance: build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/vision-glance-XXXXXX")
mkdir -p "$run/saves" "$run/frames"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_real_time=true\ndune_story_setup=%s\n' \
	"$run/saves" "$repo_root/tests/regression/vision-idle-glance.script" "$run/frames" "$setup" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL vision glance: engine failed (see $run/stdout.log)" >&2
	exit 1
fi
log="$run/saves/dune-ios.log"
if [ "$setup" != vision-idle-input-edges ]; then
	if grep -q 'Vision: floppy .* glance begins' "$log"; then
		echo "FAIL vision glance: unexpected glance ($setup; see $log)" >&2
		exit 1
	fi
	if [ "$setup" = vision-idle-present ] && ! grep -q 'Vision: message 0x201 (in person)' "$log"; then
		echo "FAIL vision glance: present sender did not deliver the message (see $log)" >&2
		exit 1
	fi
	if [ "$setup" = vision-idle-no-queue ] && grep -q 'Vision: message 0x201' "$log"; then
		echo "FAIL vision glance: empty queue delivered a message (see $log)" >&2
		exit 1
	fi
	echo "PASS vision glance: $setup does not render a glance (evidence: $run)"
	exit 0
fi
if ! awk '/Vision: floppy fine glance begins/{glance=1} /Vision: floppy medium glance begins/{medium=1; if (!glance) bad=1} /Vision: message 0x201 \(dream\)/{dream=1; if (!medium) bad=1} END{exit !(glance && medium && dream && !bad)}' "$log"; then
	echo "FAIL vision glance: expected fine and medium glances before dream (see $log)" >&2
	exit 1
fi
python3 - "$run/frames" <<'PY'
from pathlib import Path
from PIL import Image, ImageChops
import sys
frames = Path(sys.argv[1])
before = Image.open(frames / 'before-glance.png').convert('RGB').crop((0, 0, 320, 152))
during = Image.open(frames / 'during-glance.png').convert('RGB').crop((0, 0, 320, 152))
after = Image.open(frames / 'after-first-glance.png').convert('RGB').crop((0, 0, 320, 152))
medium = Image.open(frames / 'during-medium-glance.png').convert('RGB').crop((0, 0, 320, 152))
after_medium = Image.open(frames / 'after-medium-glance.png').convert('RGB').crop((0, 0, 320, 152))
if sum(pixel != (0, 0, 0) for pixel in ImageChops.difference(before, during).getdata()) < 1000:
    raise SystemExit('FAIL vision glance: checkpoint did not show a changed view')
if ImageChops.difference(before, after).getbbox():
    raise SystemExit('FAIL vision glance: the original view was not restored after the first effect')
if sum(pixel != (0, 0, 0) for pixel in ImageChops.difference(before, medium).getdata()) < 1000:
    raise SystemExit('FAIL vision glance: medium checkpoint did not show a changed view')
if ImageChops.difference(before, after_medium).getbbox():
    raise SystemExit('FAIL vision glance: the original view was not restored after the medium effect')
print('PASS vision glance: real view changes before dream')
PY
echo "Evidence: $run"
