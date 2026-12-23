#!/bin/sh
# Captured native words: 2x triggers Thufir, 1.5x does not. The inverted
# low-bit variants are constructed engine controls, not native observations.
set -eu
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
seed="${DUNE_COMM_REPLY_SAVE:?Set DUNE_COMM_REPLY_SAVE to the original post-shipment save}"
mode="${1:-double}"
case "$mode" in
	double) expected=b3d79d4120fe4c3f88e21d1f75706ddb5dafcd1dcb0e06215e794757ca259585; condition=426; rng=23480; rng_hex=0x5bb8; expect_line=1 ;;
	double-inverted) expected=b3d79d4120fe4c3f88e21d1f75706ddb5dafcd1dcb0e06215e794757ca259585; condition=426; rng=23481; rng_hex=0x5bb9; expect_line=0 ;;
	half) expected=7b8aaeccd8a6412543f5bf56ec107172532dbed9af4a7518147ecda35f84ed42; condition=427; rng=60389; rng_hex=0xebe5; expect_line=0 ;;
	half-inverted) expected=7b8aaeccd8a6412543f5bf56ec107172532dbed9af4a7518147ecda35f84ed42; condition=427; rng=60388; rng_hex=0xebe4; expect_line=1 ;;
	*) echo 'usage: check_floppy_comm_reply_scan.sh [double|half|double-inverted|half-inverted]' >&2; exit 2 ;;
esac
[ -f "$seed" ] || { echo "Missing post-shipment save: $seed" >&2; exit 1; }
actual=$(shasum -a 256 "$seed" | cut -d ' ' -f 1)
[ "$actual" = "$expected" ] || { echo 'Post-shipment save does not match the retained original control' >&2; exit 1; }
SDL_AUDIODRIVER=dummy DUNE_DATA="$data" "$script_dir/test_dune_scummvm_sdl.sh" build >/dev/null 2>&1 || {
	echo 'FAIL COMM reply scan: build failed' >&2; exit 1;
}
mkdir -p "$base"
run=$(mktemp -d "$base/comm-reply-scan-XXXXXX")
mkdir -p "$run/saves" "$run/frames"
cp "$seed" "$run/saves/DUNE21S1.SAV"
printf '[scummvm]\nsavepath=%s\ndune_input=%s\ndune_checkpoint_dir=%s\ndune_floppy_start=99\ndune_intro_start=99\ndune_no_music=1\ndune_language=1\ndune_rng_seed=1\ndune_real_time=true\ndune_room_scans=1\ndune_scene_scripts=1\ndune_test_comm_scan_rng=%s\n' \
	"$run/saves" "$repo_root/tests/regression/floppy-comm-overpayment-reply.script" "$run/frames" "$rng" > "$run/game.ini"
if ! (cd "$local_root/build-sdl-dune" && SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
	perl -e 'alarm 120; exec @ARGV' -- ./scummvm -c "$run/game.ini" --gfx-mode=surface \
	--no-fullscreen --path="$data" dune >"$run/stdout.log" 2>&1); then
	echo "FAIL COMM reply scan: engine failed (see $run/stdout.log)" >&2; exit 1
fi
log="$run/saves/dune-ios.log"
if awk -v expect_line="$expect_line" -v condition="$condition" -v rng_hex="$rng_hex" '
 index($0, "condition " condition ",") {reply=1}
 /Talk command:.*Viewed/ {viewed=1; if (!reply) bad=1}
 index($0, "Harness: COMM scan random word " rng_hex " context 6 sender 11 flag 0") {matched=1; if (!viewed) bad=1}
 matched && /Room: character .* speaks on entry/ {speaker=1; if (!expect_line || $0 !~ /character 2 speaks/) bad=1}
 /Dialogue: entry 1088, condition 143, sentence 180, action 0,/ {line=1; if (!matched || !speaker) bad=1}
 /checkpoint closed/ {closed=1; if (!viewed || (expect_line && (!speaker || !line)) || (!expect_line && (speaker || line))) bad=1}
 END {exit !(reply && viewed && matched && closed && !bad)}
' "$log"; then
	echo "PASS COMM reply scan: $mode control (evidence: $run)"
else
	echo "FAIL COMM reply scan: $mode did not match original post-reply behavior (see $log)" >&2; exit 1
fi
