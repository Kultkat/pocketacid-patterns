"""Validate generated Pocket Acid projects against the v1.8.1 loader rules
(src/save.zig) plus the generator's own promises.

usage: python3 validate.py OUTDIR/conf
"""
import sys, os, glob, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pasave import read_chunks, parse_bpat, parse_dpat, build_bpat, build_dpat
from generate import project_settings, MIX

KITS = {b'R6', b'R7', b'R8', b'R9', b'N1'}
EXPECT = {'ARR1': (1, 256), 'ARR2': (1, 256), 'ARR3': (1, 256), 'BPAT': (1, 18 * 255),
          'DPAT': (1, 33 * 255), 'PARM': (2, 74), 'ARRS': (1, 2), 'MXED': (1, 2), 'SNAP': (2, 75 * 256)}

def check_params(p, cfg, where, errs):
    if p[32:34] not in KITS: errs.append(f'{where}: bad kit {p[32:34]}')
    if p[5] > 1 or p[18] > 1: errs.append(f'{where}: bad synth type')
    if p[3] != 0: errs.append(f'{where}: mutes set')
    if int.from_bytes(p[0:2], 'little') != cfg['bpm']: errs.append(f'{where}: bpm')
    sends = [p[MIX + 4 * c + 2] for c in range(9)]
    if not cfg['delay'] and any(sends): errs.append(f'{where}: echo send on a dry project {sends}')
    if cfg['delay'] and p[36] > 0x60: errs.append(f'{where}: echo feedback too high')
    if not cfg['delay'] and p[2]: errs.append(f'{where}: drive on a dry project')
    if p[MIX + 4 * 5] < 0x80: errs.append(f'{where}: toms too quiet')

def validate(path):
    errs = []
    n = int(re.search(r'project([0-9a-f]{2})\.sav$', path).group(1), 16)
    cfg = project_settings(n)
    data = open(path, 'rb').read()
    if len(data) != 33123: errs.append(f'size {len(data)}')
    ch = read_chunks(data)
    C = {t: (v, p) for t, v, p in ch}
    if [t for t, _, _ in ch] != ['ARR1', 'ARR2', 'ARR3', 'BPAT', 'DPAT', 'PARM', 'ARRS', 'MXED', 'SNAP']:
        errs.append('chunk order')
    for t, (v, ln) in EXPECT.items():
        if C[t][0] != v or len(C[t][1]) != ln: errs.append(f'{t} version/len')
    bp, dp = parse_bpat(C['BPAT'][1]), parse_dpat(C['DPAT'][1])
    for i, pt in enumerate(bp):
        if not 1 <= pt['len'] <= 16 or not 12 <= pt['base'] <= 103: errs.append(f'bass {i:02x} len/base')
        if any(s['pitch'] not in range(13) and s['pitch'] != 15 for s in pt['steps']): errs.append(f'bass {i:02x} pitch')
        if any(s['pitch'] != 15 or s['acc'] or s['slide'] or s['up'] or s['down'] for s in pt['steps'][pt['len']:]):
            errs.append(f'bass {i:02x} junk past length')
        if not any(s['pitch'] != 15 for s in pt['steps'][:pt['len']]): errs.append(f'bass {i:02x} empty')
    for i, pt in enumerate(dp):
        if not 1 <= pt['len'] <= 16: errs.append(f'drum {i:02x} len')
        if any(st >> 11 for st in pt['steps']): errs.append(f'drum {i:02x} reserved bits')
        if any(pt['steps'][pt['len']:]): errs.append(f'drum {i:02x} junk past length')
        if any(st & 0x600 and not st & 0x1ff for st in pt['steps']): errs.append(f'drum {i:02x} accent/retrig on empty step')
    if len({build_bpat([p]) for p in bp}) != 255: errs.append('duplicate bass patterns')
    if len({build_dpat([p]) for p in dp}) != 255: errs.append('duplicate drum patterns')
    a = [C[t][1] for t in ('ARR1', 'ARR2', 'ARR3')]
    for r in range(256):
        cells = [col[r] for col in a]
        if 0xff in cells and cells != [0xff] * 3: errs.append(f'row {r:02x} partly empty')
    if a[0][255] != 0xff: errs.append('row ff must stay empty')
    check_params(C['PARM'][1], cfg, 'PARM', errs)
    snap = C['SNAP'][1]
    on = [i for i in range(256) if snap[i * 75]]
    for i in on:
        if a[0][i] == 0xff: errs.append(f'snapshot on empty row {i:02x}')
        if i and a[0][i - 1] != 0xff: errs.append(f'snapshot not at section start {i:02x}')
        check_params(snap[i * 75 + 1:i * 75 + 75], cfg, f'snap {i:02x}', errs)
    starts = [r for r in range(255) if a[0][r] != 0xff and (r == 0 or a[0][r - 1] == 0xff)]
    if starts != on: errs.append('snapshots != section starts')
    return n, errs, bp, dp, len(starts)

if __name__ == '__main__':
    files = sorted(glob.glob(os.path.join(sys.argv[1], '*.sav')))
    bad = 0
    bn, dn = [[] for _ in range(255)], [[] for _ in range(255)]
    for f in files:
        n, errs, bp, dp, nsec = validate(f)
        if errs:
            bad += 1; print(f'{n:02x}: {len(errs)} problems, e.g. {errs[:4]}')
        for i, p in enumerate(bp): bn[i].append(sum(s['pitch'] != 15 for s in p['steps'][:p['len']]) * 16 / p['len'])
        for i, p in enumerate(dp): dn[i].append(sum(bin(st & 0x1ff).count('1') for st in p['steps']) * 16 / p['len'])
    print(f'{len(files)} files, {bad} with problems, sections per project: {nsec}')
    avg = lambda xs: sum(xs) / len(xs)
    print('avg notes / drum hits per 16 steps, by bank:')
    for b in range(16):
        sl = range(b * 16, min(255, b * 16 + 16))
        print(f'  {b:x}x  bass {avg([avg(bn[s]) for s in sl]):5.1f}   drums {avg([avg(dn[s]) for s in sl]):5.1f}')
    sys.exit(1 if bad or not files else 0)
