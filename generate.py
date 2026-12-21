"""Pocket Acid project generator, v4: evolving phrases and songs.

Every project holds three evolving chains of 4-bar phrases:

* drums      slots 00-fe   63 phrases + 3 bars
* bass line  slots 00-7f   for bass 1 (phrases 30/31 = 12- and 15-step versions)
* counter    slots 80-fe   for bass 2, higher, answering the bass line
                           (phrases 29/30 = 15- and 12-step versions)

A phrase is 4 consecutive slots: bar 1 = the groove, bars 2 and 3 = the groove
with one small change each, bar 4 = the groove with its last beat replaced by
a fill (drums) or a turnaround (bass). The next phrase is the previous groove
with only one or two changes, so neighbouring slots stay related and the
density grows slowly towards the end of each chain. In the middle of each
chain, accents and note groups of 3 (later 5) cut across the 4/4 grid.

The arranger holds 28 songs of 8 rows (2 phrases each, fills on rows 4 and
8) that walk through the chains from simple to dense; the last 3 songs are
polymeter songs (12- and 15-step bass lines against 16-step drums).

Project 88 is the Amen break project: its drum chain starts with the
original 4-bar break and evolves from there.

usage:
  python3 generate.py OUTDIR [--projects 0-255] [--template templates/base.sav]
"""
import argparse, random, struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pasave import read_chunks, write_chunks, build_bpat, build_dpat, bass_str, drum_str, DRUMS, NOTE

# ----------------------------------------------------------- settings ----
SCALES = {
    'minor':          [0, 2, 3, 5, 7, 8, 10, 12],
    'minor pent':     [0, 3, 5, 7, 10, 12],
    'hijaz':          [0, 1, 4, 5, 7, 8, 10, 12],
    'dorian':         [0, 2, 3, 5, 7, 9, 10, 12],
    'double harm':    [0, 1, 4, 5, 7, 8, 11, 12],
    'phrygian':       [0, 1, 3, 5, 7, 8, 10, 12],
    'harmonic minor': [0, 2, 3, 5, 7, 8, 11, 12],
    'blues':          [0, 3, 5, 6, 7, 10, 12],
    'major pent':     [0, 2, 4, 7, 9, 12],
    'hungarian min':  [0, 2, 3, 6, 7, 8, 11, 12],
    'mixolydian':     [0, 2, 4, 5, 7, 9, 10, 12],
    'hirajoshi':      [0, 2, 3, 7, 8, 12],
    'melodic minor':  [0, 2, 3, 5, 7, 9, 11, 12],
    'neapolitan min': [0, 1, 3, 5, 7, 8, 11, 12],
    'in-sen':         [0, 1, 5, 7, 10, 12],
    'major':          [0, 2, 4, 5, 7, 9, 11, 12],
    'persian':        [0, 1, 4, 5, 6, 8, 11, 12],
    'egyptian':       [0, 2, 5, 7, 10, 12],
    'lydian':         [0, 2, 4, 6, 7, 9, 11, 12],
    'locrian':        [0, 1, 3, 5, 6, 8, 10, 12],
    'pelog':          [0, 1, 3, 7, 8, 12],
    'whole tone':     [0, 2, 4, 6, 8, 10, 12],
    'diminished':     [0, 2, 3, 5, 6, 8, 9, 11, 12],
    'prometheus':     [0, 2, 4, 6, 9, 10, 12],
    'enigmatic':      [0, 1, 4, 6, 8, 10, 11, 12],
    'chromatic':      list(range(13)),
}
KITS = [b'R6', b'R7', b'R8', b'R9', b'N1']
GROOVES = ['house', 'breakbeat', 'techno', 'electro', 'halftime', 'minimal']

def project_settings(p):
    """Deterministic per-project variety. Every other project is in D; the
    rest walk the circle of fifths."""
    names = list(SCALES)
    if p == 0:
        cfg = dict(seed=0, root=0, scale='minor', bpm=128, kit=b'R6', swing=0)
    else:
        rng = random.Random(1000 + p)
        cfg = dict(seed=p, root=2 if p % 2 else (7 * (p // 2)) % 12,
                   scale=names[(p - 1) % len(names)],
                   bpm=rng.choice([92, 100, 108, 115, 120, 124, 126, 128, 130, 132, 135, 138, 140, 145, 150]),
                   kit=KITS[p % len(KITS)], swing=rng.choice([0, 0, 0, 0x10, 0x20, 0x30]))
    cfg['delay'] = p % 8 == 7          # 32 of 256 projects get a short echo and some drive
    cfg['groove'] = GROOVES[p % len(GROOVES)]
    cfg['amen'] = False
    if p == 0x88:
        cfg.update(root=2, scale='minor', bpm=165, kit=b'R7', swing=0, delay=False, amen=True, groove='amen')
    return cfg

def base_for(root):
    return 45 + (root - 9) % 12            # A2 .. G#3, D -> 50

# ------------------------------------------------------------- drums ----
B = {d: 1 << i for i, d in enumerate(DRUMS)}
INST = DRUMS[:9]
HITS = 0x1ff

def nhits(st):
    return sum(bin(x & HITS).count('1') for x in st)

def at(st, inst, *steps):
    for i in steps: st[i % 16] |= B[inst]

def seed_groove(style):
    st = [0] * 16
    if style == 'house':
        at(st, 'bd', 0, 4, 8, 12); at(st, 'ch', 2, 6, 10, 14); at(st, 'ac', 0, 8)
    elif style == 'techno':
        at(st, 'bd', 0, 4, 8, 12); at(st, 'oh', 2, 6, 10, 14); at(st, 'ac', 4, 12)
    elif style == 'breakbeat':
        at(st, 'bd', 0, 10); at(st, 'sd', 4, 12); at(st, 'ch', 2, 6, 10, 14); at(st, 'ac', 4, 12)
    elif style == 'electro':
        at(st, 'bd', 0, 6, 10); at(st, 'sd', 4, 12); at(st, 'ch', 0, 8); at(st, 'ac', 4, 12)
    elif style == 'halftime':
        at(st, 'bd', 0, 7); at(st, 'sd', 8); at(st, 'ch', 0, 4, 8, 12); at(st, 'ac', 8)
    else:  # minimal
        at(st, 'bd', 0, 4, 8, 12); at(st, 'rs', 3, 11); at(st, 'ch', 14); at(st, 'ac', 0)
    return st

SWAP = {'sd': 'cp', 'cp': 'sd', 'ch': 'oh', 'oh': 'ch', 'lt': 'ht', 'ht': 'lt', 'rs': 'ch'}

def drum_target(p, last=62, start=8):
    return start + round((76 - start) * (p / last) ** 1.3)

def unlocked(p, order, last=62):
    """Instruments join one by one over the first ~60% of the chain."""
    n = 3 + int(len(order) * min(1, p / (last * .6)))
    return order[:n]

def cross_grid(p, last=62):
    """Accent grid: 4 normally, 3 in the middle of the chain, then 5."""
    f = p / last
    return 3 if .3 <= f < .5 else (5 if .5 <= f < .62 else 4)

def drum_weight(i, n, d, grid):
    if n == 'bd': w = 3 if i % 4 == 0 else (1.5 if i % 2 == 0 else .3 + d)
    elif n in ('sd', 'cp'): w = 5 if i in (4, 12) else (1 if i % 2 == 0 else .5 + d)
    elif n == 'ch': w = 3 if i % 2 == 0 else 1 + 2 * d
    elif n == 'oh': w = 3 if i % 4 == 2 else .3
    elif n == 'cy': w = 3 if i == 0 else .15
    else: w = 1.5 if i % 2 else 1          # rs, lt, ht
    if grid != 4 and i % grid == 0 and n in ('rs', 'ht', 'lt', 'cp', 'oh'):
        w *= 5                               # cross-rhythm percussion
    return w

def drum_mutate(st, p, rng, order, target, last=62, amen=False):
    """One small, musical change to a groove."""
    st = list(st)
    d = p / last
    grid = cross_grid(p, last)
    have = [(i, n) for i in range(16) for n in INST if st[i] & B[n]]
    unl = unlocked(p, order, last)
    count = nhits(st)
    ops = ['move', 'swap', 'accent']
    if count < target: ops += ['add'] * (6 if count < target - 2 else 3)
    if count > target + 1: ops += ['remove'] * 4
    if p / last > .45: ops += ['retrig']
    if amen and d > .2: ops += ['beat']
    op = rng.choice(ops)
    if op == 'add':
        free = [(i, n) for i in range(16) for n in unl if not st[i] & B[n]]
        if free:
            i, n = rng.choices(free, [drum_weight(i, n, d, grid) for i, n in free])[0]
            st[i] |= B[n]
            if grid == 4 and n not in ('cy',) and rng.random() < .5 and count + 1 < target:
                st[(i + 8) % 16] |= B[n]               # same idea in the second half of the bar
    elif op == 'remove':
        cand = [(i, n) for i, n in have if not (i == 0 and n == 'bd') and not (n in ('sd', 'cp') and i in (4, 12))]
        if cand:
            i, n = rng.choice(cand); st[i] &= ~B[n]
    elif op == 'move':
        cand = [(i, n) for i, n in have if not (i == 0 and n == 'bd') and not (n in ('sd', 'cp') and i in (4, 12))]
        if cand:
            i, n = rng.choice(cand)
            j = (i + rng.choice([-2, 2])) % 16
            if not st[j] & B[n]:
                st[i] &= ~B[n]; st[j] |= B[n]
    elif op == 'swap':
        cand = [(i, n) for i, n in have if SWAP.get(n) in unl]
        if cand:
            i, n = rng.choice(cand)
            st[i] = (st[i] & ~B[n]) | B[SWAP[n]]
    elif op == 'accent':
        acc = [i for i in range(16) if st[i] & B['ac']]
        hit = [i for i in range(16) if st[i] & HITS and not st[i] & B['ac']]
        on_grid = [i for i in hit if i % grid == 0]
        if acc and (len(acc) > 2 + 4 * d or rng.random() < .4):
            off = [i for i in acc if i % grid] or acc
            st[rng.choice(off)] &= ~B['ac']
        if on_grid or hit:
            st[rng.choice(on_grid or hit)] |= B['ac']
    elif op == 'retrig':
        cand = [i for i in range(16) if st[i] & (B['sd'] | B['cp'] | B['ht'] | B['lt']) and not st[i] & B['rr']]
        if cand: st[rng.choice(cand)] |= B['rr']
    elif op == 'beat':                       # Amen: replace one beat with another beat of the break
        k, j = rng.randrange(4), rng.randrange(4)
        src = amen_bar(rng.randrange(4))
        st[4 * k:4 * k + 4] = src[4 * j:4 * j + 4]
    return clean(st)

def catch_up(st, p, rng, order, target, last=62):
    """If the groove is falling behind its density, add one or two hits."""
    d = p / last
    for _ in range(min(2, max(0, (target - nhits(st)) // 2))):
        free = [(i, n) for i in range(16) for n in unlocked(p, order, last) if not st[i] & B[n]]
        if not free: break
        i, n = rng.choices(free, [drum_weight(i, n, d, cross_grid(p, last)) for i, n in free])[0]
        st = list(st); st[i] |= B[n]
    return st

def clean(st):
    st = [x if x & HITS else 0 for x in st]          # accent/retrigger only where something plays
    return st

def small_variation(st, p, rng, order, last=62, kind=0):
    """The 'bar 2' and 'bar 3' changes: one extra ghost / hat / kick."""
    st = list(st)
    d = p / last
    unl = unlocked(p, order, last)
    if kind == 0:
        choices = [(i, n) for i in range(1, 16, 2) for n in ('ch', 'sd', 'rs') if n in unl + ['ch'] and not st[i] & B[n]]
    else:
        choices = [(i, n) for i in (7, 13, 14, 15) for n in ('bd', 'oh', 'cp', 'ht') if n in unl + ['bd'] and not st[i] & B[n]]
    if choices:
        i, n = rng.choice(choices); st[i] |= B[n]
    else:
        st = drum_mutate(st, p, rng, order, nhits(st), last)
    return clean(st)

FILLS = ['snare', 'toms', 'break', 'kicksnare', 'clap', 'roll']

def fill(st, p, rng, order, last=62):
    """Bar 4: the last beat (later the last two beats) becomes a fill."""
    st = list(st)
    d = p / last
    kind = FILLS[p % len(FILLS)]
    start = 8 if d > .7 and p % 2 else 12
    for i in range(start, 16):
        st[i] = 0
    span = range(start, 16)
    if kind == 'snare':
        at(st, 'sd', *span); at(st, 'ac', 14, 15)
    elif kind == 'toms':
        for k, i in enumerate(span): st[i] |= B['ht'] if k < len(span) / 2 else B['lt']
        at(st, 'ac', 15)
    elif kind == 'break':                    # a gap with one accented hit: the 'break' feel
        at(st, 'cy' if 'cy' in unlocked(p, order, last) else 'oh', start); at(st, 'ac', start)
        at(st, 'sd', 15)
    elif kind == 'kicksnare':
        for k, i in enumerate(span): st[i] |= B['bd'] if k % 2 == 0 else B['sd']
        at(st, 'ac', 13, 15)
    elif kind == 'clap':
        at(st, 'cp', start, start + 2, 15); at(st, 'rr', 15); at(st, 'ac', 15)
    else:
        at(st, 'sd', *span); at(st, 'rr', *span); at(st, 'ac', 15)
    if d > .4:                               # denser phrases: a few extra hits in the fill
        for _ in range(int(4 * d)):
            st[rng.randrange(start, 16)] |= B[rng.choice(['sd', 'ht', 'lt', 'ch'])]
    return clean(st)

# --------------------------------------------------------------- amen ----
AMEN = [
    dict(bd=[0, 2, 10, 11], sd=[4, 7, 9, 12, 15], cy=[]),
    dict(bd=[0, 2, 10, 11], sd=[4, 7, 9, 12, 15], cy=[]),
    dict(bd=[0, 2, 10, 11], sd=[4, 7, 9, 14], cy=[]),
    dict(bd=[2, 3, 10, 11], sd=[1, 4, 7, 9, 14], cy=[10]),
]

def amen_bar(b):
    """The original break, 16th steps; the ride is played on the closed hat."""
    src = AMEN[b]
    st = [0] * 16
    at(st, 'bd', *src['bd']); at(st, 'sd', *src['sd'])
    for i in src['cy']: st[i] |= B['cy'] | B['ac']
    for i in range(0, 16, 2):
        if i not in src['cy']: st[i] |= B['ch']
    for i in (4, 12):
        if st[i] & B['sd']: st[i] |= B['ac']
    return st

# --------------------------------------------------------------- bass ----
OFF = 0xf
def N(p, up=False, down=False, slide=False, acc=False):
    return dict(pitch=p, up=up, down=down, slide=slide, acc=acc)
def R():
    return N(OFF)
def notes(s, L=16):
    return [i for i in range(L) if s[i]['pitch'] != OFF]

def seed_line(rng, sc, counter=False, avoid=()):
    s = [R() for _ in range(16)]
    if counter:
        free = [i for i in range(16) if i not in avoid] or list(range(16))
        for i in sorted(rng.sample([i for i in free if i % 2 == 0] or free, 2)):
            s[i] = N(rng.choice([x for x in sc if x in (3, 4, 7, 10, 11)] or sc), acc=True)
    else:
        rhythm = rng.choice([(0, 6, 10, 14), (0, 3, 8, 11), (0, 4, 8, 12), (0, 7, 10, 13), (0, 2, 8, 14)])
        fifth = 7 if 7 in sc else sc[len(sc) // 2]
        for k, i in enumerate(rhythm):
            s[i] = N([0, rng.choice([0, 12]), fifth, rng.choice(sc)][k], acc=k == 0)
    return s

def line_target(p, last, start, end):
    return start + round((end - start) * (p / last) ** 1.1)

def bass_mutate(s, p, rng, sc, target, last, counter=False, partner=None):
    """One small change: add a note, move one by a scale step, flip an
    octave, toggle a slide or accent, or shift a note by a 16th."""
    s = [dict(x) for x in s]
    on = notes(s)
    grid = cross_grid(p, last)
    deg = lambda x: min(range(len(sc)), key=lambda k: abs(sc[k] - x))
    ops = ['pitch', 'octave', 'slide', 'accent', 'shift']
    if len(on) < target: ops += ['add'] * 6
    if len(on) > target + 1: ops += ['remove'] * 4
    op = rng.choice(ops)
    if op == 'add':
        free = [i for i in range(16) if s[i]['pitch'] == OFF]
        def w(i):
            x = 3 if i % 2 == 0 else 1 + p / last
            if counter and partner is not None and partner[i]['pitch'] == OFF: x *= 3   # answer in the gaps
            if grid != 4 and i % grid == 0: x *= 3
            return x
        if free:
            i = rng.choices(free, [w(i) for i in free])[0]
            if grid != 4 and s[(i - grid) % 16]['pitch'] != OFF and rng.random() < .6:
                src = s[(i - grid) % 16]                  # note groups of 3 / 5 over the 4/4
                s[i] = N(src['pitch'], up=src['up'], down=src['down'], acc=i % grid == 0)
            else:
                ref = s[rng.choice(on)]['pitch'] if on else 0
                k = max(0, min(len(sc) - 1, deg(ref) + rng.choice([-2, -1, 0, 1, 2])))
                s[i] = N(sc[k], acc=rng.random() < .25)
    elif op == 'remove' and len(on) > 1:
        i = rng.choice([i for i in on if i] or on); s[i] = R()
    elif op == 'pitch' and on:
        i = rng.choice([i for i in on if i] or on)
        k = max(0, min(len(sc) - 1, deg(s[i]['pitch']) + rng.choice([-1, 1])))
        s[i]['pitch'] = sc[k]
    elif op == 'octave' and on:
        i = rng.choice(on)
        if counter:
            s[i]['down'] = False; s[i]['up'] = not s[i]['up']
        elif s[i]['up'] or s[i]['down']:
            s[i]['up'] = s[i]['down'] = False
        else:
            s[i]['up' if rng.random() < .6 else 'down'] = True
    elif op == 'slide' and on:
        i = rng.choice(on); s[i]['slide'] = not s[i]['slide']
    elif op == 'accent' and on:
        acc = [i for i in on if s[i]['acc']]
        if acc and len(acc) > 1 + 3 * p / last: s[rng.choice(acc)]['acc'] = False
        grid_on = [i for i in on if i % grid == 0 and not s[i]['acc']]
        cand = grid_on or [i for i in on if not s[i]['acc']]
        if cand: s[rng.choice(cand)]['acc'] = True
    elif op == 'shift' and on:
        i = rng.choice([i for i in on if i] or on)
        j = (i + rng.choice([-1, 1])) % 16
        if s[j]['pitch'] == OFF and j:
            s[j], s[i] = s[i], R()
    if not any(x['acc'] for x in s):
        s[notes(s)[0]]['acc'] = True
    return s

TURNS = ['octave', 'run up', 'fifth', 'gap', 'run down', 'repeat']

def turnaround(s, p, rng, sc, counter=False, start=12, L=16):
    """Bar 4 of a bass phrase: the last beat leads back to the top."""
    s = [dict(x) for x in s]
    for i in range(start, L): s[i] = R()
    kind = TURNS[(p + (3 if counter else 0)) % len(TURNS)]
    fifth = 7 if 7 in sc else sc[len(sc) // 2]
    top = sc[-2] if len(sc) > 1 else 0
    if kind == 'octave':
        s[start] = N(0, up=True, acc=True, slide=True); s[start + 2] = N(0)
    elif kind == 'run up':
        for k, i in enumerate(range(start, L)): s[i] = N(sc[min(len(sc) - 1, len(sc) - (L - start) + k)], slide=k < L - start - 1)
    elif kind == 'fifth':
        s[start] = N(fifth, acc=True); s[start + 2] = N(fifth, slide=True); s[L - 1] = N(0)
    elif kind == 'gap':
        s[start] = N(0, acc=True)
    elif kind == 'run down':
        for k, i in enumerate(range(start, L)): s[i] = N(sc[max(0, len(sc) - 1 - k)], up=counter, slide=True)
    else:
        for i in range(start, L, 2): s[i] = N(top, acc=i == start)
    return s

def bass_variation(s, rng, sc, kind):
    """Bars 2 and 3: one note answered by a neighbour tone, or one accent moved."""
    s = [dict(x) for x in s]
    on = notes(s)
    deg = lambda x: min(range(len(sc)), key=lambda k: abs(sc[k] - x))
    cand = [i for i in on if i] or on
    if kind == 0 and cand:
        i = cand[-1]
        k = max(0, min(len(sc) - 1, deg(s[i]['pitch']) + rng.choice([-1, 1])))
        s[i]['pitch'] = sc[k]
    elif cand:
        i = rng.choice(cand)
        s[i]['acc'] = not s[i]['acc']
        if not any(x['acc'] for x in s): s[on[0]]['acc'] = True
    return s

def trim(s, L):
    return [dict(x) if i < L else R() for i, x in enumerate(s)]

# ------------------------------------------------------------- chains ----
def unique(pats, key, make, retry):
    pt = make()
    for _ in range(60):
        if key(pt) not in pats: return pt
        pt = retry(pt)
    raise RuntimeError('could not make a unique pattern')

def build_drums(cfg, rng):
    order_rng = random.Random(cfg['seed'] * 31 + 7)
    order = ['ch', 'bd', 'sd', 'cp', 'oh', 'rs', 'lt', 'ht', 'cy']
    first, rest = order[:3], order[3:]
    order_rng.shuffle(rest)
    order = first + rest
    seen, out = set(), []
    key = lambda st: tuple(st)
    def emit(st, retry_p):
        st = unique(seen, key, lambda: st, lambda x: drum_mutate(x, retry_p, rng, order, nhits(x) + 1))
        seen.add(key(st)); out.append(dict(len=16, steps=st))
    if cfg['amen']:
        bars = [amen_bar(b) for b in range(4)]
        for p in range(64):
            if p:
                for _ in range(1 if rng.random() < .6 else 2 + (nhits(bars[0]) < drum_target(p, start=17) - 3)):
                    target = drum_target(p, start=17)
                    k = rng.randrange(3)                         # most changes go to all bars,
                    op_bars = range(4) if rng.random() < .7 else [k]   # some to one bar only
                    new = drum_mutate(bars[k], p, rng, order, target, amen=True)
                    added = [n & ~o for o, n in zip(bars[k], new)]
                    removed = [o & ~n for o, n in zip(bars[k], new)]
                    for b in op_bars:                            # bar 4 keeps its own last beat
                        bars[b] = clean([(x | a) & ~r if b != 3 or i < 12 else x
                                         for i, (x, a, r) in enumerate(zip(bars[b], added, removed))])
                    if p > 40 and rng.random() < .5:             # late phrases: rolls into bar 4
                        for i in range(12, 16): bars[3][i] |= B['sd'] | B['rr']
            out_bars = list(bars)
            out_bars[1] = list(bars[1])
            if p == 0: out_bars[1][0] |= B['ac']                 # bar 2 = bar 1 in the score
            else: out_bars[1] = small_variation(bars[1], p, rng, order)
            for b in range(4):
                if len(out) < 255: emit(clean(out_bars[b]), p)
        return out
    G = seed_groove(cfg['groove'])
    for p in range(64):
        if p:
            for _ in range(1 if rng.random() < .6 else 2):
                G = drum_mutate(G, p, rng, order, drum_target(p))
            G = catch_up(G, p, rng, order, drum_target(p))
        bars = [G, small_variation(G, p, rng, order, kind=0), small_variation(G, p, rng, order, kind=1),
                fill(G, p, rng, order)]
        if p % 2 == 0: bars[0] = clean([x | (B['cy'] if i == 0 and 'cy' in unlocked(p, order) else 0) for i, x in enumerate(G)])
        for b in range(4):
            if len(out) < 255: emit(bars[b], p)
    return out

def build_bass(cfg, rng, sc, base):
    """Slots 00-7f: bass line (phrases 0-29 16 steps, 30 = 12 steps, 31 = 15
    steps). Slots 80-fe: counter-line (phrases 0-28 16 steps, 29 = 15 steps,
    30 = 12 steps, 31 = densest, 3 bars)."""
    seen = set()
    pats = []
    key = lambda pt: build_bpat([pt])
    def emit(steps, L, b, retry_fn):
        pt = dict(len=L, base=b, steps=trim(steps, L))
        pt = unique(seen, key, lambda: pt, lambda x: dict(len=L, base=b, steps=trim(retry_fn(x['steps']), L)))
        seen.add(key(pt)); pats.append(pt)
    M = seed_line(rng, sc)
    line_states = []
    for p in range(30):
        if p:
            for _ in range(1 if rng.random() < .6 else 2):
                M = bass_mutate(M, p, rng, sc, line_target(p, 29, 4, 16), 29)
        line_states.append(M)
        bars = [M, bass_variation(M, rng, sc, 0), bass_variation(M, rng, sc, 1), turnaround(M, p, rng, sc)]
        for s in bars:
            emit(s, 16, base, lambda x: bass_mutate(x, p, rng, sc, len(notes(x)), 29))
    for L in (12, 15):                         # polymeter versions of the last line phrase
        bars = [M, bass_variation(M, rng, sc, 0), bass_variation(M, rng, sc, 1), turnaround(M, 31, rng, sc, start=L - 4, L=L)]
        for s in bars:
            s = [dict(x) for x in s]; s[0]['acc'] = True
            emit(s, L, base, lambda x: bass_mutate(x, 29, rng, sc, len(notes(x, L)), 29))
    C = seed_line(rng, sc, counter=True, avoid=notes(line_states[0]))
    for q in range(32):
        partner = line_states[min(29, round(q * 29 / 28))]
        if q:
            n = 1 if rng.random() < .6 else 2
            if q == 31: n = 4
            for _ in range(n):
                C = bass_mutate(C, q, rng, sc, line_target(q, 28, 2, 14) if q < 31 else 16, 28, counter=True, partner=partner)
        if q in (29, 30):
            L = 15 if q == 29 else 12
            bars = [C, bass_variation(C, rng, sc, 0), bass_variation(C, rng, sc, 1), turnaround(C, q, rng, sc, True, L - 4, L)]
        else:
            L = 16
            bars = [C, bass_variation(C, rng, sc, 0), bass_variation(C, rng, sc, 1), turnaround(C, q, rng, sc, True)]
        for s in bars:
            if len(pats) < 255:
                s = [dict(x) for x in s]
                if L < 16: s[0]['acc'] = s[0]['pitch'] != OFF or s[0]['acc']
                emit(s, L, base + 12, lambda x: bass_mutate(x, q, rng, sc, len(notes(x, L)), 28, counter=True))
    return pats

# ------------------------------------------------------------- params ----
# PARM v2 layout: 0 bpm(i16) 2 drive 3 mutes 4 swing | 5 bass1(13) 18 bass2(13)
# 31 drum accent 32 kit(2) 34 duck time | 35 delay time 36 delay fb 37 delay duck
# 38 + 4*ch: level, pan, send, duck   (ch: B1 B2 bd sd hh tm cy rs cp)
MIX = 38
def setup_params(parm, cfg, rng):
    p = bytearray(parm)
    p[0:2] = struct.pack('<h', cfg['bpm']); p[3] = 0; p[4] = cfg['swing']; p[32:34] = cfg['kit']
    p[2] = rng.choice([0x10, 0x20, 0x30]) if cfg['delay'] else 0      # master drive off by default
    p[5] = rng.choice([0, 0, 1]); p[18] = rng.choice([0, 1, 1])         # bass 2 leans towards FM
    lv_pan = [(0xa0, 0x70), (0x98, 0x90), (0xff, 0x80), (0xdf, 0x80), (0xf0, 0x90),
              (0xc0, 0x70), (0xc0, 0x90), (0xb0, 0x80), (0xc0, 0x80)]
    for ch, (lv, pan) in enumerate(lv_pan):
        p[MIX + 4 * ch] = lv; p[MIX + 4 * ch + 1] = pan; p[MIX + 4 * ch + 2] = 0
    if cfg['delay']:
        p[35] = rng.choice([0x20, 0x30, 0x40, 0x60])      # 2, 3, 4 or 6 steps
        p[36] = rng.choice([0x40, 0x50, 0x60])            # 25-37% feedback: short tail
        for ch in rng.sample([1, 7, 8, 5], 2):            # bass2, rs, cp, toms
            p[MIX + 4 * ch + 2] = rng.choice([0x40, 0x50, 0x60, 0x70])
    else:
        p[35], p[36] = 0x30, 0x40                          # ready if you turn a send up
    return p

def evolving_snapshots(base, n, rng):
    """One snapshot per song; the synth sound drifts a little from song to
    song instead of jumping."""
    p = bytearray(base)
    vals = {off: rng.uniform(lo, hi) for off, lo, hi in
            [(o + k, lo, hi) for o in (5, 18) for k, lo, hi in
             ((1, .35, .55), (3, .35, .6), (5, .2, .5), (7, 0, .15), (9, .25, .5), (11, .5, .8))]}
    lim = {1: (.2, .8), 3: (.2, .95), 5: (.1, .9), 7: (0, .45), 9: (.15, .85), 11: (.3, 1)}
    out = []
    for k in range(n):
        if k:
            for off in vals:
                lo, hi = lim[(off - 5) % 13]
                drift = rng.uniform(-.05, .07)            # slowly opening up
                vals[off] = max(lo, min(hi, vals[off] + drift))
        for off, v in vals.items():
            p[off:off + 2] = struct.pack('<H', int(0xffff * v))
        p[31] = min(0xd0, 0x40 + k * 5)                   # drum accents get stronger
        out.append(bytes(p))
    return out

# -------------------------------------------------------------- build ----
SONGS = 28
POLY_SONGS = [   # name, bass-1 phrase, bass-2 phrase, drum phrases
    ('3 against 4: bass 1 in 12 steps', 30, 28, (60, 61)),
    ('5 against 4: bass 1 in 15, bass 2 in 12 steps', 31, 30, (61, 62)),
    ('4 against 5: bass 1 in 12, bass 2 in 15 steps', 30, 29, (62, 63)),
]

def build_project(template, cfg):
    rng = random.Random(cfg['seed'])
    sc = SCALES[cfg['scale']]
    base = base_for(cfg['root'])
    chunks = read_chunks(template)
    C = {t: (v, p) for t, v, p in chunks}
    assert C['BPAT'][0] == 1 and C['DPAT'][0] == 1 and C['PARM'][0] == 2 and C['SNAP'][0] == 2

    dpats = build_drums(cfg, rng)
    bpats = build_bass(cfg, rng, sc, base)
    assert len(dpats) == 255 and len(bpats) == 255

    arr = [bytearray([0xff] * 256) for _ in range(3)]
    songs = []
    dslot = lambda ph, b: min(254, ph * 4 + b)
    for k in range(SONGS):
        r = k * 9
        if k < SONGS - len(POLY_SONGS):
            n = SONGS - len(POLY_SONGS) - 1
            dp = round(k * 59 / n)
            lp = round(k * 28 / n)
            cp = round(k * 27 / n)
            if cfg['amen'] and k == 0: dp = 0
            rows = [(lp * 4 + j % 4 + (4 if j >= 4 else 0), 0x80 + cp * 4 + j % 4 + (4 if j >= 4 else 0),
                     dslot(dp + (j >= 4), j % 4)) for j in range(8)]
            name = 'song'
        else:
            name, lp, cp, dps = POLY_SONGS[k - (SONGS - len(POLY_SONGS))]
            rows = [(lp * 4 + j % 4, 0x80 + cp * 4 + j % 4, dslot(dps[j >= 4], j % 4)) for j in range(8)]
            if dps[1] == 63: rows[7] = (rows[7][0], rows[7][1], dslot(62, 3))   # phrase 63 has no 4th bar
        for j, row in enumerate(rows):
            for col in range(3): arr[col][r + j] = row[col]
        songs.append((r, name, rows))

    parm = setup_params(C['PARM'][1], cfg, random.Random(cfg['seed'] * 7 + 1))
    snap = bytearray(C['SNAP'][1])
    for i in range(256): snap[i * 75] = 0
    for (r, _, _), sp in zip(songs, evolving_snapshots(parm, len(songs), rng)):
        snap[r * 75] = 1
        snap[r * 75 + 1:r * 75 + 75] = sp
    parm[31] = 0x40                               # gentle drum accents, as in song 1

    out = []
    for t, v, p in chunks:
        p = {'BPAT': build_bpat(bpats), 'DPAT': build_dpat(dpats), 'ARR1': bytes(arr[0]),
             'ARR2': bytes(arr[1]), 'ARR3': bytes(arr[2]), 'PARM': bytes(parm), 'SNAP': bytes(snap),
             'ARRS': bytes([0, 0])}.get(t, p)
        out.append((t, v, p))
    data = write_chunks(out)
    assert len(data) == len(template)
    return data, bpats, dpats, songs

def describe(cfg):
    return (f"{NOTE[cfg['root']]} {cfg['scale']}, {cfg['bpm']} bpm, kit {cfg['kit'].decode()}, {cfg['groove']} groove"
            + (f", swing {cfg['swing']:02x}" if cfg['swing'] else '')
            + (', echo + drive on' if cfg['delay'] else '')
            + (', AMEN BREAK project' if cfg['amen'] else ''))

def write_catalog(path, n, cfg, bpats, dpats, songs):
    with open(path, 'w') as f:
        f.write(f'Pocket Acid project {n:02x}: {describe(cfg)}\n')
        f.write(f'scale notes: {" ".join(NOTE[(cfg["root"] + x) % 12] for x in SCALES[cfg["scale"]][:-1])}\n\n')
        f.write('Every 4 slots form a 4-bar phrase: groove, small change, small change, fill/turnaround.\n')
        f.write('Each phrase is the previous one with 1-2 changes. Drums 00-fe, bass line 00-7f (bass 1),\n')
        f.write('counter-line 80-fe (bass 2). Accent/note groups of 3, then 5, appear mid-chain.\n\n')
        f.write('=== SONGS (8 rows each; press start on the first row) ===\n')
        for r, name, rows in songs:
            f.write(f'  rows {r:02x}-{r + 7:02x}  {name if name != "song" else ""}\n')
            f.write('      bass1 ' + ' '.join(f'{x:02x}' for x, _, _ in rows) + '   bass2 ' +
                    ' '.join(f'{y:02x}' for _, y, _ in rows) + '   drums ' + ' '.join(f'{z:02x}' for _, _, z in rows) + '\n')
        f.write('\n=== BASS PATTERNS (note, / = slide, * = accent) ===\n')
        for i, pt in enumerate(bpats):
            tag = '' if i % 4 else ('   <- phrase ' + str(i // 4 if i < 0x80 else (i - 0x80) // 4) + (' (counter)' if i >= 0x80 else ''))
            f.write(f'{i:02x} len{pt["len"]:2} {bass_str(pt)}{tag}\n')
        f.write('\n=== DRUM PATTERNS ===\n')
        for i, pt in enumerate(dpats):
            f.write(f'{i:02x} len{pt["len"]:2}{"   <- phrase " + str(i // 4) if i % 4 == 0 else ""}\n{drum_str(pt)}\n')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('outdir')
    ap.add_argument('--projects', default='0-255', help='range of project numbers (decimal), e.g. 0-255 or 136-136')
    ap.add_argument('--template', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'base.sav'))
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.projects.split('-'))
    template = open(a.template, 'rb').read()
    os.makedirs(os.path.join(a.outdir, 'conf'), exist_ok=True)
    os.makedirs(os.path.join(a.outdir, 'catalogs'), exist_ok=True)
    index = []
    for n in range(lo, hi + 1):
        cfg = project_settings(n)
        data, bp, dp, songs = build_project(template, cfg)
        open(os.path.join(a.outdir, 'conf', f'project{n:02x}.sav'), 'wb').write(data)
        write_catalog(os.path.join(a.outdir, 'catalogs', f'project{n:02x}.txt'), n, cfg, bp, dp, songs)
        index.append(f'{n:02x}  {describe(cfg)}')
    with open(os.path.join(a.outdir, 'catalogs', '00-INDEX.txt'), 'w') as f:
        f.write('Pocket Acid projects (generated, v4)\n\n'
                'Each project: 25 evolving 8-row songs + 3 polymeter songs. Start playback on a song\'s first row.\n\n'
                + '\n'.join(index) + '\n')

if __name__ == '__main__':
    main()
