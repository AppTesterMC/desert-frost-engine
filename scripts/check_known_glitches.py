#!/usr/bin/env python3
"""Glitches of the originals, played on both DOS releases.

The cases follow a player's guide to the floppy release and the rules read in
both programs (FINDINGS.md "Known glitches of the originals"):

spice   the shipment repeated by a message seen again: on the floppy the same
        1000 kg leaves twice and the stock goes past zero; on the CD once.
        After Duncan's last line nothing leaves again on either.
stock   what a stock that large does: the harvest and the day's sums wrap in
        16 bits, Duncan reports it, he ships from it.
duke    the Duke in the normal order (gone from phase 0x38 on) and after a
        visit to the smugglers before that (floppy: he stays; CD: no village
        to find).
gurney  Gurney's STAY HERE where Fremen train, from several phases; from 0x5c
        Chani is lost; on the CD alone the story also moves on when the
        training starts after he was left there.
chani   dune_fix_lost_chani, from a played epidemic and Gurney's STAY HERE:
        off, she is lost as in the original; on, she is listed, STAY HERE
        leaves her where Paul is, and the story goes on over her prison to
        0x68; a save made in the lost state is loaded with the option on; and
        in the usual order of the story the option changes nothing.

Usage: check_known_glitches.py ENGINE OUTPUT_DIR [spice|stock|duke|gurney|chani...]
"""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dune_r5_harness as harness

RELEASES = ('floppy', 'cd')
GROUPS = ('spice', 'stock', 'duke', 'gurney', 'chani')
BASE = ['dune_floppy_start=99', 'dune_intro_start=99', 'dune_skip_cd_story=1']
SETUP_ONLY = ['wait 2000', 'quit']
failures = 0


def play(engine, out, release, name, setup, script=SETUP_ONLY, extra=()):
    case = out / ('%s-%s' % (name, release))
    log, _ = harness.run(engine, case, release, script,
                         BASE + ['dune_story_setup=%s' % setup] + list(extra))
    shutil.rmtree(case, ignore_errors=True)
    return log


def report(name, release, problems, summary):
    global failures
    failures += bool(problems)
    print('%s %s %s: %s' % ('FAIL' if problems else 'PASS', name, release,
                            '; '.join(problems) if problems else summary), flush=True)


def line_with(log, *parts):
    return any(all(part in line for part in parts) for line in log.splitlines())


def expect(log, problems, *parts):
    if not line_with(log, *parts):
        problems.append('no line with %s' % ' + '.join('"%s"' % p for p in parts))


def spice(engine, out):
    enter = ['wait 3000', 'click left 275 189', 'wait 3000', 'click left 275 164', 'wait 16000']
    real = ['dune_real_time=true', 'dune_room_scans=1', 'dune_scene_scripts=1']
    for release in RELEASES:
        # STOP TALKING is the third row of Duncan's menu on the floppy and the
        # fourth on the CD. Then "Messages already seen", its one sender, and
        # a click in the view.
        stop = 'click left 160 %d' % (180 if release == 'floppy' else 188)
        script = enter + [stop, 'wait 2000', 'click left 160 180', 'wait 3000', 'click left 160 163',
                          'wait 5000', 'click left 20 20', 'wait 20000', 'quit']
        log = play(engine, out, release, 'spice-again', 'glitch-spice', script, real)
        shipped = log.count('Shipments: shipped 1000 kg')
        wanted = 2 if release == 'floppy' else 1
        problems = []
        if shipped != wanted:
            problems.append('%d shipment(s), expected %d' % (shipped, wanted))
        expect(log, problems, 'COMM: viewed, person 11')
        if release == 'floppy':
            expect(log, problems, 'the stock wraps to 65486 as in the original')
            if log.count('Shipment: the receiver folded') != 2:
                problems.append('the second journey did not run')
        report('spice-again', release, problems,
               'shipped twice, stock 50 -> 65486' if release == 'floppy' else 'shipped once')

        # The normal order: TALK TO ME, Duncan's two lines (the second closes
        # the business), then the Emperor's answer on the screen.
        script = enter + ['click left 160 163', 'wait 3000', 'click left 20 20', 'wait 3000',
                          'click left 20 20', 'wait 3000', 'click left 160 171', 'wait 3000',
                          'click left 160 163', 'wait 5000', 'click left 20 20', 'wait 12000', 'quit']
        log = play(engine, out, release, 'spice-closed', 'glitch-spice', script, real)
        shipped = log.count('Shipments: shipped 1000 kg')
        problems = [] if shipped == 1 else ['%d shipment(s), expected 1' % shipped]
        expect(log, problems, 'condition 156', 'action 15')
        expect(log, problems, 'COMM: message from person 11, variant 9')
        report('spice-closed', release, problems, 'one shipment, the answer read')


def stock(engine, out):
    for release in RELEASES:
        log = play(engine, out, release, 'stock', 'glitch-stock')
        problems = []
        expect(log, problems, 'the first harvest: stock 0,')
        expect(log, problems, "the day after the stock went past zero", "today's production 0,")
        expect(log, problems, 'Duncan offers: We can send him what he asked for')
        expect(log, problems, 'after the shipment: stock 6')
        if release == 'floppy':
            expect(log, problems, 'Our stocks of spice are currently 65', '0 kgs')
        report('stock', release, problems, 'harvest and day wrap, report and shipment from 65000 batches')


def duke(engine, out):
    for release in RELEASES:
        log = play(engine, out, release, 'duke-talk', 'glitch-duke')
        problems = []
        expect(log, problems, 'the throne room: phase 0x38', "Leto's record 0a 20 80 ff", 'people: 1, ds:12 0x2')
        expect(log, problems, "after the Duke's death: phase 0x4c", "Leto's record 0a 20 80 ff", 'people:, ds:12 0')
        report('duke-talk', release, problems, "Duncan's line brings 0x38 and the Duke leaves")

        log = play(engine, out, release, 'duke-smugglers', 'glitch-duke', extra=['dune_glitch_order=smugglers'])
        problems = []
        if release == 'floppy':
            expect(log, problems, 'findable from phase 0x28, at phase 0x30 findable')
            expect(log, problems, 'after the smuggler', 'phase 0x3c', "Leto's record 0a 20 80 01")
            expect(log, problems, "after the Duke's death: phase 0x4c", "Leto's record 0a 20 80 01",
                   'people: 0, ds:12 0x1')
            after = log.split("after the Duke's death: phase 0x4c")[-1]
            expect(after, problems, '0 says:')
            summary = 'smugglers before 0x38: the Duke stays and talks after his death'
        else:
            expect(log, problems, 'findable from phase 0x38, at phase 0x30 not findable')
            if 'after the smuggler' in log:
                problems.append('a smugglers\' village was reached before 0x38')
            summary = 'no village to find before the Duke has left'
        report('duke-smugglers', release, problems, summary)


# Phase at Gurney's STAY HERE -> phase it brings.
GURNEY = ((0x2c, 0x30), (0x30, 0x34), (0x34, 0x38), (0x40, 0x44), (0x44, 0x48), (0x54, 0x58),
          (0x58, 0x5c), (0x5c, 0x60), (0x64, 0x68), (0x68, 0x6c))


def gurney(engine, out):
    for release in RELEASES:
        for before, after in GURNEY:
            name = 'gurney-%#x' % before
            log = play(engine, out, release, name, 'glitch-gurney', extra=['dune_glitch_phase=%#x' % before])
            problems = []
            expect(log, problems, "after Gurney's STAY HERE: phase %#x," % after)
            summary = 'phase %#x -> %#x' % (before, after)
            if after == 0x38:
                expect(log, problems, "after Gurney's STAY HERE", "Leto's record 0a 20 80 ff")
            if after == 0x48:
                expect(log, problems, 'script 0x1313')
            if after == 0x60:
                expect(log, problems, "after Gurney's STAY HERE", "Chani's 02 30 80 02, with Paul 0x80")
                expect(log, problems, 'four days later: phase 0x60', 'people: 0 1, ds:12 0x3')
                expect(log, problems, "after Chani's STAY HERE: phase 0x60", "Chani's 02 30 80 02, with Paul 0,")
                expect(log, problems, "I don't remember where we left her")
                summary += ', Chani is lost'
            report(name, release, problems, summary)

        log = play(engine, out, release, 'training', 'glitch-training')
        wanted = 0x30 if release == 'cd' else 0x2e
        problems = []
        expect(log, problems, "after Gurney's STAY HERE: phase 0x2e")
        expect(log, problems, 'a period after the troop started to train: phase %#x,' % wanted)
        report('training', release, problems,
               'the period brings 0x30' if release == 'cd' else 'the floppy waits for his line')


def state(log, when):
    """The last setup state line of that name, or an empty string."""
    found = [line for line in log.splitlines() if 'Story setup: %s: phase' % when in line]
    return found[-1] if found else ''


def expect_state(log, problems, when, *parts):
    line = state(log, when)
    if not all(part in line for part in parts):
        problems.append('%s: no %s (%s)' % (when, ' + '.join(parts), line.split('%s: ' % when)[-1] if line else 'no line'))


def people(log, when):
    line = state(log, when)
    return line.split('people:')[-1].split(', ds:12')[0].split() if line else []


def rest_of_story(log, problems):
    """From the palace at 0x60 with the fix: she is there, and can be freed."""
    if '7' not in people(log, 'back at the palace'):
        problems.append('Chani is not listed at the palace')
    expect_state(log, problems, 'after Chani\'s STAY HERE', 'phase 0x60', "Chani's 0a 20 80 01", 'with Paul 0,')
    if '7' not in people(log, "after Chani's STAY HERE"):
        problems.append('STAY HERE did not leave her where Paul is')
    expect_state(log, problems, "after Chani's COME WITH ME", 'with Paul 0x80')
    expect(log, problems, 'Option: dune_fix_lost_chani: Chani leaves Paul for her prison')
    expect_state(log, problems, "after the cured troop's contact", 'phase 0x64', "Chani's 03 ", 'with Paul 0,')
    if '7' in people(log, "after the cured troop's contact"):
        problems.append('she is still with Paul after phase 0x64')
    if '7' not in people(log, "Chani's prison"):
        problems.append('she is not in her prison')
    expect_state(log, problems, 'after her line', 'phase 0x68')
    expect_state(log, problems, 'after her COME WITH ME', 'phase 0x68', 'with Paul 0x80')


def chani(engine, out):
    fix = ['dune_fix_lost_chani=true']
    for release in RELEASES:
        case = out / ('chani-off-%s' % release)
        log, _ = harness.run(engine, case, release, SETUP_ONLY, BASE + ['dune_story_setup=glitch-chani'])
        lost = out / ('chani-save-%s' % release)
        shutil.rmtree(lost, ignore_errors=True)
        shutil.copytree(case / 'saves', lost)
        shutil.rmtree(case, ignore_errors=True)
        problems = []
        expect_state(log, problems, 'Chani with Paul after her cure', 'phase 0x5d', 'with Paul 0x80')
        expect_state(log, problems, 'the palace at 0x60', 'phase 0x60', "Chani's 02 30 80 02", 'with Paul 0x80')
        if '7' in people(log, 'the palace at 0x60'):
            problems.append('Chani is listed')
        expect(log, problems, "I don't remember where we left her")
        expect_state(log, problems, "after Chani's STAY HERE", "Chani's 02 30 80 02", 'with Paul 0,')
        report('chani-off', release, problems, 'she is lost, as in the original')

        log = play(engine, out, release, 'chani-on', 'glitch-chani', extra=fix)
        problems = []
        expect_state(log, problems, 'the palace at 0x60', 'phase 0x60', 'with Paul 0x80')
        rest_of_story(log, problems)
        report('chani-on', release, problems, 'listed, stays and comes, held at 0x64, freed at 0x68')

        case = out / ('chani-load-%s' % release)
        log, _ = harness.run(engine, case, release, SETUP_ONLY,
                             BASE + ['dune_story_setup=glitch-chani-load'] + fix, saves=lost)
        shutil.rmtree(case, ignore_errors=True)
        shutil.rmtree(lost, ignore_errors=True)
        problems = []
        expect_state(log, problems, 'loaded', 'phase 0x60', "Chani's 02 30 80 02", 'with Paul 0x80')
        rest_of_story(log, problems)
        report('chani-load', release, problems, 'the lost save plays on to 0x68')

        # The usual order: she does not travel when she is taken.
        def story(log):
            return [line.split('] ', 1)[-1] for line in log.splitlines()
                    if any(tag in line for tag in ('Story setup:', 'Story:', 'World:', 'says:'))]

        script = (Path(__file__).resolve().parent.parent / 'tests/regression/epidemic.script').read_text().splitlines()
        settings = ['dune_rng_seed=7', 'dune_no_raids=1']  # as check_epidemic.sh
        off = story(play(engine, out, release, 'usual-off', 'epidemic', script, settings))
        on = story(play(engine, out, release, 'usual-on', 'epidemic', script, settings + fix))
        problems = []
        if not any('phase 0x64' in line for line in off):
            problems.append('the usual order did not reach 0x64')
        if off != on:
            problems.append('the logs differ: %s' % next((b for a, b in zip(off, on) if a != b), 'in length'))
        report('chani-usual', release, problems, '%d story lines, the same with the option' % len(off))


def main():
    if len(sys.argv) < 3 or any(a not in GROUPS for a in sys.argv[3:]):
        raise SystemExit(__doc__)
    engine, out = Path(sys.argv[1]), Path(sys.argv[2])
    for group in sys.argv[3:] or GROUPS:
        {'spice': spice, 'stock': stock, 'duke': duke, 'gurney': gurney, 'chani': chani}[group](engine, out)
    print('%d failed' % failures)
    raise SystemExit(1 if failures else 0)


main()
