"""Amen break drum patterns for a Pocket Acid project.

Transcribed from the 4-bar 'Amen' break score (16th steps, 0-15 per bar):
  bars 1+2: kick 0 2 10 11   snare 4 7 9 12 15     ride 8ths
  bar 3   : kick 0 2 10 11   snare 4 7 9 14        ride 8ths
  bar 4   : kick 2 3 10 11   snare 1 4 7 9 14      ride 8ths, crash on 10

Every 4 drum slots form one 4-bar phrase (slot % 4 = bar). Slots 60-63 are
the original break. Each bank of 16 applies a different treatment, and the
number of hits follows the same density curve as the other projects
(00 = skeleton ... fe = breakcore).
"""
import random
from pasave import DRUMS

B = {d: 1 << i for i, d in enumerate(DRUMS)}
HAT = B['ch'] | B['oh'] | B['cy']

SOURCE = [
    dict(bd=[0, 2, 10, 11], sd=[4, 7, 9, 12, 15], cy=[]),
    dict(bd=[0, 2, 10, 11], sd=[4, 7, 9, 12, 15], cy=[]),
    dict(bd=[0, 2, 10, 11], sd=[4, 7, 9, 14], cy=[]),
    dict(bd=[2, 3, 10, 11], sd=[1, 4, 7, 9, 14], cy=[10]),
]

BANKS = [
    ('skeleton',     'Amen stripped to kick + snare core'),
    ('poly-min',     'ODD LENGTHS 10-15: Amen excerpts, minimal'),
    ('halftime',     'Amen at half speed'),
    ('quarter ride', 'Amen with ride on quarters only'),
    ('rim+clap',     'snare ghosts on rimshot, clap on backbeats'),
    ('toms',         'off-beat snares moved to low/high toms'),
    ('ORIGINAL',     '60-63 = the original break; then ride variations'),
    ('ghosts',       'original + ghost snares'),
    ('cross 3:4',    'each beat cut to 3 steps: beats arrive every 3 (3 vs 4)'),
    ('beat chops',   'bars re-sequenced from the 16 beats of the break'),
    ('8th chops',    'bars re-sequenced from 8th-note slices'),
    ('jungle rolls', 'retriggered snares and end-of-phrase rolls'),
    ('cross 5:6:7',  'beats cut to 5/6/7-step slices'),
    ('layered',      'Amen + claps, open hats, toms'),
    ('poly-dense',   'ODD LENGTHS 10-15: dense Amen excerpts'),
    ('breakcore',    'chopped, rolled, berserk - fe is the densest'),
]

def bar(b, ride='ch'):
    src = SOURCE[b]
    st = [0] * 16
    for i in src['bd']: st[i] |= B['bd']
    for i in src['sd']: st[i] |= B['sd']
    for i in src['cy']: st[i] |= B['cy'] | B['ac']
    for i in range(0, 16, 2):
        if i in src['cy']: continue
        if ride == 'ch': st[i] |= B['ch']
        elif ride == 'cy': st[i] |= B['cy']
        elif ride == 'oh': st[i] |= B['ch'] if i % 4 == 0 else B['oh']
        elif ride == 'quarter' and i % 4 == 0: st[i] |= B['ch']
        elif ride == 'ch16': st[i] |= B['ch']; st[i + 1] |= B['ch']
    for i in (4, 12):
        if st[i] & B['sd']: st[i] |= B['ac']
    return st

def beat(st, k, n=4):
    return [st[(k * 4 + j) % 16] for j in range(n)]

def cross(st, c):
    """Cut each beat to c steps and play them back to back."""
    return [st[((i // c) * 4 + i % c) % 16] for i in range(16)]

def amen_targets(slot, L, density):
    d = density(slot)
    f = L / 16
    return (max(3, round((3 + 72 * d) * f)), max(1, round((1 + 8 * d ** .7) * f)), round(7 * d * f))

def fit_amen(st, slot, rng, density, L=16, keep=()):
    """Thin out (hats first, core kick/snare last) or thicken (ghost snares,
    16th hats, toms, claps, kicks) until the slot's hit count is reached."""
    st = list(st)
    hits, accs, rrs = amen_targets(slot, L, density)
    inst = ['bd', 'sd', 'ch', 'oh', 'lt', 'ht', 'cy', 'rs', 'cp']
    cells = lambda names: [(i, n) for i in range(L) for n in names if st[i] & B[n]]
    def prio(c):
        i, n = c
        if n in ('ch', 'oh', 'cy'): return 0 + (i == 0) * 3
        if n in ('rs', 'cp', 'lt', 'ht'): return 1
        if n == 'sd': return 4 if i in (4, 12) else 2
        if n == 'bd': return 5 if i == min([j for j, x in cells(['bd'])] or [0]) else 3
        return 2
    cur = [c for c in cells(inst) if c not in keep]
    rng.shuffle(cur); cur.sort(key=prio)
    while len(cells(inst)) > hits and cur:
        i, n = cur.pop(0); st[i] &= ~B[n]
    def w(i, n):
        if n == 'sd': return 3 if i % 2 else 1
        if n == 'ch': return 3 if i % 2 else 2
        if n == 'oh': return 2 if i % 4 == 2 else .3
        if n in ('lt', 'ht'): return 2 if i >= 12 else .6
        if n == 'cp': return 3 if i in (4, 12) else .3
        if n == 'rs': return 1
        if n == 'bd': return 1.5 if i % 2 == 0 else .5
        return .2  # cy
    free = [(i, n) for i in range(L) for n in inst if not st[i] & B[n]]
    while len(cells(inst)) < hits and free:
        k = rng.choices(range(len(free)), [w(i, n) for i, n in free])[0]
        i, n = free.pop(k); st[i] |= B[n]
    def topup(name, target, weight):
        have = cells([name])
        rng.shuffle(have)
        while len(have) > target:
            i, _ = have.pop(); st[i] &= ~B[name]
        free = [i for i in range(L) if not st[i] & B[name] and st[i] & 0x1ff]
        while len(cells([name])) < target and free:
            k = rng.choices(range(len(free)), [weight(i) for i in free])[0]
            st[free.pop(k)] |= B[name]
    topup('ac', accs, lambda i: 4 if st[i] & (B['sd'] | B['cy']) else 1)
    topup('rr', rrs, lambda i: 4 if st[i] & B['sd'] else .5)
    return st

def gen_amen(slot, rng, seed, density, poly_lens):
    bank, v = divmod(slot, 16)
    style = BANKS[bank][0]
    phrase, b = divmod(slot, 4)
    prng = random.Random(seed * 1000 + phrase)              # same choices for all 4 bars of a phrase
    ride = prng.choice(['ch', 'ch', 'ch', 'cy', 'oh', 'ch16'])
    src = bar(b, ride)
    keep = ()
    if style == 'ORIGINAL' and slot <= 0x63:
        st = bar(b, 'ch')
        if b == 1: st[0] |= B['ac']          # bar 2 = bar 1 in the score; a downbeat accent tells them apart
        return 16, st
    if style in ('poly-min', 'poly-dense'):
        L = poly_lens[v]
        start = 4 * prng.randrange(4)
        st = [src[(start + i) % 16] if i < L else 0 for i in range(16)]
        st[0] |= B['bd'] | B['ac']
        return L, fit_amen(st, slot, rng, density, L, keep={(0, 'bd')})
    if style == 'skeleton':
        st = [x & ~HAT for x in src]
    elif style == 'halftime':
        st = [0] * 16
        for i in range(8): st[2 * i] = src[i]
    elif style == 'quarter ride':
        st = bar(b, 'quarter')
    elif style == 'rim+clap':
        st = [(x & ~B['sd']) | B['rs'] if x & B['sd'] and i not in (4, 12) else x for i, x in enumerate(src)]
        for i in (4, 12):
            if st[i] & B['sd']: st[i] |= B['cp']
    elif style == 'toms':
        st = list(src)
        for n, i in enumerate([i for i in range(16) if src[i] & B['sd'] and i not in (4, 12)]):
            st[i] = (st[i] & ~B['sd']) | (B['lt'] if (n + phrase) % 2 else B['ht'])
    elif style in ('ORIGINAL', 'ghosts'):
        st = list(src)
    elif style == 'cross 3:4':
        st = cross(src, 3)
    elif style == 'beat chops':
        bars = [bar(x, ride) for x in range(4)]
        st = sum((beat(bars[prng.randrange(4)], prng.randrange(4)) for _ in range(4)), [])
        if b == 0: st[:4] = beat(bars[0], 0)                 # phrase starts like the break
    elif style == '8th chops':
        bars = [bar(x, ride) for x in range(4)]
        st = sum((bars[rng.randrange(4)][(k := rng.randrange(8)) * 2:k * 2 + 2] for _ in range(8)), [])
    elif style == 'jungle rolls':
        st = list(src)
        for i in range(16):
            if st[i] & B['sd'] and rng.random() < .4: st[i] |= B['rr']
        if b == 3:
            for i in range(12, 16): st[i] |= B['sd'] | B['rr']
    elif style == 'cross 5:6:7':
        st = cross(src, [5, 6, 7][(phrase + b) % 3])
    elif style == 'layered':
        st = list(src)
        for i in (4, 12): st[i] |= B['cp']
        for i in (2, 6, 10, 14): st[i] |= B['oh']
        if b == 3: st[13] |= B['lt']; st[15] |= B['ht']
    else:  # breakcore
        bars = [bar(x, rng.choice(['ch', 'ch16', 'cy'])) for x in range(4)]
        st = sum((bars[rng.randrange(4)][(k := rng.randrange(16)):k + 1] * rng.choice([1, 1, 2]) for _ in range(16)), [])[:16]
        st += [0] * (16 - len(st))
        for i in range(16):
            if st[i] & B['sd'] and rng.random() < .5: st[i] |= B['rr']
    return 16, fit_amen(st, slot, rng, density, 16, keep)
