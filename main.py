"""Exact packing of one-sided tetrominoes on boards up to 12 by 12."""

import gc
import os

# Row stride is 13 (12 cells plus one separator bit) to prevent wraparound.
# Order: I(0), S(1), Z(2), O(3), J(4), L(5), T(6); horiz T tagged as k=7.
SHAPES = (
    ((1, 2, 3), (13, 26, 39)),
    ((1, 12, 13), (13, 14, 27)),
    ((1, 14, 15), (12, 13, 25)),
    ((1, 13, 14),),
    ((13, 14, 15), (1, 13, 26), (1, 2, 15), (13, 25, 26)),
    ((11, 12, 13), (13, 26, 27), (1, 2, 13), (1, 14, 27)),
    ((1, 2, 14), (12, 13, 14), (13, 14, 26), (12, 13, 26)),
)
IDS = b'0123456789ABCDEFGHIJ'
# Maps ASCII piece byte -> (kind index, leaf-availability slot mask).
KIND = {
    73: (0, 4),
    83: (1, 1),
    90: (2, 2),
    79: (3, 1024),
    74: (4, 192),
    76: (5, 768),
    84: (6, 56),
}
TO_BIN = bytes.maketrans(b'.# \n', b'1000')
MIRROR = bytes.maketrans(b'SZJL', b'ZSLJ')
PAD39 = b' ' * 39
SEP = tuple(b'\n' + b' ' * (12 - c) for c in range(13))
UNITS = ((1 << 884) - 1) // 15
U4 = UNITS * 4
HIGH = UNITS * 8
CHECKER = ((1 << 196) - 1) // 3
ROW_EVEN = 0xFFF * (((1 << 208) - 1) // ((1 << 26) - 1))
DELTA = (5 << 52) - 1 - (1 << 48) - (1 << 56) - (1 << 104)
SKIP = (1 << 156) * DELTA
NB = (1 << 26) | (1 << 38) | (1 << 40) | (1 << 52)
CLOSE = 0x600E002000


def _mk(cells, k):
    m = sum(1 << c for c in cells)
    tag = 7 if k == 6 and m < ((m & -m) << 20) else k
    return m, tag, sum(1 << (4 * c) for c in cells) * DELTA, cells


# Corner placements anchored at bit 39, bucketed by neighbors at bits 38 and 26.
REACH = 0
_m1, _m2, _m3 = [], [], []
for _k in (0, 1, 2, 3, 6, 4, 5):
    for _o in SHAPES[_k]:
        _mv = _mk((39, 39 - _o[0], 39 - _o[1], 39 - _o[2]), _k)
        _m = _mv[0]
        REACH |= _m
        _m3.append(_mv)
        if not (_m & (1 << 26)):
            _m1.append(_mv)
        if not (_m & (1 << 38)):
            _m2.append(_mv)
B_MOVES = ((), tuple(_m1), tuple(_m2), tuple(_m3))
OPTIONS = {}
SPACIOUS = {}


def opt_moves(loc):
    safe = []
    for mv in B_MOVES[((loc >> 38) & 1) | ((loc >> 25) & 2)]:
        m = mv[0]
        if loc & m == m:
            r = loc ^ m
            if not (r & CLOSE) & ~((r >> 1) | (r << 1) | (r >> 13) | (r << 13)):
                safe.append(mv)
    OPTIONS[loc] = safe
    return safe


def spa_moves(loc):
    fits = [mv for mv in B_MOVES[((loc >> 38) & 1) | ((loc >> 25) & 2)] if loc & mv[0] == mv[0]]
    SPACIOUS[loc] = fits
    return fits


END_INFO = TIGHT = LOOSE = POP10 = None


def build_leaves():
    global END_INFO, TIGHT, LOOSE, POP10
    pairs = (
        (0, 4, 1), (2, 6, 2), (1, 5, 0), (0, 2, 6), (1, 2, 6),
        (0, 1, 6), (1, 6, 4), (0, 3, 4), (2, 7, 5), (1, 4, 5),
    )
    st_r = [
        (r & 1 and not r & 24) or (r & 2 and not r & 112) or (r & 4 and not r & 192)
        for r in range(256)
    ]
    s0_p, sa_p = [0] * 256, [0] * 256
    for i, (a, b, _) in enumerate(pairs):
        m, bi = (1 << a) | (1 << b), 1 << i
        for pat in range(m, 256):
            if pat & m == m:
                sa_p[pat] |= bi
                if not st_r[pat ^ m]:
                    s0_p[pat] |= bi
    z = (0, 1, [0], ())
    t0, lo = [z] + [None] * 53, [z] + [None] * 53
    for d, t, md in ((-13, 1, 478), (1, 13, 441), (13, -1, 493), (-1, -13, 607)):
        d1 = 39 + d
        d2 = d1 + d
        offs = (d1 - t, d2, d1 + t, d1 - 2 * t, d2 - t, d2 + d, d2 + t, d1 + 2 * t)
        rk, idxs = 0, [0]
        for o in offs:
            b = 1 << o
            rk |= b
            bm = b % md
            idxs += [(x + bm) % md for x in idxs]
        subs = [()]
        for a, b, k in pairs:
            t1 = (_mk((39, d1, offs[a], offs[b]), k),)
            subs += [p + t1 for p in subs]
        c0, ca = [0] * md, [0] * md
        for idx, v0, va in zip(idxs, s0_p, sa_p):
            c0[idx], ca[idx] = v0, va
        j = 40 + d
        t0[j], lo[j] = (rk, md, c0, subs), (rk, md, ca, subs)
    ei = [None] * 836
    for i in range(156):
        ei[4 * (53 + i)] = i, 8 << (4 * (52 + i))
    END_INFO, TIGHT, LOOSE, POP10 = ei, t0, lo, tuple(map(int.bit_count, range(1024)))


G_STACKS = [None] * 7
G_HIGH = 0
G_GRID = None


def enter0(b, d, a):
    rt = njl = 0
    t = G_STACKS[6]
    while t:
        rt += 1
        t = t[0]
    for k in (4, 5):
        t = G_STACKS[k]
        while t:
            njl += 1
            t = t[0]
    df = ((b & CHECKER).bit_count() << 1) - b.bit_count()
    if abs(df) > (rt << 1) or ((df >> 1) ^ rt) & 1:
        return False
    rp = ((b & ROW_EVEN).bit_count() ^ njl) & 1
    if not rt:
        return False if rp else s0(b, d, a, 0)
    ne = (rt + (df >> 1)) >> 1
    return s0(b, d, a, (ne << 6) | ((rt - ne) << 1) | rp)


def s0(b, d, a, st):
    if not a:
        return True
    ends = d & G_HIGH
    if ends:
        best = 11
        ae = a if st & 62 else a & ~56
        ao = a if st >= 64 else a & ~56
        while True:
            sh, bit = END_INFO[ends.bit_length()]
            w = b >> sh
            rk, md, ca, su = TIGHT[(w & NB).bit_length()]
            lg = ca[(w & rk) % md] & (ao if sh & 1 else ae)
            if not lg:
                return False
            sz = POP10[lg]
            if sz < best:
                mv, pos, best = su[lg], sh, sz
                if sz == 1:
                    break
            ends ^= bit
            if not ends:
                break
        is_c = False
    else:
        pos = b.bit_length() - 40
        loc = (b >> pos) & REACH
        mv = OPTIONS.get(loc)
        if mv is None:
            mv = opt_moves(loc)
        is_c = True
    off = pos << 2
    for m, k, e, cs in mv:
        if k < 6:
            top = G_STACKS[k]
            if top:
                G_STACKS[k], lab, ch = top
                if s0(b - (m << pos), d - (e << off), a ^ ch, st):
                    for c in cs:
                        G_GRID[pos + c] = lab
                    return True
                G_STACKS[k] = top
        else:
            top = G_STACKS[6]
            if top:
                if is_c and not ((st >= 64) if pos & 1 else (st & 62)):
                    continue
                ih = k & 1
                if st in (2, 3, 64, 65) and ih != (st & 1):
                    continue
                G_STACKS[6], lab, ch = top
                if s0(b - (m << pos), d - (e << off), a ^ ch, (st - (64 if pos & 1 else 2)) ^ ih):
                    for c in cs:
                        G_GRID[pos + c] = lab
                    return True
                G_STACKS[6] = top
    return False


def sh_s(b, d, h, a):
    if not a:
        return True
    ends = d & G_HIGH
    if ends:
        best = 11
        while True:
            sh, bit = END_INFO[ends.bit_length()]
            w = b >> sh
            rk, md, ca, su = LOOSE[(w & NB).bit_length()]
            lg = ca[(w & rk) % md] & a
            if not lg:
                mv, pos = (), sh
                break
            sz = POP10[lg]
            if sz < best:
                mv, pos, best = su[lg], sh, sz
                if sz == 1:
                    break
            ends ^= bit
            if not ends:
                break
    else:
        pos = b.bit_length() - 40
        loc = (b >> pos) & REACH
        mv = SPACIOUS.get(loc)
        if mv is None:
            mv = spa_moves(loc)
    off = pos << 2
    for m, k, e, cs in mv:
        if k == 7:
            k = 6
        top = G_STACKS[k]
        if top:
            G_STACKS[k], lab, ch = top
            if sh_s(b - (m << pos), d - (e << off), h, a ^ ch):
                for c in cs:
                    G_GRID[pos + c] = lab
                return True
            G_STACKS[k] = top
    nb, nd = b - (1 << (pos + 39)), d - (SKIP << off)
    return enter0(nb, nd, a) if h == 1 else sh_s(nb, nd, h - 1, a)


def solve(rows, pieces):
    global G_HIGH, G_GRID, G_STACKS
    if type(rows[0]) is str:
        rows = [r.encode('ascii') for r in rows]
        pieces = pieces.encode('ascii')
    R, C = len(rows), len(rows[0])
    # Transpose wide boards so row-sweep frontier stays narrow.
    tr = C >= R + 2
    if tr:
        rows = [bytes(c) for c in zip(*rows)]
        pieces = pieces.translate(MIRROR)
        C = R
    raw = SEP[C].join(rows)
    rb = raw[::-1].translate(TO_BIN)
    free = int(rb, 2) << 39
    spare = free.bit_count() - 4 * len(pieces)
    if spare < 0:
        return None
    pairs = free & (free >> 1)
    sq = pairs & (pairs >> 13)
    sq2 = (sq & (sq >> 1)) | (sq & (sq >> 13))
    turn = 2 * (sq2 >> ((len(raw) + 64) >> 1)).bit_count() > sq2.bit_count()
    if turn:
        rb = rb[::-1]
        free = int(rb, 2) << 39
        grid = bytearray(PAD39 + raw[::-1])
    else:
        grid = bytearray(PAD39 + raw)
    degrees = U4 + (int(rb, 16) << 156) * DELTA
    st = [None] * 7
    kd = KIND
    av = 0
    for ch, lab in zip(pieces, IDS):
        k, s = kd[ch]
        t = st[k]
        st[k] = t, lab, 0 if t else s
        av |= s
    G_STACKS = st
    high = HIGH if len(pieces) > 2 else 0
    if high and END_INFO is None:
        build_leaves()
    G_HIGH = high
    G_GRID = grid

    ok = sh_s(free, degrees, spare, av) if spare else enter0(free, degrees, av)
    if ok:
        out = bytes(grid[:38:-1] if turn else grid[39:])
        if C != 12:
            out = out.replace(b' ', b'')
        if tr:
            out = b'\n'.join(map(bytes, zip(*out.split(b'\n'))))
        return out + b'\n'
    return None


def main():
    src = os.getenv('MAKEFUN_INPUT_DIR', '/input')
    dst = os.getenv('MAKEFUN_OUTPUT_DIR', '/output')
    name, = os.listdir(src)
    with open(src + '/' + name, 'rb') as f:
        lines = iter(f.read().splitlines())
    out = []
    for h in lines:
        res = solve([next(lines) for _ in range(int(h[:2]))], next(lines)[::2])
        if res is None:
            raise ValueError('Board has no packing')
        out.append(res)
    with open(dst + '/' + name[:-3] + '.out', 'wb') as f:
        f.writelines(out)


if __name__ == '__main__':
    gc.disable()
    main()
