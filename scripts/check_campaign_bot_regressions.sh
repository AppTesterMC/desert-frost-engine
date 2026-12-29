#!/bin/sh

# Campaign seeds that exposed two bot-planning regressions: an independent
# attack dispatching too many troops on floppy, and Paul travelling to an
# active raid on CD. A constructed CD control also starts a raid during the
# trip. These are assisted engine checks, not original-game or uninterrupted
# player-UI evidence. The shared classifier checks campaign completion.

set -u
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
run_base="${DUNE_RUN_ROOT:-$local_root/sdl-run}/raid-safety"
status=0
mkdir -p "$run_base"
for release in floppy cd; do
	run=$(mktemp -d "$run_base/atomic-arrival-$release.XXXXXX") || exit 1
	case "$release" in
		floppy) data="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}" ;;
		cd) data="${DUNE_DATA_CD:-$repo_root/data}" ;;
	esac
	if DUNE_RUN_ROOT="$run" DUNE_DATA="$data" \
			"$script_dir/test_dune_scummvm_sdl.sh" speedrun atomic-arrival-check 1 >"$run/runner.log" 2>&1 &&
			grep -q 'atomic-arrival-check PASS' "$run/saves/dune-ios.log"; then
		echo "PASS constructed $release atomics arrival capacity (evidence: $run)"
	else
		echo "FAIL constructed $release atomics arrival capacity (evidence: $run)"
		status=1
	fi
done
run=$(mktemp -d "$run_base/cd.XXXXXX") || exit 1
if DUNE_RUN_ROOT="$run" DUNE_DATA="${DUNE_DATA_CD:-$repo_root/data}" \
		"$script_dir/test_dune_scummvm_sdl.sh" speedrun raid-safety-check 32768 >"$run/runner.log" 2>&1 &&
		grep -q 'raid-check PASS gathering trip redirects after a real raid' "$run/saves/dune-ios.log" &&
		grep -q 'gathering place 18 became unsafe; redirecting to 4' "$run/saves/dune-ios.log"; then
	echo "PASS constructed CD gathering trip avoids an in-flight raid (evidence: $run)"
else
	echo "FAIL constructed CD gathering trip (evidence: $run)"
	status=1
fi
run=$(mktemp -d "$run_base/no-refuge.XXXXXX") || exit 1
if DUNE_RUN_ROOT="$run" DUNE_DATA="${DUNE_DATA_CD:-$repo_root/data}" \
		"$script_dir/test_dune_scummvm_sdl.sh" speedrun raid-safety-no-refuge 32768 >"$run/runner.log" 2>&1 &&
		grep -q 'raid-check PASS no safe refuge remains' "$run/saves/dune-ios.log" &&
		grep -q 'gathering place became unsafe, but no known safe landing is available' "$run/saves/dune-ios.log" &&
		grep -Eq 'Arrival: [0-9]+ Harkonnen troop\(s\) at place 18, Paul is shot' "$run/saves/dune-ios.log"; then
	echo "PASS constructed CD gathering trip reports no safe refuge (evidence: $run)"
else
	echo "FAIL constructed CD no-refuge control (evidence: $run)"
	status=1
fi
run=$(mktemp -d "$run_base/distant-refuge.XXXXXX") || exit 1
if DUNE_RUN_ROOT="$run" DUNE_DATA="${DUNE_DATA_CD:-$repo_root/data}" \
		"$script_dir/test_dune_scummvm_sdl.sh" speedrun raid-safety-distant-refuge 32768 >"$run/runner.log" 2>&1 &&
		grep -q 'raid-check PASS gathering trip reaches a distant refuge' "$run/saves/dune-ios.log" &&
		grep -q 'gathering place 18 became unsafe; redirecting to 28' "$run/saves/dune-ios.log" &&
		! grep -q 'Flight: route step limit reached' "$run/saves/dune-ios.log"; then
	echo "PASS constructed CD gathering trip travels fully to a distant refuge (evidence: $run)"
else
	echo "FAIL constructed CD distant-refuge control (evidence: $run)"
	status=1
fi
DUNE_SPEEDRUN_RELEASES=floppy "$script_dir/check_speedrun.sh" campaign 5 || status=1
DUNE_SPEEDRUN_RELEASES=cd "$script_dir/check_speedrun.sh" campaign 12 || status=1
DUNE_SPEEDRUN_RELEASES='floppy cd' "$script_dir/check_speedrun.sh" campaign 4 || status=1
DUNE_SPEEDRUN_RELEASES=floppy "$script_dir/check_speedrun.sh" campaign 10 12 || status=1
if [ "$status" = 0 ]; then
	echo "PASS campaign bot regression seeds: floppy 4, 5, 10, 12 and CD 4, 12"
else
	echo "FAIL campaign bot regression seeds: see the per-run evidence above"
fi
exit "$status"
