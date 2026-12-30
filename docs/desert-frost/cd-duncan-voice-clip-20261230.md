# DOS CD Duncan voice clipping

A player reported an assertion in the first voiced conversation with Duncan
on an iPhone 14 Pro. When every changed idle-animation sprite lies at or below
the mouth's clipping row, truncating the changed rectangle can put its bottom
above its top. The redraw now returns before passing that invalid rectangle to
`Rect::clip`; the existing path remains in use when the clipped area is nonempty.

## Check

The focused `below` check selects Duncan's affected idle frame from the user's
CD data, starts a voiced talk through a test setup and checks that the no-draw
path returns and the talk reaches its checkpoint. On macOS 26.5.2 arm64 with
headless SDL, the prior engine aborted in `Rect::clip` on that input; the
candidate completed it. The complete
CD mouth suite also checks other speakers, mouth frames, redraws and voice-off
behavior. Its runner now rejects a nonzero process exit even if a checkpoint
was already written; `tests/test_cd_mouth_runner.py` covers that failure mode.
Another staged COMM-room run reaches Duncan with ordinary clicks and checks
two voiced lines in order without forcing an idle frame. That particular run
also completes on the prior build, so it is a conversation control, not a
reproduction of the assertion or a full new-game replay.

The test used DOS CD `DUNE.DAT` SHA-256
`60060efa7fb0bd49447dcc7327549a554808aa0e9f11ccbc4866a30895960623` and
`DNCDPRG.EXE` SHA-256
`5f30aeb84d67cf2e053a83c09c2890f010f2e25ee877ebec58ea15c5b30cfff9`.
ScummVM upstream was `430653b98d75e86d15a293c0aa3b3dbed56b499d`. The candidate
was an incremental macOS SDL build; the iPhone report has not yet been rerun
on the device with this fix. The unrelated report that EXIT GAME at the mirror
restarts at the throne room remains open.

Run the check with the user's own CD files and an engine binary:

```sh
python3 scripts/check_cd_mouths.py /path/to/scummvm /path/to/new-output-directory --data /path/to/cd-data
python3 tests/test_cd_mouth_runner.py
```
