#!/bin/sh
# Run a DOS-floppy engine route and retain its local log/save evidence.
# This offline runner does not create an MP4, stream or dashboard feed.
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
route=late-ecology
case ${1:-} in
	''|-*) ;;
	*) route=$1; shift ;;
esac
seed=1
music=no
data=${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}
local_root=${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}
engine="$local_root/build-sdl-dune/scummvm"
engine_override=no

while [ "$#" -gt 0 ]; do
	case "$1" in
		--help|-h)
			echo 'Usage: scripts/replay_floppy_route.sh [full|late-ecology|ecology|endless|tas-ecology|tas-ecology-endless] [--data DIR] [--seed N] [--music] [--engine PATH]'
			echo 'Outputs logs and save files under ~/Movies/Dune/engine-runs by default.'
			echo 'No MP4, RTMP stream or dashboard telemetry is produced.'
			exit 0 ;;
		--data)
			shift
			[ -n "${1:-}" ] || { echo '--data needs a game data directory' >&2; exit 2; }
			data=$1 ;;
		--seed)
			shift
			case "${1:-}" in ''|*[!0-9]*) echo '--seed needs an integer from 0 through 65535' >&2; exit 2 ;; esac
			[ "$1" -le 65535 ] || { echo '--seed must be at most 65535' >&2; exit 2; }
			seed=$1 ;;
		--music) music=yes ;;
		--engine)
			shift
			[ -n "${1:-}" ] || { echo '--engine needs an executable path' >&2; exit 2; }
			engine=$1
			engine_override=yes ;;
		*) echo "unknown option: $1" >&2; exit 2 ;;
	esac
	shift
done

case "$route" in
	full|late-ecology|ecology|endless|tas-ecology|tas-ecology-endless) ;;
	*) echo "unsupported floppy route: $route" >&2; exit 2 ;;
esac

# The TAS ecology route is not present on GitHub main yet. Fail before launch
# rather than letting an older engine silently run a different route.
case "$route" in
	tas-ecology|tas-ecology-endless)
		if [ "$engine_override" = no ] && ! grep -Fq 'part == "tas-ecology-endless"' \
				"$repo_root/third_party/scummvm/engines/dune/speedrun.cpp"; then
			echo "route '$route' is not implemented in this checkout's engine source." >&2
			echo "GitHub main currently supports late-ecology and endless-tour; use scripts/watch_speedrun.sh for those." >&2
			echo "Pass --engine only if you have already built an engine containing the requested TAS route." >&2
			exit 2
		fi ;;
esac
[ -d "$data" ] || { echo "floppy data directory missing: $data" >&2; exit 1; }

if [ "$engine_override" = no ]; then
	build_log="$local_root/build-sdl-dune/dune-build.log"
	mkdir -p "$(dirname -- "$build_log")"
	if ! DUNE_LOCAL_BUILD_ROOT="$local_root" DUNE_DATA="$data" \
			"$script_dir/test_dune_scummvm_sdl.sh" build >"$build_log" 2>&1; then
		echo "build failed; details from $build_log:" >&2
		tail -60 "$build_log" >&2 || true
		exit 1
	fi
fi
[ -x "$engine" ] || { echo "engine executable missing: $engine" >&2; exit 1; }

engine_route=$route
[ "$route" != endless ] || engine_route=endless-tour
language_bank=1
base=${DUNE_ROUTE_OUTPUT_DIR:-$HOME/Movies/Dune/engine-runs}
mkdir -p "$base"
out=$(mktemp -d "$base/$route-seed$seed.XXXXXX")
mkdir "$out/saves"
{
	printf '[scummvm]\nsavepath=%s\ndune_floppy_start=99\ndune_language=%s\n' "$out/saves" "$language_bank"
	printf 'dune_rng_seed=%s\ndune_speedrun=%s\n' "$seed" "$engine_route"
	[ "$music" = yes ] || printf 'dune_no_music=1\n'
} > "$out/game.ini"

echo "Route: $route (engine part: $engine_route)"
echo "Run directory: $out"
echo "Game log: $out/saves/dune-ios.log"
set +e
SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software SDL_AUDIODRIVER=dummy \
	"$engine" -c "$out/game.ini" --gfx-mode=surface --no-fullscreen --path="$data" dune \
	>"$out/stdout.log" 2>&1
status=$?
set -e
echo "Engine exit status: $status"
exit "$status"
