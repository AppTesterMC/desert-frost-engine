#!/bin/sh
# Reproduce the chapter-17 floppy panel transition against retained evidence.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
seed_dir="${DUNE_CHAPTER16_SAVES:?Set DUNE_CHAPTER16_SAVES to the retained chapter-16 save directory}"
original="${DUNE_ORIGINAL_PANEL_FRAMES:?Set DUNE_ORIGINAL_PANEL_FRAMES to the captured original frame directory}"
seed="$seed_dir/DUNE21S1.SAV"
expected=79a5a27d5630b54acc961c68f9179cc6790eb1c220fe99f52e0ecb9eae13d030
[ -f "$seed" ] || { echo "Missing chapter-16 Log 1: $seed" >&2; exit 1; }
actual=$(shasum -a 256 "$seed" | cut -d ' ' -f 1)
[ "$actual" = "$expected" ] || { echo 'Chapter-16 Log 1 does not match the captured seed' >&2; exit 1; }
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL panel fold: engine build failed' >&2
	exit 1
}
mkdir -p "$base"
run=$(mktemp -d "$base/panel-fold-c17-XXXXXX")
mkdir -p "$run/saves" "$run/frames"
for save in "$seed_dir"/*.SAV; do
	[ -f "$save" ] && cp "$save" "$run/saves/"
done
cp "$repo_root/tests/regression/floppy-panel-fold-c17.script" "$run/input.script"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_rng_seed=1\ndune_room_scans=1\ndune_scene_scripts=1\ndune_real_time=true\n' \
	"$run/saves" "$run/input.script" "$run/frames" > "$run/game.ini"
# The replay compares frames tens of milliseconds apart. On macOS, compile
# the preload for every architecture in the executable and require its
# main-thread policy and startup timing handshake before accepting a result.
timers=
if [ "$(uname)" = Darwin ]; then
	timers="$run/precise_timers.dylib"
	architectures=$(/usr/bin/lipo -archs "$local_root/build-sdl-dune/scummvm") || {
		echo 'FAIL panel fold: cannot determine the engine architectures' >&2
		exit 1
	}
	set --
	for architecture in $architectures; do
		case "$architecture" in
			arm64|arm64e|x86_64) set -- "$@" -arch "$architecture" ;;
			*) echo "FAIL panel fold: unsupported engine architecture $architecture" >&2; exit 1 ;;
		esac
	done
	[ "$#" -gt 0 ] || { echo 'FAIL panel fold: no engine architecture found' >&2; exit 1; }
	cc "$@" -dynamiclib -O2 -Wall -Werror -o "$timers" "$script_dir/dune_precise_timers.c"
fi
attempt=0
while :; do
	attempt=$((attempt + 1))
	if (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy SDL_RENDER_DRIVER=software \
		perl -e 'alarm 330; $t = shift; $ENV{DYLD_INSERT_LIBRARIES} = $t if $t; exec @ARGV' -- "$timers" ./scummvm -c "$run/game.ini" --gfx-mode=surfacesdl \
		--no-fullscreen --path="$data" dune:dune >"$run/stdout-$attempt.log" 2>&1); then
		if [ -n "$timers" ] && ! grep -q '^DUNE_PRECISE_TIMERS_OK main-thread max-us=' "$run/stdout-$attempt.log"; then
			echo "FAIL panel fold: precise timer preload did not confirm success (see $run/stdout-$attempt.log)" >&2
			exit 1
		fi
		break
	fi
	if [ -n "$timers" ] && grep -q '^DUNE_PRECISE_TIMERS_FAIL ' "$run/stdout-$attempt.log"; then
		grep '^DUNE_PRECISE_TIMERS_FAIL ' "$run/stdout-$attempt.log" >&2
		exit 1
	fi
	# This SDL backend sometimes fails before it has produced any frame.
	# Never repeat a run after gameplay has begun.
	if [ "$attempt" -ge 4 ] || ! grep -q 'SDL_BlitSurface failed: Parameter' "$run/stdout-$attempt.log" ||
			ls "$run/frames"/*.png >/dev/null 2>&1; then
		echo "FAIL panel fold: engine failed (see $run/stdout-$attempt.log)" >&2
		exit 1
	fi
done
python3 "$script_dir/check_floppy_panel_fold.py" "$original" "$run"
echo "Evidence: $run"
