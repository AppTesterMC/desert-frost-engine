#!/bin/sh
# Run fixture-independent round-4 gameplay checks on an already built engine.
# The standard suite discovers this script; outputs are kept under DUNE_RUN_ROOT.
# Native-save, screenshot and Unicorn-dependent checks still need their own
# explicit fixtures and are reported as skipped, not as verified.
set -u
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
local_root="${DUNE_LOCAL_BUILD_ROOT:-$HOME/Library/Caches/Cryogenic-local/dune-scummvm-native-build}"
base="${DUNE_RUN_ROOT:-$local_root/sdl-run}"
engine="$local_root/build-sdl-dune/scummvm"
floppy="${DUNE_DATA_FLOPPY:-$repo_root/data/floppy}"
cd_data="${DUNE_DATA_CD:-$repo_root/data}"
status=0
# The dummy video driver needs a software renderer when this ScummVM build
# falls back from the older "surface" graphics mode.
export SDL_RENDER_DRIVER="${SDL_RENDER_DRIVER:-software}"

if [ ! -x "$engine" ]; then
    echo "FAIL round4 fidelity: build the engine first ($engine)"
    exit 1
fi
if [ ! -f "$floppy/DUNEPRG.EXE" ]; then
    echo "FAIL round4 fidelity: set DUNE_DATA_FLOPPY to the original floppy data directory"
    exit 1
fi
if ! python3 -c 'from PIL import Image' >/dev/null 2>&1; then
    echo "FAIL round4 fidelity: Python Pillow is required"
    exit 1
fi
mkdir -p "$base" || exit 1
out=$(mktemp -d "$base/round4-fidelity.XXXXXX") || exit 1
cd_available=0
if [ -f "$cd_data/DNCDPRG.EXE" ] && [ -f "$cd_data/DUNE.DAT" ]; then
    cd_available=1
else
    echo "SKIP round4 CD checks: set DUNE_DATA_CD to the original CD data directory"
fi

for name in dos_spice_report troop_orders results_page map_place_panel; do
    set -- --engine "$engine" --game-data "$floppy" --out "$out/$name"
    [ "$cd_available" = 1 ] && set -- "$@" --cd-data "$cd_data"
    if ! python3 "$script_dir/check_$name.py" "$@"; then
        echo "FAIL round4 $name (evidence: $out/$name)"
        status=1
    fi
done

if [ -n "${DUNE_FEYD_START_SAVE:-}" ] && [ -n "${DUNE_FEYD_FINAL_SAVE:-}" ]; then
    if ! python3 "$script_dir/check_floppy_feyd_comm.py" --engine "$engine" --data "$floppy" \
            --start-save "$DUNE_FEYD_START_SAVE" --native-final-save "$DUNE_FEYD_FINAL_SAVE" --out "$out/feyd-comm"; then
        echo "FAIL round4 floppy Feyd COMM (evidence: $out/feyd-comm)"
        status=1
    fi
elif [ -n "${DUNE_FEYD_START_SAVE:-}" ] || [ -n "${DUNE_FEYD_FINAL_SAVE:-}" ]; then
    echo 'FAIL round4 floppy Feyd COMM: set both DUNE_FEYD_START_SAVE and DUNE_FEYD_FINAL_SAVE'
    status=1
else
    echo 'SKIP round4 floppy Feyd COMM: the retained original start and final saves are required'
fi

if [ -n "${DUNE_POSTCURE_SAVE:-}" ]; then
    if ! python3 "$script_dir/check_floppy_comm_variant.py" --engine "$engine" --data "$floppy" \
            --save "$DUNE_POSTCURE_SAVE" --out "$out/postcure-comm"; then
        echo "FAIL round4 floppy post-cure COMM (evidence: $out/postcure-comm)"
        status=1
    fi
else
    echo 'SKIP round4 floppy post-cure COMM: set DUNE_POSTCURE_SAVE to the retained staged save'
fi

for release in floppy cd; do
    if [ "$release" = cd ]; then
        [ "$cd_available" = 1 ] || continue
        data="$cd_data"
    else
        data="$floppy"
    fi
    for mode in normal recorded-input; do
        set -- --engine "$engine" --data "$data" --out "$out/worm-$release-$mode"
        [ "$mode" = recorded-input ] && set -- "$@" --recorded-input
        if ! python3 "$script_dir/check_dos_worm_flight.py" "$@"; then
            echo "FAIL round4 worm $release $mode (evidence: $out/worm-$release-$mode)"
            status=1
        fi
    done
done

echo 'SKIP other round4 checks: run remaining standalone checks separately, including original-save, screenshot and Unicorn cases'
if [ "$status" = 0 ]; then
    echo "PASS selected round4 fidelity checks (evidence: $out)"
else
    echo "FAIL selected round4 fidelity checks (evidence: $out)"
fi
exit "$status"
