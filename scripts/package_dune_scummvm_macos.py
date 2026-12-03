#!/usr/bin/env python3
"""Sign and archive a prepared macOS Dune app, then test the extracted download."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


def package(source, output):
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)
        app = stage / "ScummVM.app"
        subprocess.run(["ditto", source, app], check=True)
        frameworks = Path("Contents/Frameworks")
        libraries = app / frameworks
        sdl2 = libraries / "libSDL2-2.0.0.dylib"
        # sdl2-compat uses dlopen. This dependency is absent from otool -L.
        compat = sdl2.exists() and b"@loader_path/libSDL3.dylib" in sdl2.read_bytes()
        if compat:
            sdl3 = libraries / "libSDL3.0.dylib"
            alias = libraries / "libSDL3.dylib"
            if not sdl3.is_file():
                raise RuntimeError(f"SDL2 compatibility requires {sdl3.name} in the app")
            if not alias.exists():
                alias.symlink_to(sdl3.name)
            if not alias.samefile(sdl3) or sdl3.resolve().parent != libraries.resolve():
                raise RuntimeError("The SDL3 loader alias must resolve to the bundled library")

        subprocess.run(["codesign", "--force", "--deep", "--sign", "-", "--timestamp=none", app], check=True)
        archive = stage / "release.zip"
        subprocess.run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app, archive], check=True)
        extracted = stage / "extracted"
        subprocess.run(["ditto", "-x", "-k", archive, extracted], check=True)
        restored = extracted / app.name
        subprocess.run(["codesign", "--verify", "--deep", "--strict", restored], check=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("DYLD_", "SDL_", "SDL2COMPAT_"))}
        env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SDL_RENDER_DRIVER="software",
                   DYLD_PRINT_LIBRARIES="1", DYLD_FALLBACK_LIBRARY_PATH=str(stage / "no-libraries"))
        engine = restored / "Contents/MacOS/scummvm"
        smoke = subprocess.run([engine, "-c", stage / "check.ini", "--list-engines"], cwd=stage,
                               env=env, text=True, capture_output=True, timeout=30, check=True)
        if not re.search(r"^\s*dune\s+", smoke.stdout, re.MULTILINE):
            raise RuntimeError("The downloaded app did not list the Dune engine")
        if compat:
            versioned = (restored / frameworks / "libSDL3.0.dylib").resolve()
            aliases = (versioned, restored / frameworks / "libSDL3.dylib")
            if not any(line.rstrip().endswith(str(lib)) for line in smoke.stderr.splitlines() for lib in aliases):
                raise RuntimeError("The downloaded app did not load its bundled SDL3")
        os.link(archive, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="prepared Xcode app with its release frameworks and licenses")
    parser.add_argument("zip", type=Path, help="new distribution ZIP")
    args = parser.parse_args()
    package(args.app.resolve(strict=True), args.zip.absolute())
