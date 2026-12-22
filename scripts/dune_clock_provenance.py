"""Check retained clock-observer inputs without asserting unrecorded Git history."""
import hashlib
import json


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_observer(probe, expected_hash):
    manifest = json.loads((probe.parent / 'provenance.json').read_text())
    if sha(probe) != expected_hash or sha(probe) != manifest['probe_sha256']:
        raise ValueError('observer binary differs from run or build provenance')
    # Reconstruct the scene source from the retained, read-only instrumented
    # copy. This verifies the manifest's scene hash, not the whole build or an
    # unrecorded Git revision.
    text = (probe.parent / 'scene.cpp').read_text()
    decl = ('extern const byte *clockProbeState;\nextern const uint32 *clockProbeStart;\n'
            'extern uint clockProbeMode;\n')
    namespace = 'namespace Dune {\n' + decl
    update = ('void GameScreen::update() {\n\tclockProbeState = _state.vars; '
              'clockProbeStart = &_clockStart; clockProbeMode = (uint)_mode;')
    if text.count(namespace) != 1 or text.count(update) != 1:
        raise ValueError('retained observer scene lacks expected instrumentation')
    text = text.replace(namespace, 'namespace Dune {', 1)
    text = text.replace(update, 'void GameScreen::update() {', 1)
    if hashlib.sha256(text.encode()).hexdigest() != manifest['scene_source_sha256']:
        raise ValueError('retained observer scene differs from its recorded source hash')
    return manifest
