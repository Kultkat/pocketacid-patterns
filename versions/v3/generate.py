"""Fill Pocket Acid projects (v3): all 255 bass + 255 drum patterns, an
arrangement of song sections and single-row polyrhythm loops, and a sound
snapshot at the start of each section.

* Banks of 16 slots share a style (row 0x = bank 0, 1x = bank 1, ...).
* Density rises with the slot number (00 = 1 note / 2 drum hits ... fe =
  16 notes / dense drums), with many more minimal slots than before.
* Banks 1x and ex hold odd-length patterns (8-15 steps) for polymeter
  overlays; banks 6x and cx are cross-rhythms inside 16 steps
  (note groups of 3/5/6/7 against accents of 4/3/...).
* Delay is off (no sends) in 7 of 8 projects; the 8th uses a short echo.
* All patterns of a project share base note + scale -> always in key.

usage:
  python3 generate.py OUTDIR [--projects 0-255] [--template templates/base.sav]

Output: OUTDIR/conf/projectXX.sav (copy to ports/pocketacid/conf/ on the
console) and OUTDIR/catalogs/projectXX.txt (human-readable pattern lists).
"""
import argparse, random, struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pasave import read_chunks, write_chunks, build_bpat, build_dpat, bass_str, drum_str, DRUMS, NOTE
import amen

# All offsets in semitones above the base note; the editor shows 0..12.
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

def project_settings(p):
    """Deterministic per-project variety. Every other project is in D (the
    user's favourite); the rest walk the circle of fifths."""
    names = list(SCALES)
    if p == 0:
        cfg = dict(seed=0, root=0, scale='minor', bpm=128, kit=b'R6', swing=0)
    else:
        rng = random.Random(1000 + p)
        cfg = dict(seed=p, root=2 if p % 2 else (7 * (p // 2)) % 12,
                   scale=names[(p - 1) % len(names)],
                   bpm=rng.choice([92, 100, 108, 115, 120, 124, 126, 128, 130, 132, 135, 138, 140, 145, 150]),
                   kit=KITS[p % len(KITS)], swing=rng.choice([0, 0, 0, 0x10, 0x20, 0x30]))
    cfg['delay'] = p % 8 == 7          # 32 of 256 projects keep a (short) echo and some drive
    cfg['amen'] = False
    if p == 0x88:                      # the Amen break project
        cfg.update(root=2, scale='minor', bpm=165, kit=b'R7', swing=0, delay=False, amen=True)
    return cfg

def base_for(root):
    return 45 + (root - 9) % 12            # A2 .. G#3, D -> 50

def density(slot):
    return (slot / 254) ** 1.7             # many minimal slots, steep rise at the top

# ---------------------------------------------------------------- bass ----
OFF = 0xf
def N(p, up=False, down=False, slide=False, acc=False):
    return dict(pitch=p, up=up, down=down, slide=slide, acc=acc)
def R():
    return N(OFF)

def euclid(k, n, rot=0):
    pat = [((i * k) % n) < k for i in range(n)]      # evenly spread k hits over n steps
    rot %= n
    return pat[-rot:] + pat[:-rot] if rot else pat

BASS_POLY_LENS = [12, 15, 10, 14, 9, 8, 12, 15, 10, 14, 9, 8, 12, 15, 10, 14]
CROSS34 = [(3, 4), (4, 3), (3, 8), (6, 4), (4, 6), (3, 2), (2, 3), (6, 8)]
CROSS567 = [(5, 4), (4, 5), (5, 6), (6, 5), (7, 4), (4, 7), (7, 8), (8, 7),
            (5, 3), (3, 5), (7, 3), (3, 7), (5, 8), (8, 5), (7, 6), (6, 7)]

BASS_BANKS = [
    ('pulse',      'minimal root pulses'),
    ('poly-min',   'ODD LENGTHS 8-15 steps, minimal: loop against 16-step drums'),
    ('acid',       'classic acid: slides + accents'),
    ('riff',       'riffs from repeated motifs'),
    ('melodic',    'stepwise scale lines'),
    ('dub',        'long slides, space'),
    ('cross 3:4',  'notes every 3 vs accents every 4 (and turned around)'),
    ('offbeat',    'syncopated / offbeat notes'),
    ('high',       'high counter-lines (+ octave) - try as bass 2'),
    ('sub',        'low sub lines (- octave) - try as bass 1'),
    ('octjump',    'octave jumpers using + and - modifiers'),
    ('arp',        'chord arpeggios'),
    ('cross 5:6:7', 'note groups of 5/6/7 vs accents of 3/4/8'),
    ('slidechain', 'legato slide chains'),
    ('poly-dense', 'ODD LENGTHS 8-15 steps, dense'),
    ('wild',       'everything, all modifiers - fe is all 16 notes'),
]

def gen_bass_free(style, v, rng, sc):
    """Free-style 16-step patterns; density is fitted afterwards."""
    strong = [0, 0, 0, 7 if 7 in sc else sc[len(sc) // 2], 12]
    pick = lambda: rng.choice(sc)
    s = [R() for _ in range(16)]
    if style == 'pulse':
        rhythm = euclid(rng.choice([2, 3, 4, 5, 8]), 16, rng.randrange(4))
        for i in range(16):
            if rhythm[i]:
                s[i] = N(rng.choice(strong) if i % 4 == 0 else rng.choice([0, 0, 12, pick()]),
                         acc=rng.random() < .4)
    elif style == 'acid':
        for i in range(16):
            if rng.random() < .6:
                s[i] = N(pick(), up=rng.random() < .22, down=rng.random() < .1,
                         slide=rng.random() < .3, acc=rng.random() < .33)
    elif style == 'riff':
        mlen = rng.choice([3, 4, 4, 6, 8])
        motif = [N(pick(), acc=rng.random() < .35, slide=rng.random() < .2)
                 if rng.random() < .6 else R() for _ in range(mlen)]
        motif[0] = N(0, acc=True)
        for i in range(16):
            m = dict(motif[i % mlen])
            if i >= 12 and m['pitch'] != OFF and rng.random() < .5:
                m['pitch'] = pick()
            s[i] = m
    elif style == 'melodic':
        idx = 0
        for i in range(16):
            if rng.random() < .55:
                idx = max(0, min(len(sc) - 1, idx + rng.choice([-2, -1, -1, 1, 1, 2])))
                s[i] = N(sc[idx], slide=rng.random() < .2, acc=i % 4 == 0 and rng.random() < .6)
    elif style == 'dub':
        s[0] = N(0, down=rng.random() < .5, slide=True)
        for h in rng.sample(range(1, 16), rng.randint(2, 5)):
            s[h] = N(rng.choice(strong + [pick()]), slide=rng.random() < .6, acc=rng.random() < .3)
    elif style == 'offbeat':
        for i in range(16):
            if (i % 2 == 1 and rng.random() < .7) or (i % 4 == 2 and rng.random() < .5):
                s[i] = N(rng.choice(strong + [pick()]), acc=rng.random() < .35,
                         up=rng.random() < .15, slide=rng.random() < .15)
    elif style == 'high':
        for i in range(16):
            if rng.random() < .5:
                s[i] = N(pick(), up=True, slide=rng.random() < .3, acc=rng.random() < .3)
    elif style == 'sub':
        r = euclid(rng.choice([3, 4, 5, 6, 8]), 16, rng.randrange(3))
        for i in range(16):
            if r[i]:
                s[i] = N(rng.choice(strong + [pick()]), down=True,
                         slide=rng.random() < .25, acc=rng.random() < .25)
    elif style == 'octjump':
        mode = v % 4
        for i in range(16):
            if mode == 0 or (mode == 1 and i % 2 == 0) or (mode >= 2 and rng.random() < .6):
                p = 0 if rng.random() < .7 else rng.choice(sc[:5])
                up = (i % 2 == 1) if mode != 3 else rng.random() < .4
                s[i] = N(p, up=up, down=(not up) and rng.random() < .3,
                         acc=rng.random() < .3, slide=rng.random() < .12)
    elif style == 'arp':
        chord = [c for c in (0, 3, 4, 7, 10, 11, 12) if c in sc] or sc
        if v % 3 == 1: chord = chord[::-1]
        if v % 3 == 2: chord = chord + chord[-2:0:-1]
        k = 0
        for i in range(0, 16, rng.choice([1, 1, 2])):
            s[i] = N(chord[k % len(chord)], up=(k // len(chord)) % 2 == 1 and rng.random() < .6,
                     acc=i % 4 == 0, slide=rng.random() < .15)
            k += 1
    elif style == 'slidechain':
        idx = rng.randrange(len(sc))
        for i in range(rng.randrange(4), 16):
            if rng.random() < .75:
                idx = max(0, min(len(sc) - 1, idx + rng.choice([-1, 1, 2, -2, 0])))
                s[i] = N(sc[idx], slide=rng.random() < .7, acc=rng.random() < .2, up=rng.random() < .1)
    else:  # wild
        for i in range(16):
            if rng.random() < .65:
                up = rng.random() < .3
                s[i] = N(pick(), up=up, down=(not up) and rng.random() < .25,
                         slide=rng.random() < .35, acc=rng.random() < .4)
    return s

def fit_bass(s, target, L, style, rng, sc, d):
    """Add/remove notes until the count matches the target, keeping them spread
    over the whole pattern. Step 0 is never removed."""
    s = [dict(x) for x in s]
    on = lambda: [i for i in range(L) if s[i]['pitch'] != OFF]
    half = lambda i: 0 if i < L / 2 else 1
    while len(on()) > target:
        act = on()
        cnt = [sum(1 for i in act if half(i) == h) for h in (0, 1)]
        heavy = 0 if cnt[0] >= cnt[1] else 1
        cands = [i for i in act if half(i) == heavy and i != 0] or [i for i in act if i != 0] or act
        cands.sort(key=lambda i: (s[i]['acc'], i % 4 == 0, rng.random()))
        s[cands[0]] = R()
    existing = [s[i]['pitch'] for i in on()] or [0]
    while len(on()) < target:
        act = on()
        cnt = [sum(1 for i in act if half(i) == h) for h in (0, 1)]
        light = 0 if cnt[0] <= cnt[1] else 1
        free = [i for i in range(L) if s[i]['pitch'] == OFF and half(i) == light] or \
               [i for i in range(L) if s[i]['pitch'] == OFF]
        i = rng.choice(free)
        p = rng.choice(existing) if rng.random() < .6 else rng.choice(sc)
        up = style == 'high' or rng.random() < .08 + .2 * d
        down = style == 'sub' or ((not up) and rng.random() < .05 + .1 * d)
        s[i] = N(p, up=up, down=down, slide=rng.random() < .1 + .3 * d, acc=rng.random() < .15 + .35 * d)
    if not any(x['acc'] for x in s[:L]):            # every pattern gets at least one accent
        s[on()[0]]['acc'] = True
    return s

def gen_bass_cross(pairs, v, rng, sc, target):
    """Cross-rhythm in 16 steps: a note cell repeating every c steps against an
    accent grid every a steps. Picks the layer setup closest to the target."""
    c, a = pairs[v % len(pairs)]
    best = None
    for k in range(1, c + 1):
        cellpos = [0] + sorted(rng.sample(range(1, c), k - 1))
        P = {i for i in range(16) if i % c in cellpos}
        A = {i for i in range(16) if i % a == 0}
        for mode in ('layer', 'on-notes'):
            pos = P | A if mode == 'layer' else P
            acc = A if mode == 'layer' else (P & A or {0})
            score = abs(len(pos) - target) + (0 if mode == 'layer' else .5) + rng.random() * .3
            if best is None or score < best[0]:
                best = (score, cellpos, pos, acc, P)
    _, cellpos, pos, acc, P = best
    strong = [0, 0, 7 if 7 in sc else 5, 12, rng.choice(sc)]
    cellp = {j: (rng.choice(strong) if j == 0 else rng.choice(sc)) for j in cellpos}
    cellup = {j: rng.random() < .2 for j in cellpos}
    cellslide = {j: rng.random() < .25 for j in cellpos}
    acc_p, acc_up = rng.choice([0, 0, 7 if 7 in sc else 0, 12]), rng.random() < .5
    s = [R() for _ in range(16)]
    for i in sorted(pos):
        if i in P:
            s[i] = N(cellp[i % c], up=cellup[i % c], slide=cellslide[i % c], acc=i in acc)
        else:   # accent-layer note: its own voice
            s[i] = N(acc_p, up=acc_up, acc=True)
    return s, f'{c} vs {a}'

def gen_bass_poly(L, rng, sc, target, d):
    """Odd-length loop; step 0 always accented so the cycle is audible."""
    k = max(2, min(L, target))
    others = set(rng.sample(range(1, L), k - 1))
    rhythm = [i == 0 or i in others for i in range(L)]
    sub = 3 if L % 3 == 0 else (5 if L % 5 == 0 else (7 if L % 7 == 0 else 4))
    s = [R() for _ in range(16)]
    for i in range(L):
        if rhythm[i]:
            s[i] = N(rng.choice([0, 0, 12]) if i == 0 else rng.choice(sc), acc=(i == 0) or (i % sub == 0 and rng.random() < .5),
                     slide=rng.random() < .25, up=i and rng.random() < .1 + .2 * d)
    return s

def gen_bass(slot, rng, sc):
    bank, v = divmod(slot, 16)
    style = BASS_BANKS[bank][0]
    d = density(slot)
    target = max(1, round(1 + 15 * d))
    if style in ('poly-min', 'poly-dense'):
        L = BASS_POLY_LENS[v]
        tL = max(2, round(target * L / 16))
        return L, fit_bass(gen_bass_poly(L, rng, sc, tL, d), tL, L, style, rng, sc, d)
    if style == 'cross 3:4':
        return 16, gen_bass_cross(CROSS34, v, rng, sc, target)[0]
    if style == 'cross 5:6:7':
        return 16, gen_bass_cross(CROSS567, v, rng, sc, target)[0]
    return 16, fit_bass(gen_bass_free(style, v, rng, sc), target, 16, style, rng, sc, d)

# --------------------------------------------------------------- drums ----
B = {d: 1 << i for i, d in enumerate(DRUMS)}
INST = DRUMS[:9]
DRUM_POLY_LENS = [12, 15, 14, 10, 12, 15, 14, 10, 12, 15, 14, 10, 12, 15, 14, 12]

DRUM_BANKS = [
    ('house',     'four-on-floor, offbeat hats, clap on 2+4'),
    ('poly-min',  'ODD LENGTHS 10-15 steps, minimal'),
    ('techno',    'kick + open-hat offbeats, rimshot, accents'),
    ('acidhats',  '16th hats with accent grooves'),
    ('toms',      'interlocking low/high tom grooves'),
    ('clap',      'clap-led syncopations'),
    ('cross 3:4', 'kick/accent grid of 4 vs percussion every 3 (and turned around)'),
    ('cymbal',    'cymbal rides & crashes'),
    ('retrig',    'retrigger rolls (..)'),
    ('halftime',  'half-time feels'),
    ('electro',   'syncopated kick, snare backbeat, toms'),
    ('fills',     'fills: tom & snare rolls (section ends)'),
    ('cross 5:6:7', 'kick/accent grid vs percussion every 5/6/7'),
    ('busy',      'full kit, all instruments'),
    ('poly-dense', 'ODD LENGTHS 10-15 steps, dense'),
    ('berserk',   'everything - fe goes berserk'),
]

def place(st, inst, mask, prob=1.0, rng=None):
    for i, on in enumerate(mask):
        if on and (rng is None or rng.random() < prob):
            st[i] |= B[inst]

def at(*idx):
    m = [False] * 16
    for i in idx: m[i % 16] = True
    return m

def every(n, off=0, L=16):
    return [i < L and i % n == off % n for i in range(16)]

def gen_drum_free(style, v, rng):
    st = [0] * 16
    four = at(0, 4, 8, 12); back = at(4, 12); offb = at(2, 6, 10, 14)
    E = lambda k, r=None: euclid(k, 16, rng.randrange(16) if r is None else r)
    if style == 'house':
        place(st, 'bd', four); place(st, 'cp', back)
        place(st, 'ch' if v % 2 else 'oh', offb); place(st, 'ht', E(rng.randint(1, 3)), .9, rng)
        place(st, 'ac', four if v % 4 < 2 else back)
    elif style == 'techno':
        place(st, 'bd', four); place(st, 'oh', offb)
        place(st, 'rs', E(rng.choice([3, 5, 7]))); place(st, 'ac', E(rng.choice([2, 3, 4])))
        if v % 4 == 0: place(st, 'cy', at(0))
    elif style == 'acidhats':
        place(st, 'bd', four); place(st, 'ch', [True] * 16, .7, rng)
        place(st, 'ac', E(rng.choice([3, 4, 5, 6, 7]))); place(st, 'oh', E(rng.choice([1, 2])))
    elif style == 'toms':
        place(st, 'bd', at(0, 8) if v % 2 else four)
        lt = E(rng.choice([3, 5])); ht = E(rng.choice([3, 5, 7]))
        place(st, 'lt', lt); place(st, 'ht', [h and not l for h, l in zip(ht, lt)]); place(st, 'ac', E(3))
    elif style == 'clap':
        place(st, 'bd', four if v % 2 == 0 else E(5, 0))
        place(st, 'cp', E(rng.choice([2, 3, 4, 5, 6]))); place(st, 'ch', offb); place(st, 'ac', back)
    elif style == 'cymbal':
        place(st, 'bd', four); place(st, 'cy', at(0))
        place(st, 'cy', at(*range(0, 16, rng.choice([2, 4]))), .7, rng)
        place(st, 'sd' if v % 2 else 'cp', back); place(st, 'ac', at(0))
    elif style == 'retrig':
        place(st, 'bd', four); place(st, 'rr', E(rng.choice([2, 3, 4, 5])))
        place(st, 'sd' if v % 2 else 'cp', back); place(st, 'ac', E(3))
    elif style == 'halftime':
        place(st, 'bd', at(0, rng.choice([6, 7, 10, 11]))); place(st, 'sd', at(8))
        place(st, 'ch', at(*range(0, 16, 2))); place(st, 'ac', at(8))
    elif style == 'electro':
        place(st, 'bd', E(rng.choice([3, 4, 5]), 0)); place(st, 'sd', back)
        place(st, 'ch', at(*range(0, 16, 2))); place(st, 'ht', E(rng.choice([2, 3])))
        place(st, 'lt', E(2), .7, rng); place(st, 'ac', back)
    elif style == 'fills':
        place(st, 'bd', at(0, 4))
        inst = ['sd', 'lt', 'ht', 'cp'][v % 4]
        start = rng.choice([8, 10, 12])
        for i in range(start, 16):
            st[i] |= B[rng.choice([inst, inst, 'lt', 'ht', 'sd'])]
        place(st, 'rr', at(*range(start, 16)), .4, rng); place(st, 'ac', at(*range(start + 2, 16, 2)))
        if v % 2: place(st, 'cy', at(15))
    elif style == 'busy':
        place(st, 'bd', four); place(st, 'sd', back); place(st, 'ch', [True] * 16, .6, rng)
        place(st, 'oh', at(14)); place(st, 'lt', E(2)); place(st, 'ht', E(3)); place(st, 'rs', E(3))
        place(st, 'cy', at(0), .5, rng); place(st, 'cp', back, .5, rng); place(st, 'ac', E(5)); place(st, 'rr', E(1))
    else:  # berserk
        for i in range(16):
            for inst in DRUMS:
                if rng.random() < {'bd': .3, 'ch': .4, 'ac': .2, 'rr': .1}.get(inst, .15):
                    st[i] |= B[inst]
    return st

def drum_targets(slot, L=16):
    d = density(slot)
    f = L / 16
    return (max(2, round((2 + 73 * d) * f)), max(1, round((1 + 8 * d ** .7) * f)), round(7 * d * f))

def fit_drums(st, slot, rng, L=16, keep=()):
    """Match instrument hits / accents / retriggers to the slot's density,
    within the first L steps. Cells in `keep` are never removed."""
    st = list(st)
    hits, accs, rrs = drum_targets(slot, L)
    cells = lambda names: [(i, n) for i in range(L) for n in names if st[i] & B[n]]
    def adjust(names, target, weights):
        cur = [c for c in cells(names) if c not in keep]
        rng.shuffle(cur)
        cur.sort(key=lambda c: c[0] == 0 and c[1] == 'bd')
        while len(cells(names)) > target and cur:
            i, n = cur.pop(0); st[i] &= ~B[n]
        free = [(i, n) for i in range(L) for n in names if not st[i] & B[n]]
        while len(cells(names)) < target and free:
            k = rng.choices(range(len(free)), [weights(i, n) for i, n in free])[0]
            i, n = free.pop(k); st[i] |= B[n]
    present = {n for i in range(L) for n in INST if st[i] & B[n]}
    def w_inst(i, n):
        w = 4 if n in present else 1
        if n == 'bd': w *= 3 if i % 4 == 0 else (1 if i % 2 == 0 else .25)
        if n in ('sd', 'cp'): w *= 4 if i in (4, 12) else (1 if i % 2 == 0 else .4)
        if n == 'ch': w *= 2
        return w
    adjust(INST, hits, w_inst)
    hit = lambda i: st[i] & 0x1ff
    adjust(['ac'], accs, lambda i, n: 3 if st[i] & (B['bd'] | B['sd'] | B['cp']) else (1 if hit(i) else 1e-6))
    adjust(['rr'], rrs, lambda i, n: 1 if hit(i) else 1e-6)
    return st

def gen_drum_cross(pairs, v, rng, slot):
    """Layered cross-rhythm: kick+accent on an a-grid against percussion on a
    c-grid; more layers are added until the slot's density is reached."""
    c, a = pairs[v % len(pairs)]
    hits = drum_targets(slot)[0]
    perc = rng.sample(['ht', 'rs', 'cp', 'lt', 'cy', 'oh'], 3)
    c2 = rng.choice([x for x in (3, 5, 6, 7) if x != c])
    st = [0] * 16
    place(st, 'bd', every(a)); place(st, 'ac', every(a))
    layers = [
        lambda: place(st, perc[0], every(c, rng.randrange(1, c) if c > 1 else 0)),
        lambda: place(st, 'ch', every(2, 1)),
        lambda: place(st, perc[1], every(c2, 1)),
        lambda: place(st, 'rr', every(c * 2, 0)),
        lambda: place(st, 'sd', at(4, 12)),
        lambda: place(st, perc[2], every(c, c // 2)),
        lambda: place(st, 'ch', [True] * 16),
        lambda: place(st, 'oh', every(4, 2)),
    ]
    count = lambda: sum(bin(x & 0x1ff).count('1') for x in st)
    for layer in layers:
        if count() >= hits: break
        layer()
    if count() < hits:      # top up without touching the cross-rhythm skeleton
        keep = {(i, n) for i in range(16) for n in DRUMS if st[i] & B[n]}
        st = fit_drums(st, slot, rng, 16, keep=keep)
    return st

def gen_drum_poly(L, rng, slot):
    """Odd-length drum loop: beat unit 3 (12/15) or 2 (10/14), accented downbeat."""
    st = [0] * 16
    u = 3 if L % 3 == 0 else 2
    st[0] |= B['bd'] | B['ac']
    for i in range(u, L, u):
        if rng.random() < .5: st[i] |= B[rng.choice(['bd', 'ch', 'rs', 'ht'])]
    return fit_drums(st, slot, rng, L, keep={(0, 'bd'), (0, 'ac')})

def gen_drum(slot, rng, cfg):
    if cfg.get('amen'):
        L, st = amen.gen_amen(slot, rng, cfg['seed'], density, DRUM_POLY_LENS)
    else:
        L, st = _gen_drum(slot, rng)
    st = [x if x & 0x1ff else 0 for x in st]          # no accent/retrigger on empty steps
    if not any(x & B['ac'] for x in st):
        first = next(i for i in range(L) if st[i])
        st[first] |= B['ac']
    return L, st

def _gen_drum(slot, rng):
    bank, v = divmod(slot, 16)
    style = DRUM_BANKS[bank][0]
    if style in ('poly-min', 'poly-dense'):
        L = DRUM_POLY_LENS[v]
        return L, gen_drum_poly(L, rng, slot)
    if style == 'cross 3:4':
        return 16, gen_drum_cross(CROSS34, v, rng, slot)
    if style == 'cross 5:6:7':
        return 16, gen_drum_cross(CROSS567, v, rng, slot)
    return 16, fit_drums(gen_drum_free(style, v, rng), slot, rng)

# ------------------------------------------------------------- params ----
# PARM v2 layout: 0 bpm(i16) 2 drive 3 mutes 4 swing | 5 bass1(13) 18 bass2(13)
# 31 drum accent 32 kit(2) 34 duck time | 35 delay time 36 delay fb 37 delay duck
# 38 + 4*ch: level, pan, send, duck   (ch: B1 B2 bd sd hh tm cy rs cp)
MIX = 38
def setup_params(parm, cfg, rng):
    p = bytearray(parm)
    p[0:2] = struct.pack('<h', cfg['bpm']); p[3] = 0; p[4] = cfg['swing']; p[32:34] = cfg['kit']
    p[2] = rng.choice([0x10, 0x20, 0x30]) if cfg['delay'] else 0      # master drive off by default
    for off in (5, 18):
        p[off] = rng.choice([0, 0, 1])
    lv_pan = [(0xa0, 0x70), (0xa0, 0x90), (0xff, 0x80), (0xdf, 0x80), (0xf0, 0x90),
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

def snapshot_params(base, rng, cfg):
    p = bytearray(base)
    def f(lo, hi): return struct.pack('<H', int(0xffff * rng.uniform(lo, hi)))
    for off in (5, 18):
        p[off] = rng.choice([0, 0, 1])
        p[off+1:off+3]  = f(.25, .75)   # timbre
        p[off+3:off+5]  = f(.30, .90)   # env mod
        p[off+5:off+7]  = f(.15, .85)   # resonance
        p[off+7:off+9]  = f(.00, .40)   # feedback (synth, not the echo)
        p[off+9:off+11] = f(.15, .80)   # decay
        p[off+11:off+13] = f(.40, 1.0)  # accent
    p[31] = rng.choice([0x40, 0x80, 0xaf, 0xd0])
    p[32:34] = rng.choice(KITS) if rng.random() < .25 else cfg['kit']
    if cfg['delay']:
        for ch in range(9):
            if p[MIX + 4 * ch + 2]:
                p[MIX + 4 * ch + 2] = rng.choice([0x30, 0x40, 0x50, 0x60, 0x70])
    return bytes(p)

def mutate_bass(s, L, rng, sc, n):
    """Small edits that keep the note count: move a note, change its pitch,
    or toggle a modifier. Used only when a pattern came out as a duplicate."""
    s = [dict(x) for x in s]
    for _ in range(n):
        on = [i for i in range(L) if s[i]['pitch'] != OFF]
        free = [i for i in range(L) if s[i]['pitch'] == OFF]
        i = rng.choice([x for x in on if x] or on)
        m = rng.randrange(4)
        if m == 0 and free and i:
            j = rng.choice(free); s[j], s[i] = s[i], R()
        elif m == 1:
            s[i]['pitch'] = rng.choice(sc)
        elif m == 2:
            s[i]['slide'] = not s[i]['slide']
        else:
            s[i]['up'] = not s[i]['up']; s[i]['down'] = False
    return s

def mutate_drum(st, L, rng, n):
    st = list(st)
    for _ in range(n):
        hits = [(i, k) for i in range(L) for k in range(9) if st[i] >> k & 1 and (i, k) != (0, 0)]
        if not hits: break
        i, k = rng.choice(hits)
        j, k2 = rng.randrange(L), rng.randrange(9)
        if not st[j] >> k2 & 1:
            st[i] &= ~(1 << k); st[j] |= 1 << k2
            if not st[i] & 0x1ff: st[i] = 0
    return st

# --------------------------------------------------------------- build ----
OVERLAYS = [   # name, bass1 len, bass2 len, drum len
    ('3 against 4', 12, 12, 16),
    ('4 against 5', 12, 12, 15),
    ('5 against 6', 10, 10, 12),
    ('3 against 4 against 5', 9, 12, 15),
    ('7 against 8', 14, 14, 16),
    ('4 against 3', 16, 16, 12),
    ('6 against 7', 12, 12, 14),
    ('2 against 3', 8, 8, 12),
    ('5 against 4', 15, 15, 12),
    ('3 against 5', 9, 9, 15),
    ('5 against 8', 10, 10, 16),
    ('3 against 4, bass 2 straight', 12, 16, 16),
    ('5 against 7', 10, 10, 14),
    ('7 against 6', 14, 14, 12),
]
GROUPS = 28   # each: 4-row song section, blank, overlay, blank, overlay, blank = 9 rows

def build_project(template, cfg):
    rng = random.Random(cfg['seed'])
    sc = SCALES[cfg['scale']]
    base = base_for(cfg['root'])
    chunks = read_chunks(template)
    C = {t: (v, p) for t, v, p in chunks}
    assert C['BPAT'][0] == 1 and C['DPAT'][0] == 1 and C['PARM'][0] == 2 and C['SNAP'][0] == 2

    bpats, seen = [], set()
    for slot in range(255):
        for attempt in range(400):
            L, s = gen_bass(slot, rng, sc)
            if attempt >= 20:
                s = mutate_bass(s, L, rng, sc, attempt // 20)
            pt = dict(len=L, base=base, steps=s)
            key = build_bpat([pt])
            if key not in seen: break
        else:
            raise RuntimeError(f'no unique bass pattern for slot {slot:02x}')
        seen.add(key); bpats.append(pt)
    dpats, seen = [], set()
    for slot in range(255):
        for attempt in range(400):
            L, st = gen_drum(slot, rng, cfg)
            if attempt >= 20:
                st = mutate_drum(st, L, rng, attempt // 20)
            key = (L,) + tuple(st)
            if key not in seen: break
        else:
            raise RuntimeError(f'no unique drum pattern for slot {slot:02x}')
        seen.add(key); dpats.append(dict(len=L, steps=st))

    def slots_of(bank, pats, L):
        return [s for s in range(bank * 16, min(255, bank * 16 + 16)) if pats[s]['len'] == L]

    arr = [bytearray([0xff] * 256) for _ in range(3)]
    sections = []      # (row, kind, text)
    cl = lambda x: max(0, min(254, x))
    def straight(x):   # keep song sections on 16-step patterns
        b = x // 16
        return cl(x + 16) if b == 1 else (cl(x - 16) if b == 14 else x)
    for k in range(GROUPS):
        r = k * 9
        c = round(k * 250 / (GROUPS - 1))
        b1, b1b = straight(cl(c + rng.randrange(5))), straight(cl(c + rng.randrange(5)))
        b2, b2b = straight(cl(c + rng.randrange(-12, 12))), straight(cl(c + rng.randrange(-12, 12)))
        d1, d2 = straight(cl(c + rng.randrange(5))), straight(cl(c + rng.randrange(5)))
        fill = 0xb0 + min(15, k * 16 // GROUPS)
        drums = [d1, d1, d2, fill]
        if cfg.get('amen'):                     # one 4-bar Amen phrase per section
            ph = min(62, straight(cl(c + rng.randrange(5))) // 4)
            if k == 0: ph = 0x60 // 4           # row 00 = the original break
            drums = [ph * 4 + j for j in range(4)]
        for j, row in enumerate([(b1, b2, drums[0]), (b1, b2b, drums[1]), (b1b, b2, drums[2]), (b1, b2b, drums[3])]):
            for col in range(3): arr[col][r + j] = row[col]
        sections.append((r, 'song', f'4-row song section (rows {r:02x}-{r+3:02x})'
                         + (' = THE ORIGINAL AMEN BREAK (drums 60-63)' if cfg.get('amen') and k == 0 else '')))
        early = k < GROUPS // 2
        for o, orow in enumerate((r + 5, r + 7)):
            name, lb1, lb2, ld = OVERLAYS[(2 * k + o) % len(OVERLAYS)]
            pbank = 1 if early else 14
            def bass_pick(L, avoid=()):
                if L == 16:
                    banks = [0, 6, 5, 9] if early else [6, 12, 8, 9]
                    opts = [s for b in banks for s in slots_of(b, bpats, 16)]
                else:
                    opts = slots_of(pbank, bpats, L) or slots_of(15 - pbank + 0, bpats, L)
                opts = [s for s in opts if s not in avoid] or opts
                return rng.choice(opts)
            x = bass_pick(lb1); y = bass_pick(lb2, avoid={x})
            if ld == 16:
                banks = [0, 6, 9] if early else [6, 12, 2, 3]
                z = rng.choice([s for b in banks for s in slots_of(b, dpats, 16)])
            else:
                z = rng.choice(slots_of(pbank, dpats, ld))
            arr[0][orow], arr[1][orow], arr[2][orow] = x, y, z
            sections.append((orow, 'loop', f'{name}: bass1 {bpats[x]["len"]} steps, '
                             f'bass2 {bpats[y]["len"]}, drums {dpats[z]["len"]}  '
                             f'(patterns {x:02x} {y:02x} {z:02x})'))

    parm = setup_params(C['PARM'][1], cfg, random.Random(cfg['seed'] * 7 + 1))
    snap = bytearray(C['SNAP'][1])
    for i in range(256):
        snap[i * 75] = 0
    for r, _, _ in sections:
        snap[r * 75] = 1
        snap[r * 75 + 1:r * 75 + 75] = snapshot_params(parm, rng, cfg)

    out = []
    for t, v, p in chunks:
        p = {'BPAT': build_bpat(bpats), 'DPAT': build_dpat(dpats), 'ARR1': bytes(arr[0]),
             'ARR2': bytes(arr[1]), 'ARR3': bytes(arr[2]), 'PARM': bytes(parm), 'SNAP': bytes(snap),
             'ARRS': bytes([0, 0])}.get(t, p)
        out.append((t, v, p))
    data = write_chunks(out)
    assert len(data) == len(template)
    return data, bpats, dpats, sections

def describe(cfg):
    return (f"{NOTE[cfg['root']]} {cfg['scale']}, {cfg['bpm']} bpm, kit {cfg['kit'].decode()}"
            + (f", swing {cfg['swing']:02x}" if cfg['swing'] else '')
            + (', echo + drive on' if cfg['delay'] else '')
            + (', AMEN BREAK project' if cfg.get('amen') else ''))

def write_catalog(path, n, cfg, bpats, dpats, sections):
    with open(path, 'w') as f:
        f.write(f'Pocket Acid project {n:02x}: {describe(cfg)}\n')
        f.write(f'scale notes: {" ".join(NOTE[(cfg["root"] + x) % 12] for x in SCALES[cfg["scale"]][:-1])}\n\n')
        f.write('Density rises with the slot number: 00 minimal ... fe densest.\n')
        f.write('A row loops on its own when the row below it is empty: put the cursor on it and press start.\n\n')
        f.write('BASS banks (shared by bass 1 and bass 2):\n')
        for i, (nm, d) in enumerate(BASS_BANKS):
            f.write(f'  {i:x}0-{i:x}{"e" if i == 15 else "f"}  {nm:12} {d}\n')
        f.write('\nDRUM banks:\n')
        for i, (nm, d) in enumerate(amen.BANKS if cfg.get('amen') else DRUM_BANKS):
            f.write(f'  {i:x}0-{i:x}{"e" if i == 15 else "f"}  {nm:12} {d}\n')
        f.write('\n=== ARRANGER ===\n')
        for r, kind, text in sections:
            f.write(f'  row {r:02x}  {"LOOP " if kind == "loop" else "     "}{text}\n')
        f.write('\n=== BASS PATTERNS (note, / = slide, * = accent) ===\n')
        for i, pt in enumerate(bpats):
            f.write(f'{i:02x} len{pt["len"]:2} {bass_str(pt)}\n')
        f.write('\n=== DRUM PATTERNS ===\n')
        for i, pt in enumerate(dpats):
            f.write(f'{i:02x} len{pt["len"]:2}\n{drum_str(pt)}\n')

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
        data, bp, dp, sec = build_project(template, cfg)
        open(os.path.join(a.outdir, 'conf', f'project{n:02x}.sav'), 'wb').write(data)
        write_catalog(os.path.join(a.outdir, 'catalogs', f'project{n:02x}.txt'), n, cfg, bp, dp, sec)
        index.append(f'{n:02x}  {describe(cfg)}')
    with open(os.path.join(a.outdir, 'catalogs', '00-INDEX.txt'), 'w') as f:
        f.write('Pocket Acid projects (generated)\n\n'
                'Each project: 28 song sections (4 rows) + 56 single-row polyrhythm loops.\n'
                'A row loops on its own when the row below is empty - start playback on it.\n\n'
                + '\n'.join(index) + '\n')

if __name__ == '__main__':
    main()
