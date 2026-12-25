#!/usr/bin/env python3
"""Check who the DOS engine (floppy and CD) lists in a room against the original.

Each case loads a hash-checked floppy save supplied by the user and walks
there with ordinary clicks in the fast-capture harness. The saves were
written by the original executable; the fortress save's setup was
engine-assisted (see FINDINGS), and the captain and chiefs cases first stage
troops in a copy of it, so those are constructed states. The expected rows
were read from the original executable replayed from the same save (see
FINDINGS "Floppy room people: chiefs, forts and the captain"); a case whose
expectation rests on the original's code alone, or on its people builder run
by itself (check_floppy_room_people_original.py), says so in its comment.
The cd-* cases (DOS CD, tests/regression/cd-room-people-*.script) run the
CD engine on constructed CD saves: the engine's own CD start-of-game save
(--cd-start, a DUNE37S1.SAV the CD engine wrote at a game's start), with the
bytes below ds:1158 from the floppy save of the case (the same variables on
both programs, World::ds) and the case's patch on top (cd_save). These states
are constructed, not made by the original. The CD's walks skip its story
(dune_skip_cd_story). check_floppy_room_people_original.py --release cd runs
the original CD routines on the same states.

This does not establish real-time pacing or whole-campaign parity.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

import dune_save_patch

FORT = 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447'
# Data segments: the floppy's is 4718 bytes, the CD's 4705. Below ds:1158 the
# two programs keep the same variables at the same offsets (World::ds maps
# the floppy's from 0x1158 on), so a CD state takes that part from a floppy
# save and the rest from the CD save the engine wrote at a game's start.
FLOPPY_SEGMENT, CD_SEGMENT, CD_SHARED = 4718, 4705, 0x1158


def cd_save(cd_start, floppy_packed, patch, cd_patch=()):
    """A CD save, packed, built from the engine's CD start save (cd_start: its bytes) and a floppy save.

    This is a constructed state, not one the original made: the CD start save
    gives the header, the game's time and the bytes from ds:1158 on; the
    floppy save gives the bytes below ds:1158 (the fortress, its troops and
    its companions); the patch is then applied on top (floppy offsets, which
    are the CD's below ds:1158). cd_patch writes above that, at CD offsets.
    """
    body = bytearray(dune_save_patch.unpack(cd_start))
    base = len(body) - CD_SEGMENT
    floppy = dune_save_patch.unpack(floppy_packed)
    floppy_base = len(floppy) - FLOPPY_SEGMENT
    body[base:base + CD_SHARED] = floppy[floppy_base:floppy_base + CD_SHARED]
    for offset, values in patch:
        if offset + len(values) > CD_SHARED:
            raise ValueError('a CD patch above ds:1158 needs the CD offsets')
        body[base + offset:base + offset + len(values)] = bytes(values)
    for offset, values in cd_patch:
        body[base + offset:base + offset + len(values)] = bytes(values)
    return dune_save_patch.pack(bytes(body), cd_start)

# ds offset, bytes: troop 30 -> next troop 31; troop 31 at place 3 (record
# ds:0154); Jessica's and Chani's records stand with Paul.
CAPTAIN_PATCH = ((0xbba, (0x1f,)), (0xbd5, (0x00,)), (0xbd8, (0x54, 0x01)),
                 (0xfe8, (0x01, 0x2b, 0x80, 0x04)), (0x1048, (0x01, 0x2b, 0x80, 0x04)))
CAPTAIN_SHA256 = '18262f27eb002d3be63fe1f4176fef7fda5a139fac40fe6f2111c2fbb291ba39'
# Hired troops 14, 17, 3 (the prospectors), 16, 12 and 9 unlinked from their
# places and linked into the fortress chain after troops 2, 1 and 15: each
# record's next troop, slot and place word (ds:0154).
EIGHT_CHIEFS_PATCH = ((0x371, (0x00,)), (0x3e1, (0x00,)), (0x419, (0x00,)), (0x649, (0x00,)),
                      (0x8e1, (0x10, 0x06, 0x11, 0x54, 0x01)), (0x983, (0x1e, 0x09, 0x00, 0x54, 0x01)),
                      (0x9d4, (0x09, 0x08, 0x04, 0x54, 0x01)), (0xa0b, (0x04, 0x04, 0x54, 0x01)), (0xa25, (0x0e,)),
                      (0xa40, (0x0c, 0x07, 0x04, 0x54, 0x01)), (0xa5b, (0x03, 0x05, 0x04, 0x54, 0x01)), (0xbbb, (0x0a,)))
# The prospectors' troop 3 at the fortress's own position: from anywhere else
# his orders have the menu of a troop out of reach, whose NO MORE ORDERS stays
# on the map (CD 780a, 8770).
FORT_CHIEF_PATCH = ((0x8e6, (0x38, 0x3e, 0xd0, 0xff)),)
# The same with troop 26 as the ninth hired troop of room 2.
NINE_CHIEFS_PATCH = ((0x371, (0x00,)), (0x3e1, (0x00,)), (0x419, (0x00,)), (0x649, (0x00,)), (0x895, (0x00,)),
                     (0x8e1, (0x10, 0x06, 0x11, 0x54, 0x01)), (0x983, (0x1a, 0x09, 0x00, 0x54, 0x01)),
                     (0x9d4, (0x09, 0x08, 0x04, 0x54, 0x01)), (0xa0b, (0x04, 0x04, 0x54, 0x01)), (0xa25, (0x0e,)),
                     (0xa40, (0x0c, 0x07, 0x04, 0x54, 0x01)), (0xa5b, (0x03, 0x05, 0x04, 0x54, 0x01)),
                     (0xb4e, (0x1e, 0x0a, 0x04, 0x54, 0x01)), (0xbbb, (0x0b,)))
# Troop 26 on its way to the fortress and due in the next period: unlinked
# from place 69, its march bit set, its destination place 3 and its position
# that place's. With EIGHT_CHIEFS_PATCH it arrives as the ninth hired troop.
ARRIVAL_PATCH = ((0x895, (0x00,)), (0xb50, (0x44, 0x54, 0x01, 0x38, 0x3e, 0xd0, 0xff)))
ARRIVAL_SHA256 = '8bb3e235b6d5e69c5b2b360909908bfdaa7654ac4cfc16de43ec52d0ab9e0ad1'
# A battle flag (ds:2b) with no attacker: the next period ends the battle.
BATTLE_PATCH = ((0x2b, (0x01,)),)
# Paul in room 3 (ds:4 and ds:0b) instead of the front.
ROOM_3_PATCH = ((0x04, (0x03,)), (0x0b, (0x03,)))
# The fortress as a sietch: Paul's place type (ds:05, ds:08) and the record's
# (ds:015c) 3, no longer held (ds:015e).
SIETCH_PATCH = ((0x05, (0x03,)), (0x08, (0x03,)), (0x15c, (0x03,)), (0x15e, (0x10,)))
# A battle that goes on: the fortress's status (ds:015e, 0x18) with bit 1, and
# troop 31 (Harkonnen) linked after troop 30 as its attacker.
ATTACK_PATCH = ((0x15e, (0x1a,)), (0xbba, (0x1f,)), (0xbd7, (0x04, 0x54, 0x01)), (0xbee, (0xff,)))
# The same with Paul in it (ds:2b).
BATTLE_ON_PATCH = BATTLE_PATCH + ATTACK_PATCH
BATTLE_ARRIVAL_SHA256 = 'bccb1278483af51d947f28cd0908ed8b4b6285e82a6142dbdb8412e26e974dea'
# The sietch one period before a raid: the clock at day 40 period 3, the
# rolling word ds:0 with bit 15, no skip left by an attack period (ds:11c9).
RAID_PATCH = SIETCH_PATCH + ((0x00, (0x00, 0x80)), (0x02, (0x83, 0x02)), (0x11c9, (0x00,)))
# The held fortress's record (ds:0154), byte 0x0b: the day it fell, set so that
# its two days run out at the next day's first period and it turns sietch.
FORT_TURNS_PATCH = ((0x15f, (39,)),)
# The fortress's chain (troops 2, 1, 15, 30) with the held troop 2 moved to
# its end: head ds:015d, and the next-troop bytes of troops 30 and 2.
HELD_LAST_PATCH = ((0x15d, (1,)), (0xbba, (2,)), (0x8c6, (0,)))
# In that battle: troop 31 hard to hurt (+0x15 morale, +0x17, +0x1a men),
# troops 1 and 15 fighting (occupation 6); troop 15 has one man.
FIGHT_PATCH = EIGHT_CHIEFS_PATCH + BATTLE_ON_PATCH + (
    (0xbeb, (0x7f,)), (0xbee, (0xc8,)), (0xbe9, (0x64,)),
    (0x8ad, (0x06,)), (0x8c4, (0xfa,)), (0x8c1, (0x50,)),
    (0xa27, (0x06,)), (0xa3e, (0x01,)), (0xa3b, (0x00,)))
# A WORK FOR ME that is refused: ds:0a without the met-Stilgar bit 0x10, no
# charisma (ds:29), troop 30's motivation 0 and six Harkonnen troops at 255.
REFUSAL_PATCH = ((0x0a, (0x69,)), (0x29, (0,)), (0xbce, (0,)), (0xb82, (255,)), (0xb9d, (255,)),
                 (0xbb8, (255,)), (0xbee, (255,)), (0xc09, (255,)), (0xc24, (255,)))
# The held fortress turns sietch in the next period: the clock (word ds:2) on
# the last period of day 38 and place 3's byte 0x0b, the day until which it
# is held, set to day 39.
CONVERSION_PATCH = ((0x02, (0x6f,)), (0x15f, (0x27,)))
CAPTAIN_ROWS = (
    'Room 3 of place 3 (type 0x2b',
    'Room rows: [SEE DUNE MAP] [Harkonnen Captain] [Fremen] [Fremen Chief] [  Others...]',
    'Room: character 12 speaks on entry',
    'Come closer, you miserable rat',
    'Talk command: STOP TALKING',
)

CASES = {
    # Chapter-16 Log 1: the hired prospector troop stands at Carthag-Timin.
    'prospector': {
        'script': 'floppy-room-commands-prospector.script',
        'sha256': '79a5a27d5630b54acc961c68f9179cc6790eb1c220fe99f52e0ecb9eae13d030',
        'expected': (
            'Travel: to place 11',
            'Room rows: [SEE DUNE MAP] [Prospector Chief] [STILGAR, Fremen leader] [HARAH]',
            'command Prospector Chief',
            'We are the spice prospecters.',
        ),
        'summary': 'the prospectors\' chief is listed as Prospector Chief',
    },
    # Original save made at the front of the held Arrakeen-Timin fortress.
    'held-fort': {
        'script': 'floppy-room-commands-held-fort.script',
        'sha256': FORT,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [2nd Fremen Chief]',
            'command Fremen Chief',
            "We've won the battle, Muad'Dib.",
            'Room 3 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Fremen] [Fremen Chief]',
            'command Fremen',
            "We've been compelled to work for the Harkonnens",
            'command Fremen Chief',
            'These Harkonnens... they caught us.',
        ),
        'summary': 'the chiefs wait in room 2, the freed slaves and the held troop in room 3',
    },
    'held-fort-rally': {
        'script': 'floppy-room-commands-held-fort-rally.script',
        'sha256': 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447',
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'command Fremen',
            "We've been compelled to work for the Harkonnens",
            'Talk command: " RALLY ME "',
            'These Harkonnens have despised us',
            'Troops: troop 30 rallied',
            'Tap: conversation page',
            'Me and my men are so grateful to you for having freed us.',
            'Talk command: STOP TALKING',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [2nd Fremen Chief]',
        ),
        'summary': 'the freed slaves rally, go on with their topic and stand as the second chief',
    },
    # The same save with a beaten Harkonnen troop staged in the fortress: a
    # constructed state, replayed in the original with the same patch.
    'captain': {
        'script': 'floppy-room-commands-captain.script',
        'sha256': 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447',
        'patch': CAPTAIN_PATCH,
        'patched_sha256': CAPTAIN_SHA256,
        'expected': CAPTAIN_ROWS + (
            'command   Others...',
            'Room rows: [JESSICA] [CHANI] [  Others...]',
            'command JESSICA',
            'Talk command: " OVERPOWER THE PRISONER "',
            'Story: OVERPOWER THE PRISONER, ds:ed 0x1d',
            "I can't overpower him alone. I need help.",
            'command CHANI',
            'This Harkonnen is really mad.',
            'Talk command: " OVERPOWER THE PRISONER "',
            'Story: OVERPOWER THE PRISONER, ds:ed 0xf4',
            'We were enough to handcuff him',
            'command Harkonnen Captain',
            # Place 2 is Arrakeen-Tabr, the fort whose two names his sentence
            # reads; the log keeps only the sentence's first 60 characters.
            'Story: the Harkonnen captain (troop 31) knows of place 2',
            'Aaarrg!',
            # The original's name word 9 right after the captain is staged
            # (ds:120a = 0xd4); a clock tick during the talk restages it.
            'There is a fortress not very far westwards, called Arrakeen-',
            'There are 3 troops there.',
            "It's a heavily defended fortress.",
        ),
        # Row 2 of each companion's menu must be the threat, never her own verb.
        'unexpected': ('Talk command: " STAY HERE "', 'Talk command: " COME WITH ME "'),
        'summary': 'each companion threatens the captain once; two overpower him and he tells of the fort',
    },
    # The same fortress save. Each chief's verb opens the orders of his own
    # troop: the slot of the chief spoken to (floppy CS:67b1 -> 7685 reads
    # ds:42b4[ds:42c8]). The original was not replayed for this.
    'held-fort-orders': {
        'script': 'floppy-room-commands-held-fort-orders.script',
        'sha256': 'a3eb4360cac26da739cf58dab3ee7925dbb6e464ed7559089035fca9f5da7447',
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'command Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 1\n',
            'command 2nd Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 15\n',
        ),
        # Troop 2 is the held troop of room 3. (The line's end is part of each
        # expectation, so that troop 1 does not match troop 15.)
        'unexpected': ('Troops: orders for troop 2\n',),
        'summary': 'each chief of room 2 gives orders to his own troop',
    },
    # The save of the retained original capture smugglers/duncan-argue (a
    # patched original save: Duncan moved to the palace COMM room). In that
    # capture the room is on its first page after Duncan's talk, opened from
    # the second (ds:2599 0x10 -> 0). That the page stays after a talk with a
    # companion who still follows was replayed in the staged fortress (the
    # captain case); for Chani in this save it rests on the code (CS:a278).
    'page': {
        'script': 'floppy-room-commands-page.script',
        'sha256': '68c3df04e813a9764c09b2bf8fe8c269fb715f45f4fdd060793e246ba25f38f7',
        'expected': (
            'Room rows: [SEE DUNE MAP] [VIEW NEW MESSAGES greyed] [Messages already seen] [Thufir HAWAT] [  Others...]',
            'command   Others...',
            'Room rows: [Duncan IDAHO] [STILGAR, Fremen leader] [CHANI] [  Others...]',
            'command CHANI',
            'Talk command: STOP TALKING',
            'command Duncan IDAHO',
            'Talk command: STOP TALKING',
            'Room rows: [SEE DUNE MAP] [VIEW NEW MESSAGES greyed] [Messages already seen] [Thufir HAWAT] [  Others...]',
            'command SEE DUNE MAP',
        ),
        'summary': "the second page of rows returns after a companion's talk, the first after a talk with someone in the room",
    },
    # The same save: a period ends and the palace plan opens and closes while
    # the second page of rows shows. Neither draws the room's records again
    # in the original (floppy CS:1ed3-1f12; the plan is a menu over the rows),
    # so the page stays. The game itself was not run for this.
    'page-period': {
        'script': 'floppy-room-commands-page-period.script',
        'sha256': '68c3df04e813a9764c09b2bf8fe8c269fb715f45f4fdd060793e246ba25f38f7',
        'expected': (
            'command   Others...',
            'Harness: 1 periods pass',
            'command Duncan IDAHO',
            'Talk command: STOP TALKING',
            'command   Others...',
            'Palace plan: open',
            'Palace plan: closed',
            'command Duncan IDAHO',
        ),
        'count': {'command SEE DUNE MAP': 1},
        'summary': 'the second page of rows stays over a period and over the palace plan',
    },
    # A hired troop arriving while the second page shows: the original draws
    # the room again (floppy CS:90d5-90f3), from the first page.
    'page-arrival': {
        'script': 'floppy-room-commands-page-arrival.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH,
        'patched_sha256': ARRIVAL_SHA256,
        'expected': (
            'command   Others...',
            'Troops: troop 26 arrives at place 3',
            'command SEE DUNE MAP',
        ),
        'count': {'command SEE DUNE MAP': 2},
        'summary': 'a troop arriving while the second page shows brings the first page back',
    },
    # The held fortress turns sietch while the second page of rows shows:
    # the original draws the room again (floppy CS:7b49, 1eee -> 1f15). The
    # game itself was not run for this.
    'page-conversion': {
        'script': 'floppy-room-commands-page-conversion.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + CONVERSION_PATCH,
        'patched_sha256': 'd0f02a1b9026741c2daf89cdd7a788fbc5095a299fc72f96b6138cd15c718cd0',
        'expected': (
            'command   Others...',
            'Battle: fortress 3 becomes a sietch',
            'Room 2 of place 3 (type 0x3, SIET.SAL #4): drawn',
            'command SEE DUNE MAP',
        ),
        'count': {'command SEE DUNE MAP': 2},
        'summary': 'a fortress turning sietch under Paul draws the sietch, its rows from the first page',
    },
    # The same with Paul in room 3, which the conversion leaves for room 2.
    'conversion-room': {
        'script': 'floppy-room-commands-conversion-room.script',
        'sha256': FORT,
        'patch': ROOM_3_PATCH + CONVERSION_PATCH,
        'patched_sha256': '351c227ed79f2ac65c9ddc577eabd3e12c396d798db286746f0431e2c3b98008',
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'Battle: fortress 3 becomes a sietch',
            'Room 2 of place 3 (type 0x3, SIET.SAL #4): drawn',
        ),
        'unexpected': ('Room 3 of place 3 (type 0x3,',),
        'summary': 'Paul is shown in room 2 of the sietch he was in room 3 of as a fortress',
    },
    # The staged captain save with the captain's own record at Paul's place
    # in room 3, as the original leaves it after building that room (floppy
    # CS:3491-3496; the original's memory there reads 03 2b 80 04). A save
    # made in his room carries it. The original clears the record before
    # every build (CS:33d5-33e1); its people builder run on this data lists
    # one captain. The whole captain walk must read the same.
    'captain-record': {
        'script': 'floppy-room-commands-captain.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH + ((0x1098, (0x03, 0x2b, 0x80, 0x04)),),
        'patched_sha256': 'a685da6610a75dc0f893c93f386c41e0bae6727ed248b5202cd2834fef2ccced',
        'expected': CAPTAIN_ROWS + (
            'command   Others...',
            'Room rows: [JESSICA] [CHANI] [  Others...]',
            'Story: OVERPOWER THE PRISONER, ds:ed 0x1d',
            'Story: OVERPOWER THE PRISONER, ds:ed 0xf4',
            'command Harkonnen Captain',
            'There are 3 troops there.',
        ),
        'unexpected': ('[Harkonnen Captain] [Harkonnen Captain]',),
        'summary': "a captain's record kept in the save does not list him twice",
    },
    # Each speaker's threat counts once (floppy CS:a054; ds:ee kept 0x0002
    # in the original's memory after Jessica's talk had closed), and the
    # menu's verb is chosen when the talk opens (CS:9bb6 from 9ee7): the
    # original's picture after Chani's success still shows the threat. The
    # second request and the second click were not replayed in the original.
    'captain-twice': {
        'script': 'floppy-room-commands-captain-twice.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH,
        'patched_sha256': CAPTAIN_SHA256,
        'expected': CAPTAIN_ROWS + (
            'command JESSICA',
            'Talk command: " OVERPOWER THE PRISONER "',
            'Story: OVERPOWER THE PRISONER, ds:ed 0x1d',
            "I can't overpower him alone. I need help.",
            'command JESSICA',
            'Talk command: " OVERPOWER THE PRISONER "',
            "I can't overpower him alone. I need help.",
            'command CHANI',
            'Talk command: " OVERPOWER THE PRISONER "',
            'Story: OVERPOWER THE PRISONER, ds:ed 0xf4',
            'We were enough to handcuff him',
            'Talk command: " OVERPOWER THE PRISONER "',
            'We were enough to handcuff him',
        ),
        'count': {'Story: OVERPOWER THE PRISONER, ds:ed': 2},
        'unexpected': ('Talk command: " STAY HERE "', 'Talk command: " COME WITH ME "'),
        'summary': "a companion's second threat does not count, and her verb stays the threat after it succeeds",
    },
    # One period of the clock ends while the captain talks, as in the
    # original's replay of this save: its pictures read these three lines.
    'captain-period': {
        'script': 'floppy-room-commands-captain-period.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH,
        'patched_sha256': CAPTAIN_SHA256,
        'expected': CAPTAIN_ROWS + (
            'command Harkonnen Captain',
            'Aaarrg!',
            'There is a fortress not very far south-eastwards, called Arr',
            'There are 3 troops there.',
            "It's a heavily defended fortress.",
        ),
        'unexpected': ('There are 0 troops there.',),
        'summary': 'the captain still tells of the fort after a period of the clock ends during his talk',
    },
    # The Fremen make the threat; their topic goes on afterwards (floppy
    # CS:a078 -> a1bf -> a79b leaves the topic cursor). Not replayed in the
    # original.
    'captain-fremen': {
        'script': 'floppy-room-commands-captain-fremen.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH,
        'patched_sha256': CAPTAIN_SHA256,
        'expected': CAPTAIN_ROWS + (
            'command Fremen',
            "We've been compelled to work for the Harkonnens",
            'Talk command: " OVERPOWER THE PRISONER "',
            'Story: OVERPOWER THE PRISONER, ds:ed 0x1d',
            "I can't overpower him alone. I need help.",
            'Tap: conversation page',
            'Me and my men are so grateful to you for having freed us.',
        ),
        'summary': "the Fremen's topic goes on after their threat",
    },
    # The end of a battle builds the room's people again (floppy CS:1f55),
    # which clears the captain's threat list, so a companion's threat counts
    # again. A constructed state the original cannot make: in a battle Paul
    # stands in room 1, where no captive stands. The original's routines
    # were run by themselves (check_floppy_room_people_original.py).
    'captain-battle-end': {
        'script': 'floppy-room-commands-captain-battle-end.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH + ROOM_3_PATCH + BATTLE_PATCH,
        'patched_sha256': '370df0668cc9c99eccdfc0e3a51320ab8ca194667d42760edc3da2c3f1d7cb5b',
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'command JESSICA',
            'Story: OVERPOWER THE PRISONER, ds:ed 0x1d',
            'Harness: 1 periods pass',
            'Battle: the battle at place 3 is over',
            'command JESSICA',
            'Story: OVERPOWER THE PRISONER, ds:ed 0xf4',
            'We were enough to handcuff him',
        ),
        'summary': "the end of a battle clears the captain's threat list",
    },
    # Eight chiefs in room 2, the prospectors' the fifth: the labels of the
    # original's people builder run on this data (rows for troops 1, 15, 14,
    # 17, 3, 16, 12, 9), and each chief's orders go to his own troop.
    'chiefs-eight': {
        'script': 'floppy-room-commands-chiefs-eight.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH,
        'patched_sha256': '09c1fe654a0de3aded44bad08d9ad08260aed05fbfec06e35adfd97ed660896d',
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [  Others...]',
            'command Fremen Chief',
            'Troops: orders for troop 1\n',
            'command   Others...',
            'Room rows: [4th Fremen Chief] [Prospector Chief] [6th Fremen Chief] [7th Fremen Chief] [  Others...]',
            'command Prospector Chief',
            'Troops: orders for troop 3\n',
            'command   Others...',
            'command   Others...',
            'Room rows: [8th Fremen Chief] [JESSICA] [CHANI] [  Others...]',
        ),
        'summary': 'eight chiefs are listed by slot, the prospectors as Prospector Chief',
    },
    # The same eight as figures: each later chief has a name (the engine
    # before passed a null name to its log for them).
    'chiefs-tap': {
        'script': 'floppy-room-commands-chiefs-tap.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + SIETCH_PATCH + ((0x8c8, (0xa0,)),),
        'patched_sha256': '1d001657e964f8c111cfb9fe389774c1244deef0a1ec2e51b3c2544b522a3316',
        'expected': (
            'Tap: room 2 view at (155, 35) -> 5th Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 3\n',
            'Tap: room 2 view at (183, 140) -> 6th Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 16\n',
            'Tap: room 2 view at (240, 90) -> 7th Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 12\n',
            'Tap: room 2 view at (30, 100) -> 8th Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 9\n',
        ),
        'unexpected': ('-> (null)',),
        'summary': 'a tap on the fifth to the eighth chief names him and opens his talk',
    },
    # The fortress Paul is in turns sietch (floppy CS:7b49, CD seg000:6de1:
    # the redraw flag's bit 7). The original's conversion and builder, run by
    # themselves (check_floppy_room_people_original.py), give the rows; the game
    # was not.
    'fort-turns': {
        'script': 'floppy-room-commands-fort-turns.script',
        'sha256': FORT,
        'patch': FORT_TURNS_PATCH,
        'patched_sha256': '63b5a5ed0144bb913fbacaa6e9be5d3a8a485e40e6941099839356ba40bb8724',
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'Battle: fortress 3 becomes a sietch',
            'Room 2 of place 3 (type 0x3, SIET.SAL #4',
            'Room rows: [3rd Fremen Chief] [JESSICA] [CHANI]',
            'Room rows: [SEE DUNE MAP] [Fremen] [Fremen Chief] [2nd Fremen Chief] [  Others...]',
        ),
        'unexpected': ('Room 3 of place 3 (type 0x3,',),
        'summary': 'a fortress turning sietch moves Paul from room 3 to room 2 and lists its people',
    },
    # The engine keeps the talk open, so the speaker keeps his slot until it
    # closes. A guard against building them under the talk, which gives troop
    # 2 the speaker's slot.
    'fort-turns-talk': {
        'script': 'floppy-room-commands-fort-turns-talk.script',
        'sha256': FORT,
        'patch': FORT_TURNS_PATCH,
        'patched_sha256': '63b5a5ed0144bb913fbacaa6e9be5d3a8a485e40e6941099839356ba40bb8724',
        'expected': (
            'command Fremen Chief',
            'Battle: fortress 3 becomes a sietch',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 1\n',
        ),
        'summary': "the chief's orders stay his troop's when the fortress turns sietch during the talk",
    },
    'fort-turns-follower': {
        'script': 'floppy-room-commands-fort-turns-follower.script',
        'sha256': FORT,
        'patch': FORT_TURNS_PATCH,
        'patched_sha256': '63b5a5ed0144bb913fbacaa6e9be5d3a8a485e40e6941099839356ba40bb8724',
        'expected': (
            'command JESSICA',
            'Battle: fortress 3 becomes a sietch',
            'Talk command: STOP TALKING',
            'Room rows: [SEE DUNE MAP] [Fremen] [Fremen Chief] [2nd Fremen Chief] [  Others...]',
        ),
        'summary': "after a follower's talk during which the fortress turned sietch, its people are listed",
    },
    # Nine hired troops in room 2: the original's counter wraps (floppy
    # CS:344e), its people builder lists one chief, the ninth troop (26).
    'chiefs-nine': {
        'script': 'floppy-room-commands-chiefs-nine.script',
        'sha256': FORT,
        'patch': NINE_CHIEFS_PATCH,
        'patched_sha256': '838f8dac690851f93b46e0cc13243a43e2b4de771949507e826e6aee7e413681',
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [JESSICA] [CHANI]',
            'command Fremen Chief',
            'Troops: orders for troop 26\n',
        ),
        'unexpected': ('2nd Fremen Chief',),
        'summary': 'a ninth chief takes the first slot again: one chief is listed, the ninth troop',
    },
    # A period ends while the first chief talks. The original fills its slots
    # when it classifies the room and GIVE ORDERS reads them (floppy
    # CS:768f-7698), so the chief on the screen keeps his troop, with a ninth
    # hired troop arriving in that period or without one. Its own routines
    # were run by themselves on this data (check_floppy_room_people_original.py);
    # the game was not.
    'chiefs-period': {
        'script': 'floppy-room-commands-chiefs-arrival.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH,
        'patched_sha256': '09c1fe654a0de3aded44bad08d9ad08260aed05fbfec06e35adfd97ed660896d',
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'command Fremen Chief',
            'Harness: 1 periods pass',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 1\n',
        ),
        'unexpected': ('arrives at place 3',),
        'summary': "the first chief's orders are his troop's after a period during his talk",
    },
    'chiefs-arrival': {
        'script': 'floppy-room-commands-chiefs-arrival.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH,
        'patched_sha256': ARRIVAL_SHA256,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'command Fremen Chief',
            'Harness: 1 periods pass',
            'Troops: troop 26 arrives at place 3',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 1\n',
        ),
        'unexpected': ('Troops: orders for troop 26\n',),
        'summary': "a ninth troop arriving during the talk does not take the chief's orders",
    },
    # The same arrival, the talk closed: the room's people are built again and
    # the ninth troop takes the first slot (chiefs-nine).
    'chiefs-arrival-closed': {
        'script': 'floppy-room-commands-chiefs-arrival-closed.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH,
        'patched_sha256': ARRIVAL_SHA256,
        'expected': (
            'command Fremen Chief',
            'Troops: troop 26 arrives at place 3',
            'Talk command: STOP TALKING',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [JESSICA] [CHANI]',
            'command Fremen Chief',
            'Troops: orders for troop 26\n',
        ),
        'summary': 'the ninth troop takes the first slot when the talk has closed',
    },
    # The same arrival with no talk open: the original draws the room again
    # (floppy CS:90d5-90f3), so the ninth troop is there at once.
    'chiefs-arrival-room': {
        'script': 'floppy-room-commands-chiefs-arrival-room.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH,
        'patched_sha256': ARRIVAL_SHA256,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Troops: troop 26 arrives at place 3',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [JESSICA] [CHANI]',
            'command Fremen Chief',
            'Troops: orders for troop 26\n',
        ),
        'summary': 'a troop arriving while the room shows is listed at once',
    },
    # In a battle the original keeps its tables as anywhere else: its own
    # routines were run by themselves on this data
    # (check_floppy_room_people_original.py); the game was not.
    'battle-arrival': {
        'script': 'floppy-room-commands-battle-arrival.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH + BATTLE_ON_PATCH,
        'patched_sha256': BATTLE_ARRIVAL_SHA256,
        'expected': (
            'Room 1 of place 3 (type 0x2b',
            'Room rows: [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [4th Fremen Chief] [  Others...]',
            'command Fremen Chief',
            'Troops: troop 26 arrives',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 1\n',
        ),
        'unexpected': ('Troops: orders for troop 26\n',),
        'summary': "in a battle a ninth troop arriving during the talk does not take the chief's orders",
    },
    'battle-arrival-kept': {
        'script': 'floppy-room-commands-battle-arrival-kept.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH + BATTLE_ON_PATCH,
        'patched_sha256': BATTLE_ARRIVAL_SHA256,
        'expected': (
            'command Fremen Chief',
            'Troops: troop 26 arrives',
            'Talk command: STOP TALKING',
            'command Fremen Chief',
            'Troops: orders for troop 1\n',
        ),
        'unexpected': ('[Fremen Chief] [JESSICA]',),
        'summary': 'in a battle the close of the talk keeps the eight chiefs as built',
    },
    # A guard: the engine before passes too, having classified at every use.
    'battle-arrival-room': {
        'script': 'floppy-room-commands-battle-arrival-room.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH + BATTLE_ON_PATCH,
        'patched_sha256': BATTLE_ARRIVAL_SHA256,
        'expected': (
            'Room 1 of place 3 (type 0x2b',
            'Troops: troop 26 arrives',
            'Room rows: [Fremen Chief] [JESSICA] [CHANI] [  Others...]',
            'command Fremen Chief',
            'Troops: orders for troop 26\n',
        ),
        'summary': 'in a battle a troop arriving while the rows show is listed at once',
    },
    # Guards: the engine before passes both too. battle-raid fails on an engine
    # that keeps the tables and does not build them as the battle begins.
    'battle-raid': {
        'script': 'floppy-room-commands-battle-raid.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + RAID_PATCH,
        'patched_sha256': '30f93f394f5731b6da4a4055f83565834dec929ee239d3070f7ef25c4187217c',
        'expected': (
            'Room rows: [SEE DUNE MAP] [TAKE AN ORNITHOPTER] [JESSICA] [CHANI]',
            'Battle: the Harkonnens attack place 3 with Paul there',
            'Room rows: [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [4th Fremen Chief] [  Others...]',
            'command Fremen Chief',
            'Troops: orders for troop 1\n',
        ),
        'summary': 'a raid that begins around Paul lists the chiefs in room 1',
    },
    'battle-landing': {
        'script': 'floppy-room-commands-battle-landing.script',
        'config': 'dune_story_setup=endless-play\n',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ATTACK_PATCH,
        'patched_sha256': '58613b27d43b293c3644e495ff77f20df54616d45f0b217317d233b4f399f3a4',
        'expected': (
            'Travel: to place 11',
            'Travel: to place 3',
            'Arrival: place 3 is in battle, Paul joins it',
            'Room rows: [JESSICA] [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [  Others...]',
            'command Fremen Chief',
            'Troops: orders for troop 1\n',
        ),
        'summary': 'landing in a battle lists the chiefs in room 1',
    },
    # FIGHT FOR A WHOLE DAY ends by drawing the room again (floppy CS:139d ->
    # 136d -> 3334), in a battle that goes on too: the troop captured in the
    # first period is no chief any more, and the later slots move up.
    'fight-day': {
        'script': 'floppy-room-commands-fight-day.script',
        'sha256': FORT,
        'patch': FIGHT_PATCH,
        'patched_sha256': '72b0842cd3f5bbf3af1c275151ced48e66c5044a3f11d1d3a9d7a96a0daf4ce4',
        'expected': (
            'command FIGHT FOR A WHOLE DAY',
            'Battle: troop 15 is captured',
            'command   Others...',
            'Room rows: [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [Prospector Chief] [  Others...]',
            'command 2nd Fremen Chief',
            'Troops: orders for troop 14\n',
        ),
        'unexpected': ('Troops: orders for troop 15\n', 'Battle: the battle at place 3 is over'),
        'summary': 'after a whole day of fighting the chiefs are those of the troops still in the room',
    },
    # A period ends the battle, or begins one, while a chief talks. The
    # original draws the room again, which closes the talk; the engine keeps
    # the talk and builds the people as it closes, so the orders are the
    # speaker's troop's. The original's close rests on its code.
    'battle-end-talk': {
        'script': 'floppy-room-commands-battle-end-talk.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + BATTLE_PATCH,
        'patched_sha256': '71910973e9b799102b6d3ab4dd7c7848dd5cc213b6ae45a8fd903a48c11325ae',
        'expected': (
            'command 2nd Fremen Chief',
            'Battle: the battle at place 3 is over',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 15\n',
            'Room rows: [SEE DUNE MAP] [TAKE AN ORNITHOPTER] [JESSICA] [CHANI]',
        ),
        'unexpected': ('Troops: orders for troop 1\n',),
        'summary': "the chief's orders stay his troop's when the battle ends during his talk",
    },
    'battle-raid-talk': {
        'script': 'floppy-room-commands-battle-raid-talk.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + RAID_PATCH + ((0x8ad, (0x22,)), (0x8c8, (0xa0,))),
        'patched_sha256': 'f52642ca6cc6eb5d9af0afb8ea47dfe716e0ab7c51ffe1cf22807523e515b50a',
        'expected': (
            'command 2nd Fremen Chief',
            'Battle: the Harkonnens attack place 3 with Paul there',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 15\n',
            'Room rows: [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [Prospector Chief] [  Others...]',
        ),
        'unexpected': ('Troops: orders for troop 14\n',),
        'summary': "the chief's orders stay his troop's when a raid begins during his talk",
    },
    # The room scans stage a troop's figures for the Fremen only (floppy
    # CS:a1a8-a1b0): walking past the two chiefs of room 2 and away again
    # leaves ds:2c-4b and the name words as the save had them. The Fremen of
    # room 3 (troop 30) are staged. Read in the original's code, not replayed.
    'held-fort-figures': {
        'script': 'floppy-room-commands-held-fort-figures.script',
        'sha256': FORT,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Fremen Chief] [2nd Fremen Chief]',
            'Room 3 of place 3 (type 0x2b',
        ),
        'figures': {'DUNE21S2.SAV': None, 'DUNE21S1.SAV': 30},
        'summary': "the chiefs' figures are not staged on entry, the Fremen's are",
    },
    # After RALLY ME the menu is the new chief's (floppy CS:a0f6-a106 keeps
    # the rallied troop's slot); his orders are that troop's. The original's
    # memory after the rally holds slot 1 = troop 30; the click on GIVE
    # ORDERS was not replayed in the original.
    'held-fort-rally-orders': {
        'script': 'floppy-room-commands-held-fort-rally-orders.script',
        'sha256': FORT,
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'command Fremen',
            'Talk command: " RALLY ME "',
            'Troops: troop 30 rallied',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 30\n',
        ),
        'summary': 'the chief of the troop just rallied gives orders to that troop',
    },
    # An unmodified original save made in a smugglers' village: the original
    # lists the smuggler once (its people builder on this data: Smuggler,
    # HARAH).
    'village': {
        'script': 'floppy-room-commands-village-load.script',
        'sha256': '5655720ddeedaaaf1f74673e6dc3265853e307222ebc5770e61ba0dd87f51004',
        'expected': (
            # Tuono-Pyons' first name is 3, so the village is VILG.SAL record 2
            # (3 markers), not the
            # table's record 0 (floppy CS:3c6d-3c80).
            'Room people: place 20 room 2 (3 markers',
            'Room 1 of place 20 (type 0x21, VILG.SAL #2)',
            'Room rows: [SEE DUNE MAP] [TAKE AN ORNITHOPTER] [Smuggler] [HARAH]',
        ),
        'unexpected': ('[Smuggler] [Smuggler]', 'VILG.SAL #0'),
        'summary': "the village is drawn from its region's record and the smuggler is listed once",
    },

    # The DOS CD, from constructed CD states (cd_save: the engine's own CD start
    # save, the held fortress's bytes below ds:1158, the case's patch on top).
    # No original CD program replayed these walks, so the expectations are the
    # CD's texts as the engine speaks them, read from the original's builder
    # and routines in check_floppy_room_people_original.py --release cd (the
    # rows, the chiefs and the troops). The CD's room menu has " Mixer Panel"
    # as row 2 and the people follow it; the CD's dialogue texts are its own.
    # Eight chiefs in room 2 (the seven hired troops of EIGHT_CHIEFS_PATCH and
    # the prospectors' troop 3): the second page holds the third chief first,
    # and the prospectors' chief gives orders to troop 3.
    'cd-chiefs-eight': {
        'release': 'cd',
        'script': 'cd-room-people-chiefs-eight.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + FORT_CHIEF_PATCH,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [  Others...]',
            'command   Others...',
            'Room rows: [3rd Fremen Chief] [4th Fremen Chief] [Prospector Chief] [6th Fremen Chief] [  Others...]',
            'command Prospector Chief',
            'Troops: orders for troop 3\n',
            'Troop command: NO MORE ORDERS',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [  Others...]',
        ),
        'summary': 'the CD lists eight chiefs by slot (the prospectors\' chief as Prospector Chief) and his orders go to troop 3',
    },
    # The held fortress's rooms 2 and 3 (the save of the floppy cases, with the CD
    # start save): the chiefs of room 2 talk, then the held troop and the freed
    # slaves of room 3, with the held chief last.
    'cd-held-fort': {
        'release': 'cd',
        'script': 'cd-room-people-held-fort.script',
        'sha256': FORT,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [  Others...]',
            'command Fremen Chief',
            "We've won the battle, Paul Atreides.",
            'Room 3 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen] [Fremen Chief] [  Others...]',
            'command Fremen',
            "We've been compelled to work for the Harkonnens",
            'command Fremen Chief',
            'We were captured by the Harkonnen troops here.',
        ),
        'summary': 'on the CD the chiefs wait in room 2, the freed slaves and the held troop in room 3',
    },
    # The captain, beaten by two companions (CAPTAIN_PATCH). Each companion's
    # threat takes 0x29 from him once (Jessica's 0x1d, Chani's 0xf4); the page
    # of rows stays on the second page after Jessica's talk, Chani is on it,
    # and the captain, reached on the first page, tells of the fort, which lies
    # westwards of place 3 (the compass octant, as on the floppy).
    'cd-captain': {
        'release': 'cd',
        'script': 'cd-room-people-captain.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH,
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Harkonnen Captain] [Fremen] [  Others...]',
            'Room: character 12 speaks on entry',
            "Come closer you miserable rat and I'm going to chop you!",
            'Talk command: STOP TALKING',
            'command   Others...',
            'Room rows: [Fremen Chief] [JESSICA] [CHANI] [  Others...]',
            'command JESSICA',
            'Talk command: " OVERPOWER THE PRISONER "',
            'Story: OVERPOWER THE PRISONER, ds:ed 0x1d',
            'I can\'t overpower him alone. I am going to need some help.',
            'command CHANI',
            'This Harkonnen is really mad.',
            'Talk command: " OVERPOWER THE PRISONER "',
            'Story: OVERPOWER THE PRISONER, ds:ed 0xf4',
            'We were enough to handcuff him',
            'command Harkonnen Captain',
            'Story: the Harkonnen captain (troop 31) knows of place 2',
            'Aaarrg!',
            'There is a fortress not very far westwards.',
            'There are 3 troops there.',
            "It's a heavily defended fortress.",
        ),
        'count': {'Story: OVERPOWER THE PRISONER, ds:ed': 2},
        'unexpected': ('Talk command: " STAY HERE "', 'Talk command: " COME WITH ME "'),
        'summary': "on the CD each companion threatens the captain once; two overpower him and he tells of the fort westwards",
    },
    # A ninth hired troop (26) arrives during the first chief's talk (CD 8357):
    # the chief's orders still go to his own troop 1, not to the arrival.
    'cd-chiefs-arrival': {
        'release': 'cd',
        'script': 'cd-room-people-chiefs-arrival.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'command Fremen Chief',
            'Harness: 1 periods pass',
            'Troops: troop 26 arrives at place 3',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 1\n',
        ),
        'unexpected': ('Troops: orders for troop 26\n',),
        'summary': 'on the CD a ninth troop arriving during the talk does not take the chief\'s orders',
    },
    # The talk's page of rows: the second page (the third chief first) is shown,
    # and the chief, who stands in the room, is spoken to there; when the talk
    # closes the room is back on its first page.
    'cd-page': {
        'release': 'cd',
        'script': 'cd-room-people-page.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [  Others...]',
            'command   Others...',
            'Room rows: [3rd Fremen Chief] [4th Fremen Chief] [Prospector Chief] [6th Fremen Chief] [  Others...]',
            'command 3rd Fremen Chief',
            'Talk command: STOP TALKING',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [  Others...]',
        ),
        'summary': 'on the CD a talk with a chief who stands in the room returns the room to its first page',
    },
    'cd-fort-turns': {
        'release': 'cd',
        'script': 'cd-room-people-fort-turns.script',
        'sha256': FORT,
        'patch': FORT_TURNS_PATCH,
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'Battle: fortress 3 becomes a sietch',
            'Room 2 of place 3 (type 0x3, SIET.SAL #4',
            'Room rows: [2nd Fremen Chief] [3rd Fremen Chief] [JESSICA] [CHANI] [  Others...]',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen] [Fremen Chief] [  Others...]',
        ),
        'unexpected': ('Room 3 of place 3 (type 0x3,',),
        'summary': 'on the CD a fortress turning sietch moves Paul from room 3 to room 2 and lists its people',
    },
    # The held chief talks in room 3 as Paul is moved to room 2, where the
    # first chief of the sietch is troop 1: the speaker keeps his slot, and
    # his verb still opens troop 2's orders.
    'cd-fort-turns-talk': {
        'release': 'cd',
        'script': 'cd-room-people-fort-turns-talk.script',
        'sha256': FORT,
        'patch': FORT_TURNS_PATCH + HELD_LAST_PATCH,
        'expected': (
            'command Fremen Chief',
            'Battle: fortress 3 becomes a sietch',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 2\n',
        ),
        'summary': "on the CD the held chief keeps his orders when the fortress turns sietch during the talk",
    },
    'cd-fort-turns-follower': {
        'release': 'cd',
        'script': 'cd-room-people-fort-turns-follower.script',
        'sha256': FORT,
        'patch': FORT_TURNS_PATCH,
        'expected': (
            'command JESSICA',
            'Battle: fortress 3 becomes a sietch',
            'Talk command: STOP TALKING',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen] [Fremen Chief] [  Others...]',
        ),
        'summary': "on the CD a follower's talk closing after the fortress turned sietch lists its people",
    },
    # The met-Stilgar flag is set in the fortress save, so the verb is RALLY ME
    # (CD 90ed-90f4); the rally takes the room's Fremen (troop 30, CD 961b).
    'cd-held-fort-rally': {
        'release': 'cd',
        'script': 'cd-room-people-held-fort-rally.script',
        'sha256': FORT,
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'command Fremen',
            "We've been compelled to work for the Harkonnens",
            'Talk command: " RALLY ME "',
            'These Harkonnens have despised us',
            'Troops: troop 30 rallied',
            'Tap: conversation page',
            'My men and I are so grateful to you for having freed us.',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 30\n',
        ),
        'summary': 'on the CD the freed slaves rally on RALLY ME, go on with their topic and give orders as troop 30',
    },
    'cd-held-fort-refusal': {
        'release': 'cd',
        'script': 'cd-room-people-held-fort-refusal.script',
        'sha256': FORT,
        'patch': REFUSAL_PATCH,
        'expected': (
            'command Fremen',
            'Talk command: " WORK FOR ME "',
            "Work for you?! I don't see the point.",
            'Troops: troop 30 refused',
            'Tap: conversation page',
            'My men and I are so grateful to you for having freed us.',
        ),
        'summary': "on the CD a refused WORK FOR ME leaves the Fremen's topic, which goes on",
    },
    # COME WITH ME and STAY HERE leave the topic cursor too (CD 9533, 95e2).
    'cd-companion-topic': {
        'release': 'cd',
        'script': 'cd-room-people-companion-topic.script',
        'sha256': FORT,
        'expected': (
            'command JESSICA',
            'Talk command: " STAY HERE "',
            "Oh no Paul!  I don't like this place",
            'Tap: conversation page',
            'You were invited to drink the Water of Life.',
        ),
        'summary': "on the CD Jessica's topic goes on after STAY HERE",
    },
    # CD 83c9-83f7: the arrival under the room's rows.
    'cd-chiefs-arrival-room': {
        'release': 'cd',
        'script': 'cd-room-people-chiefs-arrival-room.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH,
        'expected': (
            'Room 2 of place 3 (type 0x2b',
            'Troops: troop 26 arrives at place 3',
            'Room rows: [SEE DUNE MAP] [Mixer Panel] [Fremen Chief] [JESSICA] [CHANI]',
            'command Fremen Chief',
            'Troops: orders for troop 26\n',
        ),
        'summary': 'on the CD a troop arriving while the room shows is listed at once',
    },
    # CD 1c06-1c12: the end of a battle builds the captain's state.
    'cd-captain-battle-end': {
        'release': 'cd',
        'script': 'cd-room-people-captain-battle-end.script',
        'sha256': FORT,
        'patch': CAPTAIN_PATCH + ROOM_3_PATCH + BATTLE_PATCH,
        'expected': (
            'Room 3 of place 3 (type 0x2b',
            'command JESSICA',
            'Story: OVERPOWER THE PRISONER, ds:ed 0x1d',
            'Harness: 1 periods pass',
            'Battle: the battle at place 3 is over',
            'command JESSICA',
            'Story: OVERPOWER THE PRISONER, ds:ed 0xf4',
            'We were enough to handcuff him',
        ),
        'summary': "on the CD the end of a battle clears the captain's threat list",
    },
    # Guard: an unmodified floppy village save's bytes below ds:1158 in the CD
    # start save. The smuggler is listed once, as on the floppy; the engine
    # before the change passes this too (it had no chiefs or companions here).
    'cd-village': {
        'release': 'cd',
        'script': 'cd-room-people-village.script',
        'sha256': '5655720ddeedaaaf1f74673e6dc3265853e307222ebc5770e61ba0dd87f51004',
        'expected': (
            # The CD keeps the VIL still and takes only the markers from
            # VILG.SAL record first name - 1 (seg000:3a02-3a12).
            'Room people: place 20 room 2 (3 markers',
            'Room 1 of place 20 (type 0x21, VILG.SAL #2)',
            'Room rows: [SEE DUNE MAP] [TAKE AN ORNITHOPTER] [Mixer Panel] [Smuggler] [HARAH]',
        ),
        'unexpected': ('[Smuggler] [Smuggler]', 'VILG.SAL #0'),
        'summary': "the CD village takes its region's markers and lists the smuggler once",
    },
    # The CD twins of the floppy's battle cases and of chiefs-tap: the same
    # states as constructed CD saves. The CD's room has " Mixer Panel" among
    # its rows. The original's CD routines were run by themselves on these
    # states (check_floppy_room_people_original.py --release cd); the game was
    # not.
    'cd-battle-arrival': {
        'release': 'cd',
        'script': 'cd-room-people-battle-arrival.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH + BATTLE_ON_PATCH,
        'expected': (
            'Room 1 of place 3 (type 0x2b',
            'Room rows: [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [  Others...]',
            'command Fremen Chief',
            'Troops: troop 26 arrives',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 1\n',
        ),
        'unexpected': ('Troops: orders for troop 26\n',),
        'summary': "on the CD too a ninth troop arriving in a battle during the talk does not take the chief's orders",
    },
    'cd-battle-arrival-kept': {
        'release': 'cd',
        'script': 'cd-room-people-battle-arrival-kept.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH + BATTLE_ON_PATCH,
        'expected': (
            'command Fremen Chief',
            'Troops: troop 26 arrives',
            'Talk command: STOP TALKING',
            'command Fremen Chief',
            'Troops: orders for troop 1\n',
        ),
        'unexpected': ('[Fremen Chief] [JESSICA]',),
        'summary': 'on the CD too the close of a talk in a battle keeps the eight chiefs as built',
    },
    'cd-battle-arrival-room': {
        'release': 'cd',
        'script': 'cd-room-people-battle-arrival-room.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + ARRIVAL_PATCH + BATTLE_ON_PATCH,
        'expected': (
            'Room 1 of place 3 (type 0x2b',
            'Troops: troop 26 arrives',
            'Room rows: [Mixer Panel] [Fremen Chief] [JESSICA] [CHANI] [  Others...]',
            'command Fremen Chief',
            'Troops: orders for troop 26\n',
        ),
        'summary': 'on the CD too a troop arriving in a battle while the rows show is listed at once',
    },
    'cd-battle-raid': {
        'release': 'cd',
        'script': 'cd-room-people-battle-raid.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + SIETCH_PATCH + ((0x00, (0x00, 0x80)), (0x02, (0x83, 0x02))),
        'expected': (
            'Room rows: [SEE DUNE MAP] [TAKE AN ORNITHOPTER] [Mixer Panel] [JESSICA] [CHANI]',
            'Battle: the Harkonnens attack place 3 with Paul there',
            'Room rows: [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [  Others...]',
            'command Fremen Chief',
            'Troops: orders for troop 1\n',
        ),
        'summary': 'on the CD too a raid that begins around Paul lists the chiefs in room 1',
    },
    'cd-battle-raid-talk': {
        'release': 'cd',
        'script': 'cd-room-people-battle-raid-talk.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + SIETCH_PATCH + ((0x00, (0x00, 0x80)), (0x02, (0x83, 0x02))) + ((0x8ad, (0x22,)), (0x8c8, (0xa0,))),
        'expected': (
            'command 2nd Fremen Chief',
            'Battle: the Harkonnens attack place 3 with Paul there',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 15\n',
            'Room rows: [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [  Others...]',
        ),
        'unexpected': ('Troops: orders for troop 14\n',),
        'summary': "on the CD too the chief's orders stay his troop's when a raid begins during his talk",
    },
    'cd-battle-end-talk': {
        'release': 'cd',
        'script': 'cd-room-people-battle-end-talk.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + BATTLE_PATCH,
        'expected': (
            'command 2nd Fremen Chief',
            'Battle: the battle at place 3 is over',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 15\n',
            'Room rows: [SEE DUNE MAP] [TAKE AN ORNITHOPTER] [Mixer Panel] [JESSICA] [CHANI]',
        ),
        'unexpected': ('Troops: orders for troop 1\n',),
        'summary': "on the CD too the chief's orders stay his troop's when the battle ends during his talk",
    },
    'cd-fight-day': {
        'release': 'cd',
        'script': 'cd-room-people-fight-day.script',
        'sha256': FORT,
        'patch': FIGHT_PATCH,
        # The Emperor's demand day (CD ds:118d, from the CD start save) is the
        # save's day, or the day that passes ends the game.
        'cd_patch': ((0x118d, (39, 0)),),
        'expected': (
            'command FIGHT FOR A WHOLE DAY',
            'Battle: troop 15 is captured',
            'command   Others...',
            'Room rows: [Mixer Panel] [Fremen Chief] [2nd Fremen Chief] [3rd Fremen Chief] [  Others...]',
            'command 2nd Fremen Chief',
            'Troops: orders for troop 14\n',
        ),
        'unexpected': ('Troops: orders for troop 15\n', 'Battle: the battle at place 3 is over', 'Story: the ending'),
        'summary': 'on the CD too the chiefs after a whole day of fighting are those of the troops still in the room',
    },
    'cd-chiefs-tap': {
        'release': 'cd',
        'script': 'cd-room-people-chiefs-tap.script',
        'sha256': FORT,
        'patch': EIGHT_CHIEFS_PATCH + SIETCH_PATCH + ((0x8c8, (0xa0,)),),
        'expected': (
            'Tap: room 2 view at (155, 35) -> 5th Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 3\n',
            'Tap: room 2 view at (183, 140) -> 6th Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 16\n',
            'Tap: room 2 view at (240, 90) -> 7th Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 12\n',
            'Tap: room 2 view at (30, 100) -> 8th Fremen Chief',
            'Talk command: GIVE ORDERS TO TROOP',
            'Troops: orders for troop 9\n',
        ),
        'unexpected': ('-> (null)',),
        'summary': 'on the CD a tap on the fifth to the eighth chief opens his talk and his orders',
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=sorted(CASES))
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--game-data', type=Path, required=True)
    parser.add_argument('--saves', type=Path, required=True, help='folder holding the original DUNE21S1.SAV')
    parser.add_argument('--out', type=Path, required=True, help='new directory for retained artifacts')
    parser.add_argument('--cd-start', type=Path,
                        help='a DUNE37S1.SAV the CD engine wrote at the start of a game (CD cases)')
    args = parser.parse_args()
    case = CASES[args.case]
    root = Path(__file__).resolve().parents[1]
    engine, data = args.engine.resolve(strict=True), args.game_data.resolve(strict=True)
    saves = args.saves.resolve(strict=True)
    seed = saves / 'DUNE21S1.SAV'
    if not seed.is_file():
        parser.error('saves needs DUNE21S1.SAV')
    if hashlib.sha256(seed.read_bytes()).hexdigest() != case['sha256']:
        parser.error('slot 1 does not match the retained original save for this case')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'saves').mkdir()
    (out / 'frames').mkdir()
    cd = case.get('release') == 'cd'
    if cd:
        # A constructed CD state (cd_save): the engine's start save, the seed's
        # bytes below ds:1158, the case's patch. Nothing is copied from the seed.
        if not args.cd_start:
            parser.error('a CD case needs --cd-start (a DUNE37S1.SAV the CD engine wrote at a game start)')
        if not (data / 'DNCDPRG.EXE').is_file():
            parser.error('--game-data must be the CD folder (DNCDPRG.EXE) for a CD case')
        (out / 'saves' / 'DUNE37S1.SAV').write_bytes(
            cd_save(args.cd_start.resolve(strict=True).read_bytes(), seed.read_bytes(), case.get('patch', ()),
                    case.get('cd_patch', ())))
    else:
        shutil.copyfile(seed, out / 'saves' / seed.name)
        if 'patch' in case:
            copied = out / 'saves' / seed.name
            packed = copied.read_bytes()
            body = dune_save_patch.unpack(packed)
            base = len(body) - 4718
            for offset, values in case['patch']:
                body[base + offset:base + offset + len(values)] = bytes(values)
            copied.write_bytes(dune_save_patch.pack(body, packed))
            if hashlib.sha256(copied.read_bytes()).hexdigest() != case['patched_sha256']:
                parser.error('the staged save differs from the one replayed in the original')
    script = root / 'tests/regression' / case['script']
    config = out / 'game.ini'
    config.write_text('[scummvm]\ndune_room_scans=1\ndune_scene_scripts=1\n'
                      'dune_rng_seed=1\ndune_floppy_start=99\ndune_intro_start=99\n'
                      'dune_no_music=1\nsavepath=' + str(out / 'saves') + '\n'
                      'dune_checkpoint_dir=' + str(out / 'frames') + '\n'
                      'dune_input=' + str(script) + '\n' + case.get('config', '')
                      + ('dune_skip_cd_story=1\n' if cd else ''))
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER='software')
    log_path = out / 'saves' / 'dune-ios.log'
    target = 'dune' if cd else 'dune:dune'
    # A headless start sometimes fails before the game is picked while other
    # ScummVM processes are starting; such a run leaves no engine log.
    for attempt in range(5):
        with (out / 'stdout.log').open('w') as stream:
            result = subprocess.run([str(engine), '-c', str(config), '--gfx-mode=surfacesdl',
                                     '--no-fullscreen', '--path=' + str(data), target],
                                    cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        if result.returncode == 0 or log_path.is_file():
            break
    log = log_path.read_text(errors='replace') if log_path.is_file() else ''
    position = 0
    missing = []
    for part in case['expected']:
        found = log.find(part, position)
        if found < 0:
            missing.append(part)
            break
        position = found + len(part)
    unexpected = [part for part in case.get('unexpected', ()) if part in log]
    miscounted = [f'{part!r} {log.count(part)} times, not {times}'
                  for part, times in case.get('count', {}).items() if log.count(part) != times]
    # Saves made on the way: ds:2c-4b as loaded (None), or staged for a troop
    # (ds:2e is its number).
    figures = []
    for name, troop in case.get('figures', {}).items():
        saved = out / 'saves' / name
        if not saved.is_file():
            figures.append(f'{name} missing')
            continue
        body = dune_save_patch.unpack(saved.read_bytes())
        found = bytes(body[len(body) - 4718 + 0x2c:len(body) - 4718 + 0x4c])
        first = dune_save_patch.unpack(seed.read_bytes())
        loaded = bytes(first[len(first) - 4718 + 0x2c:len(first) - 4718 + 0x4c])
        if troop is None and found != loaded:
            figures.append(f'{name}: figures of troop {found[2]}, not the loaded ones (troop {loaded[2]})')
        elif troop is not None and found[2] != troop:
            figures.append(f'{name}: figures of troop {found[2]}, not troop {troop}')
    if result.returncode or missing or unexpected or miscounted or figures:
        print(f'FAIL {args.case}: engine exit {result.returncode}; missing or out of order {missing}; '
              f'unexpected {unexpected}; miscounted {miscounted}; figures {figures}; artifacts: {out}', file=sys.stderr)
        return 1
    print(f'PASS {args.case}: {case["summary"]}; artifacts: {out}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
