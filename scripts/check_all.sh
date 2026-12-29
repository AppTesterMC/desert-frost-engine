#!/bin/sh

# Runs the whole desktop check set (make verify, every check_*.sh, the other
# releases and the speedrun bot) in parallel, silent and headless.
#
# It builds the engine once, then starts every check with DUNE_SKIP_BUILD=1
# (no make, no dump tour) and a private DUNE_RUN_ROOT, so checks that used to
# share sdl-run/saves no longer collide. Each check's output goes to
# $out/<name>.log; the PASS/FAIL/VERIFY lines are printed at the end.
# Each invocation creates a new check-all.XXXXXX directory and preserves the
# results from earlier runs. SKIP lines remain visible in the final summary.
#
# Usage: scripts/check_all.sh [-j JOBS] [--no-speedrun] [--no-full] [--fail-on-skip]
#   -j JOBS        checks at a time (default: CPU count - 1)
#   --no-speedrun  skip scripts/check_speedrun.sh (the longest checks)
#   --no-full      run the speedrun bot's campaign only, not the full game
#   --fail-on-skip return a failure if an enabled check reports a SKIP
# Not included: check_dune_build.sh (the IPA preflight with its screen tour)
# and the fidelity report (scripts/dune_fidelity.py).
# check_dos_round4_fidelity.sh includes selected Python checks and reports the
# remaining standalone/original-fixture checks as skipped.

set -u

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
export DUNE_LOCAL_BUILD_ROOT="$local_root"
cpus=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 1)
case "$cpus" in ''|*[!0-9]*|0) cpus=1 ;; esac
jobs=$((cpus > 1 ? cpus - 1 : 1))
speedrun=1
full=1
fail_on_skip=0
while [ $# -gt 0 ]; do
	case "$1" in
		-j) [ $# -ge 2 ] || { echo '-j needs a positive job count' >&2; exit 2; }; jobs=$2; shift ;;
		--no-speedrun) speedrun=0 ;;
		--no-full) full=0 ;;
		--fail-on-skip) fail_on_skip=1 ;;
		*) echo "usage: $0 [-j JOBS] [--no-speedrun] [--no-full] [--fail-on-skip]" >&2; exit 2 ;;
	esac
	shift
done
case "$jobs" in ''|*[!0-9]*|0) echo '-j needs a positive job count' >&2; exit 2 ;; esac

mkdir -p "$local_root"
out=$(mktemp -d "$local_root/check-all.XXXXXX") || exit 1
# Every check gets the other releases' data folders (save_compatibility and
# other_releases read them); the user's copies are the defaults.
export DUNE_DATA_AMIGA="${DUNE_DATA_AMIGA:-$HOME/dune-amiga-data/game}"
export DUNE_DATA_SEGACD="${DUNE_DATA_SEGACD:-$HOME/dune-segacd-data}"
# Retained original saves and frames some checks start from (not tracked).
# A default is set only when every file matches its retained SHA-256;
# otherwise the variable stays unset and the check says what it needs.
fixtures="${DUNE_FIXTURE_ROOT:-$HOME/Cryogenic-local/fixtures/desert-frost}"
fixture_ok() { # sha256 file
	[ -f "$2" ] && [ "$(shasum -a 256 "$2" | cut -d ' ' -f 1)" = "$1" ]
}
if [ -z "${DUNE_COMM_REPLY_SAVE:-}" ] &&
		fixture_ok b3d79d4120fe4c3f88e21d1f75706ddb5dafcd1dcb0e06215e794757ca259585 "$fixtures/comm-reply/DUNE21S1.SAV"; then
	export DUNE_COMM_REPLY_SAVE="$fixtures/comm-reply/DUNE21S1.SAV"
fi
if [ -z "${DUNE_NINTH_DEMAND_SAVES:-}" ] &&
		fixture_ok 3cb774752ceb8e530d520edb63ceaa4518b79cf389c5b5347521c5fc7d24e126 "$fixtures/ninth-demand/DUNE21S1.SAV"; then
	export DUNE_NINTH_DEMAND_SAVES="$fixtures/ninth-demand"
fi
# The chapter-16 saves and the original's panel frames go together.
if [ -z "${DUNE_CHAPTER16_SAVES:-}${DUNE_ORIGINAL_PANEL_FRAMES:-}" ] && [ -f "$fixtures/SHA256SUMS" ] &&
		fixture_ok 79a5a27d5630b54acc961c68f9179cc6790eb1c220fe99f52e0ecb9eae13d030 "$fixtures/chapter16-saves/DUNE21S1.SAV" &&
		(cd "$fixtures" && shasum -a 256 -c SHA256SUMS >/dev/null 2>&1); then
	export DUNE_CHAPTER16_SAVES="$fixtures/chapter16-saves"
	export DUNE_ORIGINAL_PANEL_FRAMES="$fixtures/chapter16-panel-frames"
fi
start=$(date +%s)

echo "building the engine (logs in $out) ..."
if ! SDL_AUDIODRIVER=dummy DUNE_DATA="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}" \
		"$script_dir/test_dune_scummvm_sdl.sh" build > "$out/build.log" 2>&1; then
	echo "FAIL build: see $out/build.log"
	exit 1
fi

# One line per job: name, then the command. The longest first, so they start early.
list="$out/jobs.txt"
: > "$list"
if [ "$speedrun" = 1 ]; then
	[ "$full" = 1 ] && echo "speedrun-full	$script_dir/check_speedrun.sh full" >> "$list"
	echo "speedrun-campaign	$script_dir/check_speedrun.sh campaign" >> "$list"
	echo "campaign-bot-regressions	$script_dir/check_campaign_bot_regressions.sh" >> "$list"
fi
echo "verify	python3 $script_dir/dune_regress.py verify" >> "$list"
echo "other-releases	$script_dir/check_other_releases.sh" >> "$list"
for f in "$script_dir"/check_*.sh; do
	name=$(basename "$f" .sh)
	case "$name" in
		check_all|check_dune_build|check_speedrun|check_campaign_bot_regressions|check_other_releases) continue ;;
	esac
	echo "${name#check_}	$f" >> "$list"
done

echo "running $(wc -l < "$list" | tr -d ' ') checks, $jobs at a time ..."
export out repo_root
# xargs -P runs the jobs in parallel (macOS sh has no wait -n).
tr '\t\n' '\000\000' < "$list" | xargs -0 -n 2 -P "$jobs" sh -c '
	name=$1; cmd=$2; t0=$(date +%s)
	(cd "$repo_root" && DUNE_SKIP_BUILD=1 DUNE_RUN_ROOT="$out/run-$name" SDL_AUDIODRIVER=dummy \
		sh -c "$cmd") > "$out/$name.log" 2>&1
	echo "$?" > "$out/$name.exit"
	echo "  done $name ($(( $(date +%s) - t0 )) s)"
' sh

echo
echo "=== results ($(( $(date +%s) - start )) s) ==="
status=0
skipped=0
while IFS='	' read -r name cmd; do
	code=$(cat "$out/$name.exit" 2>/dev/null || echo "?")
	if [ "$code" != 0 ]; then
		echo "FAIL $name: process exited $code (see $out/$name.log)"
		status=1
	fi
	lines=$(grep -E "^(PASS|FAIL|SKIP)|VERIFY (PASSED|FAILED)" "$out/$name.log" 2>/dev/null)
	if [ -z "$lines" ]; then
		echo "?? $name: no PASS/FAIL line (exit $code, see $out/$name.log)"
		status=1
	else
		echo "$lines" | sed "s/^/[$name] /"
		echo "$lines" | grep -q -E "^FAIL|VERIFY FAILED" && status=1
		echo "$lines" | grep -q '^SKIP' && skipped=1
	fi
done < "$list"
if [ "$status" != 0 ]; then
	echo "SOME CHECKS FAILED (logs in $out)"
elif [ "$skipped" != 0 ]; then
	if [ "$fail_on_skip" = 1 ]; then
		echo "SOME CHECKS SKIPPED (logs in $out)"
		status=1
	else
		echo "CHECKS PASSED WITH SKIPS (logs in $out)"
	fi
else
	echo "ALL PASSED (logs in $out)"
fi
exit $status
