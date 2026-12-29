#!/bin/sh

# ScummVM with the Dune engine for the iOS simulator (arm64), for playing it
# with real touches (scripts/ios_touch.py). The same steps as
# build_dune_scummvm_ios.sh, without the regression gate, the IPA and signing.
# Nothing is deleted between runs, so a second build compiles only what changed.
#
#   DUNE_LOCAL_BUILD_ROOT  build folder (default $TMPDIR/dune-scummvm-ios-sim)
#   DUNE_IOS_FRAMEWORKS    folder of ScummVM's prebuilt *.xcframework libraries
#                          (default third_party/scummvm-ios-libs/frameworks;
#                          build_dune_scummvm_ios.sh downloads them there)
#   DUNE_IOS_SIM_SDK       default iphonesimulator
#   DUNE_JOBS              default 4
#   DUNE_DEBUG=1           the engine's debug overlay

set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
repo_source_root="$repo_root/third_party/scummvm"
local_root="${DUNE_LOCAL_BUILD_ROOT:-${TMPDIR:-/tmp}/dune-scummvm-ios-sim}"
. "$script_dir/scummvm_source.sh"
mkdir -p "$local_root"
local_root=$(CDPATH= cd -- "$local_root" && pwd)
if [ ! -f "$local_root/.dune-ios-simulator-root" ]; then
	if [ -n "$(ls -A "$local_root")" ]; then
		echo "Simulator build root is not empty or marked as tool-owned: $local_root" >&2
		echo "Choose a new, empty DUNE_LOCAL_BUILD_ROOT; existing files were preserved." >&2
		exit 1
	fi
	touch "$local_root/.dune-ios-simulator-root"
fi
source_root="$local_root/scummvm"
framework_root="${DUNE_IOS_FRAMEWORKS:-$repo_root/third_party/scummvm-ios-libs/frameworks}"
work="$local_root/ios-sim"
# create_project writes paths relative to the source tree, so the project lies in it.
project_root="$source_root/build-dune-sim"
project="$work/scummvm-dune-sim.xcodeproj"
generator_derived="$work/create_project-derived-data"
module_cache="$local_root/module-cache"
sdk="${DUNE_IOS_SIM_SDK:-iphonesimulator}"
jobs="${DUNE_JOBS:-4}"

case "${DUNE_DEBUG:-0}" in
	0) definitions='$(inherited)' ;;
	1) definitions='$(inherited) DUNE_DEBUG' ;;
	*) echo "DUNE_DEBUG must be 0 or 1" >&2; exit 2 ;;
esac
[ -d "$framework_root" ] || {
	echo "No iOS libraries at $framework_root; set DUNE_IOS_FRAMEWORKS" >&2
	exit 1
}
framework_root=$(CDPATH= cd -- "$framework_root" && pwd)

mkdir -p "$work" "$module_cache" "$source_root"
touch "$module_cache/Session.modulevalidation"

if [ ! -f "$source_root/.dune-local-source-ready" ]; then
	stage_scummvm_source "$source_root"
	touch "$source_root/.dune-local-source-ready"
fi
mkdir -p "$source_root/engines/dune"
# By content; the build ID is only renewed when a file really differs, so that
# an unchanged engine compiles nothing.
changed=$(rsync -rlp --checksum --itemize-changes --exclude build_id.h \
	"$repo_source_root/engines/dune/" "$source_root/engines/dune/" | grep '^>f' || true)
if [ -n "$changed" ] || [ ! -f "$source_root/engines/dune/build_id.h" ]; then
	echo "Dune build: $(stamp_dune_build_id "$source_root/engines/dune")"
fi

# A removed patch is just as stale as a changed one: its old effects remain
# in this staged tree until the source is staged afresh.
for marker in "$source_root"/.applied-*.patch; do
	[ -f "$marker" ] || continue
	patch_name=$(basename -- "$marker")
	patch_name=${patch_name#.applied-}
	if [ ! -f "$repo_root/scripts/patches/$patch_name" ]; then
		echo "Previously applied patch is missing: $patch_name; use a fresh simulator build source directory." >&2
		exit 1
	fi
done

for patch_file in "$repo_root"/scripts/patches/*.patch; do
	[ -f "$patch_file" ] || continue
	marker="$source_root/.applied-$(basename -- "$patch_file")"
	patch_hash=$(shasum -a 256 "$patch_file" | awk '{print $1}')
	if [ -f "$marker" ]; then
		if [ "$(cat "$marker")" != "$patch_hash" ]; then
			echo "Patch changed or has an unverified legacy marker: $patch_file" >&2
			echo "Use a fresh simulator build source directory; the existing source was preserved." >&2
			exit 1
		fi
	else
		patch -d "$source_root" -p1 -N < "$patch_file"
		printf '%s\n' "$patch_hash" > "$marker"
	fi
done

# A simulator booted without its window reports a hardware keyboard that a
# phone does not have. ScummVM then cannot hide its on-screen keyboard and does
# not move the picture above it. In the simulator, answer "no keyboard".
for file in ios7_keyboard.mm ios7_video.mm; do
	path="$source_root/backends/platform/ios7/$file"
	if ! grep -q 'TARGET_OS_SIMULATOR ? nil' "$path"; then
		sed -i '' 's/GCKeyboard\.coalescedKeyboard/(TARGET_OS_SIMULATOR ? nil : GCKeyboard.coalescedKeyboard)/g' "$path"
	fi
done

# The Xcode project lists the source files: generate it again only when that
# list, a module.mk or this script changes.
signature=$( { cd "$source_root/engines/dune" && find . -type f ! -name '.*' | LC_ALL=C sort &&
	cat module.mk "$script_dir/build_dune_scummvm_ios_simulator.sh" &&
	echo "$framework_root"; } | shasum -a 256 | awk '{print $1}')
if [ ! -f "$project/project.pbxproj" ] || [ ! -f "$work/project.signature" ] ||
		[ "$(cat "$work/project.signature")" != "$signature" ]; then
	echo "Generating the Xcode project..."
	xcodebuild \
		-project "$source_root/devtools/create_project/xcode/create_project.xcodeproj" \
		-scheme create_project \
		-configuration Release \
		-sdk macosx \
		-jobs "$jobs" \
		-derivedDataPath "$generator_derived" \
		CODE_SIGNING_ALLOWED=NO \
		> "$work/create-project-build.log" 2>&1
	generator="$generator_derived/Build/Products/Release/create_project"
	[ -x "$generator" ] || { echo "create_project was not built: $generator" >&2; exit 1; }

	if [ -e "$project_root" ] || [ -L "$project_root" ]; then
		if [ ! -d "$project_root" ] || [ -L "$project_root" ] || [ ! -f "$project_root/.dune-generated-project" ]; then
			echo "Refusing to replace unmarked project directory: $project_root" >&2
			exit 1
		fi
		rm -rf "$project_root"
	fi
	mkdir -p "$project_root/frameworks" "$project"
	touch "$project_root/.dune-generated-project"
	"$generator" "$source_root" \
		--xcode \
		--ios \
		--use-xcframework \
		--disable-all-engines \
		--enable-engine=dune \
		--enable-faad \
		--enable-gif \
		--enable-mikmod \
		--enable-vpx \
		--enable-mpc \
		--enable-a52 \
		--disable-taskbar \
		--output-dir "$project_root" \
		> "$work/create-project.log" 2>&1
	for framework in "$framework_root"/*.xcframework; do
		ln -sfn "$framework" "$project_root/frameworks/$(basename -- "$framework")"
	done
	cp "$project_root/scummvm.xcodeproj/project.pbxproj" "$project/project.pbxproj"
	printf '%s\n' "$signature" > "$work/project.signature"
fi

# The project stays where the generator's relative paths expect it.
run_project="$project_root/scummvm.xcodeproj"
cp "$project/project.pbxproj" "$run_project/project.pbxproj"

build() {
	xcodebuild \
		-project "$run_project" \
		-target ScummVM-iOS \
		-configuration Release \
		-sdk "$sdk" \
		-jobs "$jobs" \
		ARCHS=arm64 \
		ONLY_ACTIVE_ARCH=NO \
		CODE_SIGNING_ALLOWED=NO \
		IPHONEOS_DEPLOYMENT_TARGET=12.0 \
		CLANG_MODULE_CACHE_PATH="$module_cache" \
		CLANG_MODULES_BUILD_SESSION_FILE="$module_cache/Session.modulevalidation" \
		CLANG_ENABLE_MODULES=NO \
		CLANG_ENABLE_EXPLICIT_MODULES=NO \
		SWIFT_ENABLE_EXPLICIT_MODULES=NO \
		GCC_PREPROCESSOR_DEFINITIONS="$definitions" \
		LIBRARY_SEARCH_PATHS="$framework_root/bz2.xcframework/ios-x86_64-arm64-simulator" \
		OTHER_LDFLAGS="-lbz2" \
		OBJROOT="$work/obj" \
		SYMROOT="$work/sym" \
		> "$work/build.log" 2>&1
}

build || {
	grep -E "error:|error :" "$work/build.log" | head -20 >&2
	echo "Simulator build failed; see $work/build.log" >&2
	exit 1
}

app="$work/sym/Release-iphonesimulator/scummvm.app"
[ -x "$app/scummvm" ] || { echo "The simulator app was not built: $app" >&2; exit 1; }

echo "Files compiled: $(grep -cE '^CompileC ' "$work/build.log" || true)"
echo "Built: $app"
