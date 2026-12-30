#!/usr/bin/env python3
"""Draw dune-story-map.svg: the routes through Cryo's Dune (DOS floppy and CD).

Facts: DIALOGUE/CONDIT of both editions (scripts/dune_dialogue_dump.py) and
FINDINGS.md of the engine. Run from the repository root. Boxes sit on a grid of nine columns and five rows.
"""
import sys
from html import escape

W, H = 2290, 1726
COL, X0, BW, BH = 246, 50, 206, 112
ROW = {1: 168, 2: 420, 3: 676, 4: 944, 5: 1180}
KIND = {  # fill, line, text
    'story': ('#dcebf7', '#2f6c9c', '#123'), 'side': ('#e9e2f5', '#7654a8', '#213'),
    'war': ('#f9ddd3', '#b5482a', '#311'), 'green': ('#dcefcf', '#4c8a2b', '#132'),
    'end': ('#ffe08a', '#a87400', '#320'), 'free': ('#c9efe6', '#13806b', '#032')}
EDGE = {'story': '#2f6c9c', 'side': '#7654a8', 'war': '#b5482a', 'green': '#4c8a2b', 'short': '#d97700',
        'free': '#13806b', 'end': '#a87400'}
N = {}
boxes, lines, texts = [], [], []


def text(x, y, s, size=15, weight=400, fill='#334', anchor='start', halo=False):
    h = ' stroke="#fbfaf6" stroke-width="6" stroke-linejoin="round" paint-order="stroke"' if halo else ''
    texts.append('<text x="%g" y="%g" font-size="%g" font-weight="%d" fill="%s" text-anchor="%s"%s>%s</text>'
                 % (x, y, size, weight, fill, anchor, h, escape(s)))


def node(key, col, row, kind, title, sub, chapter=''):
    x, y = X0 + (col - 1) * COL, ROW[row]
    fill, line, ink = KIND[kind]
    N[key] = (x, y)
    boxes.append('<rect x="%g" y="%g" width="%d" height="%d" rx="14" fill="%s" stroke="%s" stroke-width="%s"/>'
                 % (x, y, BW, BH, fill, line, 4 if kind in ('end', 'free') else 2))
    text(x + BW / 2, y + 27, title, 17.5, 700, ink, 'middle')
    for i, s in enumerate(sub):
        text(x + BW / 2, y + 49 + 18 * i, s, 14, 400, ink, 'middle')
    if chapter:
        text(x + BW - 9, y + BH - 8, chapter, 11.5, 400, line, 'end')


def at(key, side, shift=0):
    x, y = N[key]
    return {'l': (x, y + BH / 2 + shift), 'r': (x + BW, y + BH / 2 + shift),
            't': (x + BW / 2 + shift, y), 'b': (x + BW / 2 + shift, y + BH)}[side]


def path(points, kind, dash=False, width=2.6):
    """A line with rounded corners through right-angled points."""
    d = 'M%g %g' % points[0]
    for i in range(1, len(points) - 1):
        (ax, ay), (bx, by), (cx, cy) = points[i - 1], points[i], points[i + 1]
        r = min(14, max(abs(bx - ax), abs(by - ay)) / 2, max(abs(cx - bx), abs(cy - by)) / 2)
        sign = lambda v: (v > 0) - (v < 0)
        d += ' L%g %g Q%g %g %g %g' % (bx - r * sign(bx - ax), by - r * sign(by - ay), bx, by,
                                      bx + r * sign(cx - bx), by + r * sign(cy - by))
    d += ' L%g %g' % points[-1]
    lines.append('<path d="%s" fill="none" stroke="%s" stroke-width="%g"%s marker-end="url(#%s)"/>'
                 % (d, EDGE[kind], width, ' stroke-dasharray="9 6"' if dash else '', kind))


def step(a, b, kind):  # neighbours in a row, either direction
    path([at(a, 'r'), at(b, 'l')] if N[a][0] < N[b][0] else [at(a, 'l'), at(b, 'r')], kind)


def lane(a, sa, y, b, sb, kind, da=0, db=0, dash=False):  # leave a, run along y, enter b
    p, q = at(a, sa, da), at(b, sb, db)
    path([p, (p[0], y), (q[0], y), q], kind, dash)


def band(y, h, fill, title, note, ink):
    boxes.insert(0, '<rect x="20" y="%g" width="%d" height="%d" rx="20" fill="%s"/>' % (y, W - 40, h, fill))
    text(50, y + 25, title, 16, 700, ink)
    text(420, y + 25, note, 14.5, 400, '#556')


# ---- the map
text(36, 52, 'Dune (Cryo, 1992): the routes through the game', 34, 700, '#1c2733')
text(36, 84, 'PC floppy and PC CD editions. The opening is the same for everyone. After it you can take a shortcut, '
             'go to war early, finish the story, turn the planet green, or play on without an end.', 17, 400, '#445')

band(116, 184, '#eef4f9', 'THE OPENING', 'one step after the other; no shortcut is known', '#2f6c9c')
node('arrive', 1, 1, 'story', 'Arrival', ['Meet the Duke and Gurney,', 'hire two Fremen troops'], '00-02')
node('suits', 2, 1, 'story', 'Stillsuits', ['Find their maker, then', 'hire the prospectors'], '03-05')
node('doors', 3, 1, 'story', 'Palace doors', ['Jessica finds the passage', 'and the message room'], '06-0C')
node('harah', 4, 1, 'story', 'Harah joins', ['Find her sietch and ask', 'her to come along'], '10-14')
node('vision', 5, 1, 'story', 'First vision', ['Wait alone in the desert.', "The Emperor's spice", 'demands begin'], '15-18')
node('armoury', 6, 1, 'story', 'Gurney, armoury', ['Find Gurney; Thufir', 'removes the trap'], '1C-24')
node('hint', 7, 1, 'story', 'Way to Stilgar', ['Harah tells where', 'to look for him'], '25-28')
for a, b in zip(('arrive', 'suits', 'doors', 'harah', 'vision', 'armoury'), ('suits', 'doors', 'harah', 'vision', 'armoury', 'hint')):
    step(a, b, 'story')

band(330, 226, '#eef4f9', 'THE ALLIANCE', 'the usual order, with one big shortcut', '#2f6c9c')
node('stilgar', 1, 2, 'story', 'Stilgar joins', ['Paul becomes', "Muad'Dib"], '2C')
node('gurney', 2, 2, 'story', 'Gurney trains', ['Leave him where Fremen', 'train for the army'], '2D-30')
node('warn', 3, 2, 'story', "Baron's threat", ['His message, then', "Thufir's warning"], '31-34')
node('duncan', 4, 2, 'story', "Duncan's tip", ['He speaks of smugglers.', 'The Duke leaves'], '35-38')
node('smug', 5, 2, 'story', 'Smugglers', ['Hear an offer in a village;', 'you need not buy'], '39-3C')
node('home', 6, 2, 'story', 'Harah goes home', ['Leave her at', 'Tuono-Timin'], '3C-40')
node('chani', 7, 2, 'story', 'Chani', ['Stilgar introduces her;', 'a night in the desert'], '44-48')
node('duke', 8, 2, 'story', 'The Duke is dead', ['Comes when you hire', 'two more troops'], '4C-4F')
node('worm', 9, 2, 'story', 'First worm ride', ['Now you can cross the', 'planet by worm'], '50')
seq = ('stilgar', 'gurney', 'warn', 'duncan', 'smug', 'home', 'chani', 'duke', 'worm')
for a, b in zip(seq, seq[1:]):
    step(a, b, 'story')
p, q = at('hint', 'b'), at('stilgar', 'l')
path([p, (p[0], 314), (34, 314), (34, q[1]), q], 'story')
lane('stilgar', 't', 392, 'smug', 't', 'short', da=50, dash=True)
text(424, 386, 'FLOPPY ONLY: find a village early. Skips three steps, and the Duke stays in the palace even after his death', 14, 700, EDGE['short'], halo=True)

band(594, 214, '#f4f0fa', "THE REST OF THE STORY", 'read from right to left. OPTIONAL: you can win without any of it, and stop at any step', '#7654a8')
node('house', 8, 3, 'side', 'Greenhouse', ['Jessica finds the last', 'door; show it to Chani'], '51-55')
node('kynes', 7, 3, 'side', 'Liet Kynes', ["Meet Chani's father.", 'Ecology is unlocked'], '58')
node('bulb', 6, 3, 'side', "Kynes's bulbs", ['This talk starts the', 'epidemic 3 days later;', 'without it: no illness'], '5C')
node('ill', 5, 3, 'side', 'Epidemic', ['Leave Chani at every', 'ill sietch to cure it'], '5D-60')
node('kidnap', 4, 3, 'side', 'Chani is taken', ['Troops lose heart. Find', 'her fortress with spies'], '60-64')
node('rescue', 3, 3, 'side', 'Chani is freed', ['Capture the fortress', 'and talk to her'], '68')
for a, b in zip(('house', 'kynes', 'bulb', 'ill', 'kidnap'), ('kynes', 'bulb', 'ill', 'kidnap', 'rescue')):
    step(a, b, 'side')
lane('worm', 'b', 642, 'house', 't', 'side')
node('greenland', 9, 3, 'green', 'Turn Dune green', ['Wind traps, water, bulbs.', 'Plants spread and', 'capture fortresses'])
x, y = at('greenland', 'l')
p = at('kynes', 'b', 40)
path([p, (p[0], 822), (x - 20, 822), (x - 20, y), (x, y)], 'green')

band(862, 214, '#fbf0ec', 'THE WAR', 'runs beside the story; it never checks your chapter', '#b5482a')
node('army', 2, 4, 'war', 'Raise an army', ['Train and arm troops,', 'send out spies'])
node('forts', 3, 4, 'war', 'Take fortresses', ['By troops, or with Paul', 'leading the attack'])
node('last', 4, 4, 'war', 'Last fortress falls', ['Only the palace is left.', "The Emperor's demands", 'stop'])
node('council', 5, 4, 'war', 'War council', ['Bring together Jessica,', 'Thufir, Gurney, Stilgar', 'and Chani'])
node('men', 6, 4, 'war', '10,000 soldiers', ['with atomics, in the', 'three places next to', 'the palace'])
node('attack', 7, 4, 'war', 'Final attack', ["Accept Stilgar's offer.", 'The armies march'])
node('shield', 8, 4, 'war', 'The shield falls', ['The palace surrenders.', 'The world stands still'])
node('end', 9, 4, 'end', 'THE END', ["Walk into the Baron's hall.", 'The same ending', 'on every route'])
seq = ('army', 'forts', 'last', 'council', 'men', 'attack', 'shield', 'end')
for a, b in zip(seq, seq[1:]):
    step(a, b, 'war')
p, q = at('gurney', 'b'), at('army', 't')
path([p, q], 'war')
text(p[0] + 12, 742, 'usually from here,', 14, 400, EDGE['war'], halo=True)
text(p[0] + 12, 760, 'or even earlier', 14, 400, EDGE['war'], halo=True)
lane('greenland', 'b', 850, 'last', 't', 'green', da=-40, db=-30)
text(1380, 844, 'BOTH EDITIONS: plants can take the fortresses for you', 14, 700, EDGE['green'], halo=True)
path([at('greenland', 'b', 40), at('end', 't', 40)], 'green')
lane('rescue', 'b', 826, 'council', 't', 'side')
text(720, 818, 'if she was taken, you need her back for the council', 14, 400, EDGE['side'], halo=True)
gx = at('greenland', 'b', 40)[0]
for i, s in enumerate(('FLOPPY ONLY:', 'plants reach the', 'palace; no final', 'attack needed')):
    text(gx - 10, 878 + 17 * i, s, 13.5, 700 if not i else 400, EDGE['green'], 'end', True)

band(1100, 220, '#e9f6f2', 'NEVER ENDING', 'win the palace in another way, and the game goes on without an ending', '#13806b')
node('storm', 7, 5, 'free', 'Paul storms it', ['Arrive by worm during the', 'battle: MASSIVE ATTACK'])
node('sietch', 8, 5, 'free', 'Palace turns sietch', ['Leave a troop there and', 'stay out for two days'])
node('endless', 9, 5, 'free', 'ENDLESS PLAY', ['Enemies are prisoners,', 'the Emperor is silent,', 'time goes on'])
path([at('attack', 'b'), at('storm', 't')], 'free')
step('storm', 'sietch', 'free')
step('sietch', 'endless', 'free')
lane('storm', 't', 1146, 'end', 'b', 'end', da=60, dash=True)
text(1720, 1139, 'or enter the hall within the two days: the normal ending', 14, 400, EDGE['end'], halo=True)
x, y = N['endless']
path([(x + 60, y + BH), (x + 60, y + BH + 22), (x + 146, y + BH + 22), (x + 146, y + BH + 2)], 'free')
for i, s in enumerate(('This works in both editions, and was checked in the original floppy game.',
                       'After the normal attack the world stands still until you walk into the hall,',
                       'so only this second way of winning gives you a game without an end.')):
    text(420, 1208 + 23 * i, s, 16, 400, '#24544a')


def panel(x, w, title, ink, rows):
    boxes.append('<rect x="%g" y="1346" width="%g" height="354" rx="16" fill="#fff" stroke="%s" stroke-width="2"/>' % (x, w, ink))
    text(x + 20, 1378, title, 18.5, 700, ink)
    y = 1407
    for head, *body in rows:
        if head:
            text(x + 20, y, head, 14.5, 700, '#223')
            y += 19
        for s in body:
            text(x + 20, y, s, 14.5, 400, '#334')
            y += 19
        y += 7


panel(20, 720, "GURNEY'S JOKER: jump one chapter ahead, once per game", '#d97700', [
    ('How:', 'the first time you leave Gurney where Fremen train, the story moves to its', 'next chapter, whichever one that is. Players usually spend it on "Gurney trains".'),
    ('If you save it for later, it can skip:', 'Stilgar introducing Chani, the night with Chani, the greenhouse search,',
     "Kynes's talk, or the end of the epidemic."),
    ('Careful:', 'used during the epidemic while Chani travels with you, she vanishes, usually for good.',
     'Without her there is no war council, so no final attack. By the rules, only the',
     'green route of the floppy edition can still reach the ending. (The engine has an', 'option that repairs this: "Fix the lost Chani".)'),
    ('Not yet verified:', "whether it works after the last fortress falls.")])
panel(770, 720, 'FIVE WAYS TO LOSE', '#7a2230', [
    ("1. The Emperor loses patience.", 'From the first vision to the last fortress: a shipment four days late, or none.'),
    ('2. Shot down.', 'Flying an ornithopter too long over Harkonnen land.'),
    ('3. Shot on arrival.', 'Landing where Harkonnen troops are and no Fremen are attacking.'),
    ('4. Killed in battle.', 'Paul is there when his troops lose.'),
    ('5. The Water of Life.', 'Drinking it with a charisma below 100. With 100 or more it is an optional', 'gift: Jessica can then teach Paul to reach Fremen on the whole planet.'),
    ('Not a way to lose: walking too far in the desert.', 'After 68 steps Paul faints. He is found and wakes up in the place he left,', 'about a third of a day later.')])
panel(1520, 750, 'HOW TO READ THIS MAP', '#445', [
    ('Colours and lines', '', '', '', '', ''),
    ('Small numbers', "in a box are the game's own chapter numbers, as it stores them (hexadecimal)."),
    ('Not drawn:', 'small hints that can be skipped, and every possible use of the joker.'),
    ('Sources and limits:', 'the dialogue conditions and program code of both PC editions. Not every route was',
     'played through in the original game. The Amiga and Sega CD were not checked.')])
for i, (kind, s) in enumerate((('story', 'main story'), ('side', 'optional story'), ('war', 'war'), ('green', 'ecology'),
                               ('end', 'ending'), ('free', 'endless play'))):
    x, y = 1540 + 235 * (i % 3), 1420 + 34 * (i // 3)
    boxes.append('<rect x="%g" y="%g" width="34" height="22" rx="6" fill="%s" stroke="%s" stroke-width="2"/>' % ((x, y) + KIND[kind][:2]))
    text(x + 44, y + 16, s, 14.5)
lines.append('<path d="M1540 1501 H1592" fill="none" stroke="#d97700" stroke-width="2.6" stroke-dasharray="9 6" marker-end="url(#short)"/>')
text(1604, 1506, 'dashed: a way around, not the usual path', 14.5)

marks = ''.join('<marker id="%s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="13" markerHeight="13" markerUnits="userSpaceOnUse" orient="auto">'
                '<path d="M0 0 L10 5 L0 10 Z" fill="%s"/></marker>' % kv for kv in EDGE.items())
svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-labelledby="t d" '
       'font-family="Helvetica Neue, Helvetica, Arial, sans-serif"><title id="t">Dune (Cryo, 1992): the routes through the game</title>'
       '<desc id="d">Story, war, ecology and endless play as branching routes, with shortcuts and ways to lose.</desc>'
       '<defs>%s</defs><rect width="100%%" height="100%%" fill="#fbfaf6"/>\n%s\n</svg>\n'
       % (W, H, W, H, marks, '\n'.join(boxes + lines + texts)))
open(sys.argv[1] if len(sys.argv) > 1 else 'doc/dune-story-map.svg', 'w').write(svg)
