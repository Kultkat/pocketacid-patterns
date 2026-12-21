"""Fill Pocket Acid projects: all 255 bass + 255 drum patterns, an arrangement
of 51 four-row sections, and a sound snapshot at the start of each section.

* Banks of 16 slots share a style (row 0x = bank 0, 1x = bank 1, ...).
* Density rises with the slot number: 00 is sparse, fe is the densest
  (bass fe: all 16 steps play; drums fe: dense, ~half the grid).
* Every pattern is 16 steps long and uses all 16 positions.
* All patterns of a project share base note + scale, so any bass1 x bass2 x
  drum combination is in key.

usage:
  python3 -I generate.py TEMPLATE.sav OUTDIR --projects 0-255
      (per-project key/scale/tempo/kit derived from the project number)
"""
import argparse, random, struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pasave import read_chunks, write_chunks, build_bpat, build_dpat, bass_str, drum_str, DRUMS, NOTE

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
        return dict(seed=0, root=0, scale='minor', bpm=128, kit=b'R6', swing=0)
    rng = random.Random(1000 + p)
    scale = names[(p - 1) % len(names)]
    root = 2 if p % 2 else (7 * (p // 2)) % 12           # 2 = D
    bpm = rng.choice([92, 100, 108, 115, 120, 124, 126, 128, 130, 132, 135, 138, 140, 145, 150])
    return dict(seed=p, root=root, scale=scale, bpm=bpm, kit=KITS[p % len(KITS)],
                swing=rng.choice([0, 0, 0, 0x10, 0x20, 0x30]))

def base_for(root):
    return 45 + (root - 9) % 12            # A2 .. G#3, D -> 50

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

BASS_BANKS = [
    ('pulse',      'root pulses, accent placement varies'),
    ('octjump',    'octave jumpers using + and - modifiers'),
    ('acid',       'classic acid: slides + accents'),
    ('pentriff',   'riffs from repeated motifs'),
    ('melodic',    'stepwise scale lines'),
    ('dub',        'long slides, space'),
    ('rolling',    'rolling lines, accent grooves'),
    ('offbeat',    'syncopated / offbeat notes'),
    ('high',       'high counter-lines (+ octave) - try as bass 2'),
    ('sub',        'low sub lines (- octave) - try as bass 1'),
    ('callresp',   'call & response halves'),
    ('arp',        'chord arpeggios'),
    ('accent',     'accent studies, euclidean accents'),
    ('slidechain', 'legato slide chains'),
    ('3against4',  'groups of 3 inside 16 steps (polyrhythm)'),
    ('wild',       'everything, all modifiers - fe is all 16 notes'),
]

def gen_bass(bank, v, rng, sc):
    strong = [0, 0, 0, 7 if 7 in sc else sc[len(sc) // 2], 12]
    pick = lambda: rng.choice(sc)
    s = [R() for _ in range(16)]
    if bank == 0:
        rhythm = euclid(rng.choice([4, 5, 6, 7, 8]), 16, rng.randrange(4))
        accs = euclid(rng.choice([2, 3, 4, 5]), 16, rng.randrange(16))
        for i in range(16):
            if rhythm[i]:
                p = rng.choice(strong) if i % 4 == 0 else rng.choice([0, 0, 12, pick()])
                s[i] = N(p, acc=accs[i])
    elif bank == 1:
        mode = v % 4
        for i in range(16):
            if mode == 0 or (mode == 1 and i % 2 == 0) or (mode >= 2 and rng.random() < .6):
                p = 0 if rng.random() < .7 else rng.choice(sc[:5])
                up = (i % 2 == 1) if mode != 3 else rng.random() < .4
                s[i] = N(p, up=up, down=(not up) and rng.random() < .3,
                         acc=rng.random() < .3, slide=rng.random() < .12)
    elif bank == 2:
        for i in range(16):
            if rng.random() < .6:
                s[i] = N(pick(), up=rng.random() < .22, down=rng.random() < .1,
                         slide=rng.random() < .3, acc=rng.random() < .33)
    elif bank == 3:
        mlen = rng.choice([3, 4, 4, 6, 8])
        motif = [N(pick(), acc=rng.random() < .35, slide=rng.random() < .2)
                 if rng.random() < .6 else R() for _ in range(mlen)]
        motif[0] = N(0, acc=True)
        for i in range(16):
            m = dict(motif[i % mlen])
            if i >= 12 and m['pitch'] != OFF and rng.random() < .5:
                m['pitch'] = pick()
            s[i] = m
    elif bank == 4:
        idx = 0
        for i in range(16):
            if rng.random() < .55:
                idx = max(0, min(len(sc) - 1, idx + rng.choice([-2, -1, -1, 1, 1, 2])))
                s[i] = N(sc[idx], slide=rng.random() < .2, acc=i % 4 == 0 and rng.random() < .6)
    elif bank == 5:
        s[0] = N(0, down=rng.random() < .5, slide=True)
        for h in rng.sample(range(1, 16), rng.randint(3, 6)):
            s[h] = N(rng.choice(strong + [pick()]), slide=rng.random() < .6, acc=rng.random() < .3)
    elif bank == 6:
        accs = euclid(rng.choice([3, 4, 5, 6, 7]), 16, rng.randrange(16))
        line = [0] * 16
        for _ in range(rng.randint(1, 4)):
            a = rng.randrange(16); p = pick()
            for j in range(a, min(16, a + rng.randint(1, 4))): line[j] = p
        for i in range(16):
            if rng.random() < .7:
                s[i] = N(line[i], up=rng.random() < .12, acc=accs[i], slide=rng.random() < .1)
    elif bank == 7:
        for i in range(16):
            if (i % 2 == 1 and rng.random() < .7) or (i % 4 == 2 and rng.random() < .5):
                s[i] = N(rng.choice(strong + [pick()]), acc=rng.random() < .35,
                         up=rng.random() < .15, slide=rng.random() < .15)
    elif bank == 8:
        for i in range(16):
            if rng.random() < .5:
                s[i] = N(pick(), up=True, slide=rng.random() < .3, acc=rng.random() < .3)
    elif bank == 9:
        r = euclid(rng.choice([3, 4, 5, 6, 8]), 16, rng.randrange(3))
        for i in range(16):
            if r[i]:
                s[i] = N(rng.choice(strong + [pick()]), down=True,
                         slide=rng.random() < .25, acc=rng.random() < .25)
    elif bank == 10:
        call = [N(pick(), acc=rng.random() < .4, slide=rng.random() < .25) if rng.random() < .7 else R()
                for _ in range(8)]
        call[0] = N(0, acc=True)
        for i in range(8): s[i] = call[i]
        for i in range(8, 16):
            c = dict(call[i - 8])
            if c['pitch'] != OFF:
                c['pitch'] = pick(); c['up'] = rng.random() < .4
            s[i] = c
    elif bank == 11:
        chord = [c for c in (0, 3, 4, 7, 10, 11, 12) if c in sc] or sc
        if v % 3 == 1: chord = chord[::-1]
        if v % 3 == 2: chord = chord + chord[-2:0:-1]
        k = 0
        for i in range(0, 16, rng.choice([1, 1, 2])):
            s[i] = N(chord[k % len(chord)], up=(k // len(chord)) % 2 == 1 and rng.random() < .6,
                     acc=i % 4 == 0, slide=rng.random() < .15)
            k += 1
    elif bank == 12:
        line = [rng.choice([0, 0, 12, pick()]) for _ in range(4)]
        accs = euclid(v % 8 + 2, 16, v // 2)
        for i in range(16):
            if accs[i] or rng.random() < .5:
                s[i] = N(line[i // 4], acc=accs[i])
    elif bank == 13:
        idx = rng.randrange(len(sc))
        for i in range(rng.randrange(4), 16):
            if rng.random() < .75:
                idx = max(0, min(len(sc) - 1, idx + rng.choice([-1, 1, 2, -2, 0])))
                s[i] = N(sc[idx], slide=rng.random() < .7, acc=rng.random() < .2, up=rng.random() < .1)
    elif bank == 14:   # 3-step cells repeated over 16 steps: 3+3+3+3+4 / 3+3+2 feel
        cell = rng.choice([3, 3, 3, 5, 6])
        motif = [N(pick(), acc=j == 0, slide=rng.random() < .3, up=rng.random() < .2)
                 if (j == 0 or rng.random() < .5) else R() for j in range(cell)]
        for i in range(16):
            s[i] = dict(motif[i % cell])
    else:
        for i in range(16):
            if rng.random() < .65:
                up = rng.random() < .3
                s[i] = N(pick(), up=up, down=(not up) and rng.random() < .25,
                         slide=rng.random() < .35, acc=rng.random() < .4)
    return s

def bass_target(slot):
    return 3 + round(13 * slot / 254)            # 00 -> 3 notes ... fe -> 16 notes

def fit_bass(s, slot, bank, rng, sc):
    """Add/remove notes until the count matches the slot's density, keeping
    notes spread over the whole 16 steps."""
    d = slot / 254
    target = bass_target(slot)
    s = [dict(x) for x in s]
    on = lambda: [i for i in range(16) if s[i]['pitch'] != OFF]
    half = lambda i: i // 8
    while len(on()) > target:
        act = on()
        cnt = [sum(1 for i in act if half(i) == h) for h in (0, 1)]
        heavy = 0 if cnt[0] >= cnt[1] else 1
        cands = [i for i in act if half(i) == heavy and i != 0] or [i for i in act if i != 0]
        cands.sort(key=lambda i: (s[i]['acc'], i % 4 == 0, rng.random()))
        s[cands[0]] = R()
    existing = [s[i]['pitch'] for i in on()] or [0]
    while len(on()) < target:
        act = on()
        cnt = [sum(1 for i in act if half(i) == h) for h in (0, 1)]
        light = 0 if cnt[0] <= cnt[1] else 1
        free = [i for i in range(16) if s[i]['pitch'] == OFF and half(i) == light] or \
               [i for i in range(16) if s[i]['pitch'] == OFF]
        i = rng.choice(free)
        p = rng.choice(existing) if rng.random() < .6 else rng.choice(sc)
        up = (bank == 8) or rng.random() < .08 + .2 * d
        down = (bank == 9) or ((not up) and rng.random() < .05 + .1 * d)
        s[i] = N(p, up=up, down=down, slide=rng.random() < .1 + .3 * d, acc=rng.random() < .15 + .35 * d)
    return s

# --------------------------------------------------------------- drums ----
B = {d: 1 << i for i, d in enumerate(DRUMS)}
INST = DRUMS[:9]

DRUM_BANKS = [
    ('house',     'four-on-floor, offbeat hats, clap on 2+4'),
    ('techno',    'kick + open-hat offbeats, rimshot, accents'),
    ('electro',   'syncopated kick, snare backbeat, high tom'),
    ('acidhats',  '16th hats with accent grooves'),
    ('toms',      'interlocking low/high tom grooves'),
    ('clap',      'clap-led syncopations'),
    ('rim',       'rimshot grooves'),
    ('cymbal',    'cymbal rides & crashes'),
    ('retrig',    'retrigger rolls (..)'),
    ('halftime',  'half-time feels'),
    ('broken',    'broken / euclidean beats'),
    ('fills',     'fills: tom & snare rolls (section ends)'),
    ('minimal',   'few instruments, more hits'),
    ('busy',      'full kit, all instruments'),
    ('3against4', 'groups of 3 over 16 (polyrhythm)'),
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

def gen_drum(bank, v, rng):
    st = [0] * 16
    four = at(0, 4, 8, 12); back = at(4, 12); offb = at(2, 6, 10, 14)
    E = lambda k, r=None: euclid(k, 16, rng.randrange(16) if r is None else r)
    if bank == 0:
        place(st, 'bd', four); place(st, 'cp', back)
        place(st, 'ch' if v % 2 else 'oh', offb)
        place(st, 'ht', E(rng.randint(1, 3)), .9, rng)
        place(st, 'ac', four if v % 4 < 2 else back)
        if v % 3 == 0: place(st, 'rs', E(3), 1, rng)
    elif bank == 1:
        place(st, 'bd', four); place(st, 'oh', offb)
        place(st, 'rs', E(rng.choice([3, 5, 7]))); place(st, 'ac', E(rng.choice([2, 3, 4])))
        if v % 4 == 0: place(st, 'cy', at(0))
        if v % 3 == 1: place(st, 'cp', back)
    elif bank == 2:
        place(st, 'bd', E(rng.choice([3, 4, 5]), 0)); place(st, 'sd', back)
        place(st, 'ch', at(*range(0, 16, 2))); place(st, 'ht', E(rng.choice([2, 3])))
        place(st, 'lt', E(2), .7, rng); place(st, 'ac', back)
        if v % 2: place(st, 'cp', at(14))
    elif bank == 3:
        place(st, 'bd', four); place(st, 'ch', [True] * 16, .7, rng)
        place(st, 'ac', E(rng.choice([3, 4, 5, 6, 7]))); place(st, 'oh', E(rng.choice([1, 2])))
        if v % 4 == 3: place(st, 'rr', E(2))
    elif bank == 4:
        place(st, 'bd', at(0, 8) if v % 2 else four)
        lt = E(rng.choice([3, 5])); ht = E(rng.choice([3, 5, 7]))
        place(st, 'lt', lt); place(st, 'ht', [h and not l for h, l in zip(ht, lt)])
        place(st, 'rs', E(2), .8, rng); place(st, 'ac', E(3))
    elif bank == 5:
        place(st, 'bd', four if v % 2 == 0 else E(5, 0))
        place(st, 'cp', E(rng.choice([2, 3, 4, 5, 6]))); place(st, 'ch', offb); place(st, 'ac', back)
        if v % 3 == 0: place(st, 'rr', E(1))
    elif bank == 6:
        place(st, 'bd', at(0) if v % 2 else at(0, 10))
        place(st, 'rs', E(rng.choice([3, 4, 5, 7]))); place(st, 'ch', E(rng.choice([4, 6, 8])), .8, rng)
        place(st, 'ac', E(2))
    elif bank == 7:
        place(st, 'bd', four); place(st, 'cy', at(0))
        place(st, 'cy', at(*range(0, 16, rng.choice([2, 4]))), .7, rng)
        place(st, 'sd' if v % 2 else 'cp', back); place(st, 'ac', at(0))
    elif bank == 8:
        place(st, 'bd', four); place(st, 'rr', E(rng.choice([2, 3, 4, 5])))
        place(st, 'sd' if v % 2 else 'cp', back); place(st, 'ac', E(3))
    elif bank == 9:
        place(st, 'bd', at(0, rng.choice([6, 7, 10, 11]))); place(st, 'sd', at(8))
        place(st, 'ch', at(*range(0, 16, 2))); place(st, 'oh', at(14), .6, rng); place(st, 'ac', at(8))
    elif bank == 10:
        place(st, 'bd', E(rng.choice([5, 6, 7]), 0)); place(st, 'sd', E(rng.choice([2, 3])))
        place(st, 'ch', E(rng.choice([7, 9, 11]))); place(st, 'ht', E(2), .7, rng); place(st, 'ac', E(4))
    elif bank == 11:
        place(st, 'bd', at(0, 4))
        inst = ['sd', 'lt', 'ht', 'cp'][v % 4]
        start = rng.choice([8, 10, 12])
        for i in range(start, 16):
            st[i] |= B[rng.choice([inst, inst, 'lt', 'ht', 'sd'])]
        place(st, 'rr', at(*range(start, 16)), .4, rng); place(st, 'ac', at(*range(start + 2, 16, 2)))
        if v % 2: place(st, 'cy', at(15))
    elif bank == 12:
        for inst in rng.sample(INST, 2):
            place(st, inst, E(rng.choice([2, 3, 4, 5])))
    elif bank == 13:
        place(st, 'bd', four); place(st, 'sd', back); place(st, 'ch', [True] * 16, .6, rng)
        place(st, 'oh', at(14)); place(st, 'lt', E(2)); place(st, 'ht', E(3)); place(st, 'rs', E(3))
        place(st, 'cy', at(0), .5, rng); place(st, 'cp', back, .5, rng); place(st, 'ac', E(5)); place(st, 'rr', E(1))
    elif bank == 14:
        place(st, 'bd', at(*range(0, 16, 3))); place(st, 'ch', at(*range(1, 16, 3)))
        place(st, rng.choice(['ht', 'cp', 'rs', 'lt']), at(*range(2, 16, 6)))
        place(st, 'sd', back, .5, rng); place(st, 'ac', at(*range(0, 16, 6)))
    else:
        for i in range(16):
            for inst in DRUMS:
                if rng.random() < {'bd': .3, 'ch': .4, 'ac': .2, 'rr': .1}.get(inst, .15):
                    st[i] |= B[inst]
    return st

def drum_target(slot):
    d = slot / 254
    return 5 + round(70 * d ** 1.15), 1 + round(9 * d), round(7 * d)   # hits, accents, retrigs

def fit_drums(st, slot, rng):
    """Match instrument hits / accents / retriggers to the slot's density."""
    st = list(st)
    hits, accs, rrs = drum_target(slot)
    cells = lambda names: [(i, n) for i in range(16) for n in names if st[i] & B[n]]
    def adjust(names, target, weights):
        cur = cells(names)
        rng.shuffle(cur)
        cur.sort(key=lambda c: c == (0, 'bd'))           # never drop the downbeat kick first
        while len(cur) > target:
            i, n = cur.pop(0); st[i] &= ~B[n]
        free = [(i, n) for i in range(16) for n in names if not st[i] & B[n]]
        while len(cells(names)) < target and free:
            w = [weights(i, n) for i, n in free]
            k = rng.choices(range(len(free)), w)[0]
            i, n = free.pop(k); st[i] |= B[n]
    present = {n for i in range(16) for n in INST if st[i] & B[n]}
    def w_inst(i, n):
        w = 4 if n in present else 1
        if n == 'bd': w *= 3 if i % 4 == 0 else (1 if i % 2 == 0 else .25)   # kicks on the grid
        if n in ('sd', 'cp'): w *= 4 if i in (4, 12) else (1 if i % 2 == 0 else .4)
        if n == 'ch': w *= 2
        return w
    adjust(INST, hits, w_inst)
    adjust(['ac'], accs, lambda i, n: 3 if st[i] & (B['bd'] | B['sd'] | B['cp']) else 1)
    adjust(['rr'], rrs, lambda i, n: 3 if st[i] & ~(B['ac']) else .2)
    return st

# ------------------------------------------------------------- params ----
def set_engine(p, bpm, swing, kit, mutes=0):
    p[0:2] = struct.pack('<h', bpm); p[3] = mutes; p[4] = swing; p[32:34] = kit

def snapshot_params(base_params, rng, kit):
    p = bytearray(base_params)
    def f(lo, hi): return struct.pack('<H', int(0xffff * rng.uniform(lo, hi)))
    for off in (5, 18):                                       # bass1, bass2
        p[off] = rng.choice([0, 0, 1])                       # 0 = pd, 1 = fm
        p[off+1:off+3]  = f(.25, .75)   # timbre
        p[off+3:off+5]  = f(.30, .90)   # env mod
        p[off+5:off+7]  = f(.15, .85)   # resonance
        p[off+7:off+9]  = f(.00, .40)   # feedback
        p[off+9:off+11] = f(.15, .80)   # decay
        p[off+11:off+13] = f(.40, 1.0)  # accent
    p[31] = rng.choice([0x40, 0x80, 0xaf, 0xd0])              # drum accent amount
    if rng.random() < .25:
        p[32:34] = rng.choice(KITS)
    else:
        p[32:34] = kit
    return bytes(p)

# --------------------------------------------------------------- build ----
def build_project(template, cfg):
    rng = random.Random(cfg['seed'])
    sc = SCALES[cfg['scale']]
    base = base_for(cfg['root'])
    chunks = read_chunks(template)
    C = {t: (v, p) for t, v, p in chunks}
    assert C['BPAT'][0] == 1 and C['DPAT'][0] == 1 and C['PARM'][0] == 2 and C['SNAP'][0] == 2

    bpats, seen = [], set()
    for slot in range(255):
        bank, v = divmod(slot, 16)
        for attempt in range(300):
            s = fit_bass(gen_bass(bank, v, rng, sc), slot, bank, rng, sc)
            pt = dict(len=16, base=base, steps=s)
            key = build_bpat([pt])
            if key not in seen: break
        seen.add(key); bpats.append(pt)
    dpats, seen = [], set()
    for slot in range(255):
        bank, v = divmod(slot, 16)
        for attempt in range(300):
            st = fit_drums(gen_drum(bank, v, rng), slot, rng)
            if tuple(st) not in seen: break
        seen.add(tuple(st)); dpats.append(dict(len=16, steps=st))

    # arrangement: 51 sections of 4 rows + 1 empty row; builds sparse -> dense.
    arr1, arr2, arr3 = (bytearray([0xff] * 256) for _ in range(3))
    starts = []
    cl = lambda x: max(0, min(254, x))
    for k in range(51):
        r = k * 5; starts.append(r); c = k * 5
        b1, b1b = cl(c + rng.randrange(5)), cl(c + rng.randrange(5))
        b2, b2b = cl(c + rng.randrange(-12, 12)), cl(c + rng.randrange(-12, 12))
        d1, d2 = cl(c + rng.randrange(5)), cl(c + rng.randrange(5))
        fill = 0xb0 + min(15, k * 16 // 51)
        for j, (x, y, z) in enumerate([(b1, b2, d1), (b1, b2b, d1), (b1b, b2, d2), (b1, b2b, fill)]):
            arr1[r + j], arr2[r + j], arr3[r + j] = x, y, z

    parm = bytearray(C['PARM'][1])
    set_engine(parm, cfg['bpm'], cfg['swing'], cfg['kit'])
    prng = random.Random(cfg['seed'] * 7 + 1)
    for off in (5, 18):
        parm[off] = prng.choice([0, 0, 1])
    snap = bytearray(C['SNAP'][1])
    for i in range(256):
        snap[i * 75] = 0
    for r in starts:
        snap[r * 75] = 1
        snap[r * 75 + 1:r * 75 + 75] = snapshot_params(parm, rng, cfg['kit'])

    out = []
    for t, v, p in chunks:
        p = {'BPAT': build_bpat(bpats), 'DPAT': build_dpat(dpats), 'ARR1': bytes(arr1),
             'ARR2': bytes(arr2), 'ARR3': bytes(arr3), 'PARM': bytes(parm), 'SNAP': bytes(snap),
             'ARRS': bytes([0, 0])}.get(t, p)
        out.append((t, v, p))
    data = write_chunks(out)
    assert len(data) == len(template)
    return data, bpats, dpats

def describe(cfg):
    return (f"{NOTE[cfg['root']]} {cfg['scale']}, {cfg['bpm']} bpm, kit {cfg['kit'].decode()}"
            + (f", swing {cfg['swing']:02x}" if cfg['swing'] else ''))

def write_catalog(path, n, cfg, bpats, dpats):
    with open(path, 'w') as f:
        f.write(f'Pocket Acid project {n:02x}: {describe(cfg)}\n')
        f.write(f'scale notes: {" ".join(NOTE[(cfg["root"] + x) % 12] for x in SCALES[cfg["scale"]][:-1])}\n\n')
        f.write('Density rises with the slot number: 00 sparse ... fe densest.\n\n')
        f.write('BASS banks (shared by bass 1 and bass 2):\n')
        for i, (nm, d) in enumerate(BASS_BANKS):
            f.write(f'  {i:x}0-{i:x}{"e" if i == 15 else "f"}  {nm:10} {d}\n')
        f.write('\nDRUM banks:\n')
        for i, (nm, d) in enumerate(DRUM_BANKS):
            f.write(f'  {i:x}0-{i:x}{"e" if i == 15 else "f"}  {nm:10} {d}\n')
        f.write('\nArranger: 51 sections of 4 rows (00-03, 05-08, ...), sparse -> dense, snapshot on each first row.\n')
        f.write('\n=== BASS PATTERNS (note, / = slide, * = accent) ===\n')
        for i, pt in enumerate(bpats):
            f.write(f'{i:02x} {bass_str(pt)}\n')
        f.write('\n=== DRUM PATTERNS ===\n')
        for i, pt in enumerate(dpats):
            f.write(f'{i:02x}\n{drum_str(pt)}\n')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('template'); ap.add_argument('outdir')
    ap.add_argument('--projects', default='0-255')
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.projects.split('-'))
    template = open(a.template, 'rb').read()
    os.makedirs(os.path.join(a.outdir, 'conf'), exist_ok=True)
    os.makedirs(os.path.join(a.outdir, 'catalogs'), exist_ok=True)
    index = []
    for n in range(lo, hi + 1):
        cfg = project_settings(n)
        data, bp, dp = build_project(template, cfg)
        open(os.path.join(a.outdir, 'conf', f'project{n:02x}.sav'), 'wb').write(data)
        write_catalog(os.path.join(a.outdir, 'catalogs', f'project{n:02x}.txt'), n, cfg, bp, dp)
        index.append(f'{n:02x}  {describe(cfg)}')
    with open(os.path.join(a.outdir, 'catalogs', '00-INDEX.txt'), 'w') as f:
        f.write('Pocket Acid projects (generated)\n\n' + '\n'.join(index) + '\n')

if __name__ == '__main__':
    main()
