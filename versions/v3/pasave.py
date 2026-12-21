"""Read/write Pocket Acid (v1.8.x) project .sav files. Format from src/save.zig."""
import struct

NOTE = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
DRUMS = ['bd','sd','ch','oh','lt','ht','cy','rs','cp','ac','rr']

def read_chunks(data):
    out, i = [], 0
    while i < len(data):
        tag = data[i:i+4].decode('latin1'); ver, ln = struct.unpack_from('<HH', data, i+4)
        out.append((tag, ver, data[i+8:i+8+ln])); i += 8 + ln
    assert i == len(data), "trailing bytes"
    return out

def write_chunks(chunks):
    return b''.join(t.encode() + struct.pack('<HH', v, len(p)) + p for t, v, p in chunks)

def parse_bpat(p):
    pats = []
    for k in range(255):
        b = p[k*18:(k+1)*18]
        steps = [dict(pitch=s & 0xf, up=bool(s & 16), down=bool(s & 32), slide=bool(s & 64), acc=bool(s & 128)) for s in b[2:]]
        pats.append(dict(len=b[0], base=b[1], steps=steps))
    return pats

def build_bpat(pats):
    out = bytearray()
    for pt in pats:
        out += bytes([pt['len'], pt['base']])
        for s in pt['steps']:
            out.append((s['pitch'] & 0xf) | s['up'] << 4 | s['down'] << 5 | s['slide'] << 6 | s['acc'] << 7)
    return bytes(out)

def parse_dpat(p):
    pats = []
    for k in range(255):
        b = p[k*33:(k+1)*33]
        pats.append(dict(len=b[0], steps=list(struct.unpack_from('<16H', b, 1))))
    return pats

def build_dpat(pats):
    return b''.join(bytes([pt['len']]) + struct.pack('<16H', *pt['steps']) for pt in pats)

def bass_str(pt):
    rows = []
    for s in pt['steps'][:pt['len']]:
        if s['pitch'] == 0xf: rows.append(' ... '); continue
        n = pt['base'] + s['pitch'] + (12 if s['up'] else 0) - (12 if s['down'] else 0)
        rows.append(f"{NOTE[n%12]:2}{n//12-1}{'/' if s['slide'] else ' '}{'*' if s['acc'] else ' '}")
    return ''.join(rows)

def drum_str(pt):
    return '\n'.join(f"  {d} " + ''.join('x' if st >> i & 1 else '.' for st in pt['steps'][:pt['len']]) for i, d in enumerate(DRUMS))
