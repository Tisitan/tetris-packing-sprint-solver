"""Exact packing of one-sided tetrominoes on boards up to 12 by 12."""

import gc
import os

# Row stride is 13 (12 cells plus one separator bit) to prevent wraparound.
SHAPES = (
    ((1, 2, 3), (13, 26, 39)),
    ((1, 12, 13), (13, 14, 27)),
    ((1, 14, 15), (12, 13, 25)),
    ((1, 13, 14),),
    ((1, 2, 14), (12, 13, 14), (13, 14, 26), (12, 13, 26)),
    ((13, 14, 15), (1, 13, 26), (1, 2, 15), (13, 25, 26)),
    ((11, 12, 13), (13, 26, 27), (1, 2, 13), (1, 14, 27)),
)
IDS = b'0123456789ABCDEFGHIJ'
KIND = {73: 0, 83: 1, 90: 2, 79: 3, 84: 4, 74: 5, 76: 6}
SLOTS = (4, 1, 2, 1024, 56, 192, 768)
TO_BIN = bytes.maketrans(b'.# \n', b'1000')
SEP = (
    b'\n            ', b'\n           ', b'\n          ', b'\n         ',
    b'\n        ', b'\n       ', b'\n      ', b'\n     ', b'\n    ',
    b'\n   ', b'\n  ', b'\n ', b'\n',
)
CHECKER = ((1 << 196) - 1) // 3
ROW_EVEN = 0xFFF * (((1 << 208) - 1) // ((1 << 26) - 1))
COL_EVEN = 0x555 * (((1 << 208) - 1) // ((1 << 13) - 1))
DELTA = (5 << 52) - 1 - (1 << 48) - (1 << 56) - (1 << 104)
SKIP = (1 << 156) * DELTA
NB = (1 << 26) | (1 << 38) | (1 << 40) | (1 << 52)
U4_R = [0] * 13
HIGH_R = [0] * 13

MOVES = []
REACH = 0
for _k, _rots in enumerate(SHAPES):
    for _a, _b, _c in _rots:
        _c1, _c2, _c3 = 39 - _a, 39 - _b, 39 - _c
        _m = (1 << 39) | (1 << _c1) | (1 << _c2) | (1 << _c3)
        REACH |= _m
        _eff = ((1 << 156) + (1 << (4 * _c1)) + (1 << (4 * _c2)) + (1 << (4 * _c3))) * DELTA
        MOVES.append((_m, _k, _eff, (39, _c1, _c2, _c3)))

OPTIONS = {}
OPT1 = {}
SPACIOUS = {}


def corner_moves(loc):
    # Flood from REACH boundary cells (0x1011005001) to detect trapped pockets.
    # Inside REACH, 0xE002000 is the unique valid 4-cell trapped component (T),
    # and 0x200E002000 is the unique valid 5-cell pocket fillable with 1 spare cell.
    fits, s0, s1 = [], [], []
    for mv in MOVES:
        m = mv[0]
        if loc & m == m:
            fits.append(mv)
            r = loc ^ m
            re = r & 0x1011005001
            if re:
                while True:
                    nx = (re | (re << 1) | (re >> 1) | (re << 13) | (re >> 13)) & r
                    if nx == re:
                        break
                    re = nx
            tr = r ^ re
            if not tr or tr == 0xE002000:
                s0.append(mv)
                s1.append(mv)
            elif not (tr & (tr - 1)) or tr == 0x200E002000:
                s1.append(mv)
    SPACIOUS[loc], OPTIONS[loc], OPT1[loc] = fits, s0, s1


END_INFO = SUB_BIT = None
TP = [None] * 16
# Corner T-orientation allowance: (odd_anchor_mask, even_anchor_mask)
# bit 0 = vertical T, bit 1 = horizontal T.
TOK = ((3, 3), (0, 3), (3, 0), (0, 1), (0, 2), (1, 0), (2, 0), (0, 0))


def build_leaves():
    global END_INFO, SUB_BIT, TP
    pairs = ((0, 4), (2, 6), (1, 5), (0, 2), (1, 2), (0, 1), (1, 6), (0, 3), (2, 7), (1, 4))
    kinds = (1, 2, 0, 4, 4, 4, 5, 5, 6, 6)
    s0, s1, sa = [0] * 256, [0] * 256, [0] * 256
    for i, (a, b) in enumerate(pairs):
        m, bi = (1 << a) | (1 << b), 1 << i
        pats = [m]
        for j in range(8):
            if j != a and j != b:
                rb = 1 << j
                pats += [p | rb for p in pats]
        for pat in pats:
            sa[pat] |= bi
            r = pat ^ m
            st = (
                bool(r & 1 and not r & 24)
                + bool(r & 2 and not r & 112)
                + bool(r & 4 and not r & 192)
            )
            if not st:
                s0[pat] |= bi
            if st <= 1:
                s1[pat] |= bi
    z = (0, 1, [0], ())
    t0, th, tv, tnt, t1, t1nt, lo = [[z] + [None] * 53 for _ in range(7)]
    for d, t, md in ((-13, 1, 478), (1, 13, 441), (13, -1, 493), (-1, -13, 607)):
        hk, vk = (~48, ~8) if (d == -13 or d == 13) else (~8, ~48)
        offs = (d - t, 2 * d, d + t, d - 2 * t, 2 * d - t, 3 * d, 2 * d + t, d + 2 * t)
        rk, idxs = 0, [0]
        for o in offs:
            b = 1 << (39 + o)
            rk |= b
            bm = b % md
            idxs += [x + bm - md if x + bm >= md else x + bm for x in idxs]
        subs = [()]
        d39 = 39 + d
        for k, (a, b) in zip(kinds, pairs):
            c2, c3 = 39 + offs[a], 39 + offs[b]
            mv = (
                (1 << 39) | (1 << d39) | (1 << c2) | (1 << c3),
                k,
                ((1 << 156) + (1 << (4 * d39)) + (1 << (4 * c2)) + (1 << (4 * c3))) * DELTA,
                (39, d39, c2, c3),
            )
            subs += [p + (mv,) for p in subs]
        c0, ch, cv, cnt, c1, c1nt, ca = [[0] * md for _ in range(7)]
        for idx, v0, v1, va in zip(idxs, s0, s1, sa):
            c0[idx], ch[idx], cv[idx], cnt[idx] = v0, v0 & hk, v0 & vk, v0 & ~56
            c1[idx], c1nt[idx], ca[idx] = v1, v1 & ~56, va
        j = 40 + d
        for tbl, cx in zip((t0, th, tv, tnt, t1, t1nt, lo), (c0, ch, cv, cnt, c1, c1nt, ca)):
            tbl[j] = (rk, md, cx, subs)
    ei, sb = [None] * 836, [0] * 156
    for i in range(156):
        ei[4 * (53 + i)] = i, 8 << (4 * (52 + i))
        p = i + 39
        sb[i] = 1 << ((((p // 13) & 1) << 1) | ((p % 13) & 1))
    END_INFO, SUB_BIT = ei, sb
    TP = (
        (t0, t0), (tnt, t0), (t0, tnt), (tnt, tv), (tnt, th), (tv, tnt), (th, tnt),
        (t1, t0), (t1nt, t0), (t1, tnt), (t1nt, tnt),
        (t0, t1), (tnt, t1), (t0, t1nt), (tnt, t1nt), (lo, lo),
    )


G_STACKS = [None] * 7
G_HIGH = 0
G_GRID = None


def go0(b, d, a, st):
    mi = (
        0 if st < 2
        else (((5 + (st & 1)) if st < 4 else 2) if st < 64
              else (((3 + (st & 1)) if st < 128 else 1) if not (st & 62) else 0))
    )
    return s_e(b, d, 0, a, TP[mi], TOK[mi], st, 0)


def enter1(b, d, a, rt, njl):
    # With 1 spare cell, checkerboard parity uniquely fixes the hole color (he),
    # which fixes (ne, no); when rt == 0, row/col parity fixes its 4-sublattice.
    df = ((b & CHECKER).bit_count() << 1) - b.bit_count()
    he = 1 if (((df - 1) >> 1) & 1) == (rt & 1) else 0
    dp = df - (1 if he else -1)
    if abs(dp) > (rt << 1):
        return False
    ne = (rt + (dp >> 1)) >> 1
    no = rt - ne
    rp = ((b & ROW_EVEN).bit_count() ^ njl) & 1
    cp = ((b & COL_EVEN).bit_count() ^ njl) & 1
    tm = 3 if not rt else (0 if (ne and no) else (1 if ne else 2))
    al = (8 >> ((rp << 1) | cp)) if not rt else (9 if he else 6)
    return s_e(
        b, d, 1, a, TP[7 + (he << 2) + tm], TOK[7 if tm == 3 else tm],
        (he << 12) | (ne << 7) | (no << 2) | (rp << 1) | cp, al,
    )


def s_e(b, d, h, a, tp, tok, st, al):
    if not a:
        return True
    ends = d & G_HIGH
    if ends:
        best = 11
        while True:
            sh, bit = END_INFO[ends.bit_length()]
            w = b >> sh
            rk, md, ca, su = tp[sh & 1][(w & NB).bit_length()]
            lg = ca[(w & rk) % md] & a
            if not lg:
                if not al or not (al & SUB_BIT[sh]):
                    return False
                mv, pos = (), sh
                break
            sz = lg.bit_count()
            if sz < best:
                mv, pos = su[lg], sh
                if sz == 1:
                    break
                best = sz
            if ends == bit:
                break
            ends ^= bit
        t_ok = 3
    else:
        pos = b.bit_length() - 40
        loc = (b >> pos) & REACH
        ca = OPTIONS if not h else (OPT1 if h == 1 else SPACIOUS)
        mv = ca.get(loc)
        if mv is None:
            corner_moves(loc)
            mv = ca[loc]
        t_ok = tok[pos & 1]
    off = pos << 2
    for m, k, e, cs in mv:
        top = G_STACKS[k]
        if top:
            if k == 4 and h <= 1:
                ih = 1 if m < ((m & -m) << 20) else 0
                if not (t_ok & (2 if ih else 1)):
                    continue
                G_STACKS[k], lab, ch = top
                nb, nd, na = b - (m << pos), d - (e << off), a ^ ch
                if not h:
                    ok = go0(nb, nd, na, (st - (64 if pos & 1 else 2)) ^ ih)
                else:
                    nst = (st - (128 if pos & 1 else 4)) ^ (2 if ih else 1)
                    he, ne, no = nst >> 12, (nst >> 7) & 31, (nst >> 2) & 31
                    tm = 3 if not (ne | no) else (0 if (ne and no) else (1 if ne else 2))
                    nal = (8 >> (nst & 3)) if tm == 3 else al
                    ok = s_e(nb, nd, 1, na, TP[7 + (he << 2) + tm], TOK[7 if tm == 3 else tm], nst, nal)
            else:
                G_STACKS[k], lab, ch = top
                ok = s_e(b - (m << pos), d - (e << off), h, a ^ ch, tp, tok, st, al)
            if ok:
                a0, a1, a2, a3 = cs
                G_GRID[pos + a0] = G_GRID[pos + a1] = G_GRID[pos + a2] = G_GRID[pos + a3] = lab
                return True
            G_STACKS[k] = top
    if al:
        psb = SUB_BIT[pos] if SUB_BIT else (1 << ((((pos + 39) // 13 & 1) << 1) | ((pos + 39) % 13 & 1)))
        if al & psb:
            nb, nd = b - (1 << (pos + 39)), d - (SKIP << off)
            if h == 1:
                ne, no = (st >> 7) & 31, (st >> 2) & 31
                return go0(nb, nd, a, (ne << 6) | (no << 1) | (((st >> 1) & 1) ^ (1 if psb & 3 else 0)))
            if h == 2:
                rt = njl = 0
                t = G_STACKS[4]
                while t:
                    rt += 1
                    t = t[0]
                for k in (5, 6):
                    t = G_STACKS[k]
                    while t:
                        njl += 1
                        t = t[0]
                return enter1(nb, nd, a, rt, njl)
            return s_e(nb, nd, h - 1, a, tp, tok, 0, 15)
    return False


def solve(rows, pieces):
    global G_HIGH, G_GRID
    if type(rows[0]) is str:
        rows = [r.encode('ascii') for r in rows]
        pieces = pieces.encode('ascii')
    R, C = len(rows), len(rows[0])
    raw = SEP[C].join(rows)
    grid = bytearray(b' ' * 39 + raw)
    rb = raw[::-1].translate(TO_BIN)
    free = int(rb, 2) << 39
    fc = free.bit_count()
    spare = fc - 4 * len(pieces)
    if spare < 0:
        return None
    pairs = free & (free >> 1)
    sq = pairs & (pairs >> 13)
    turn = 2 * (sq >> ((len(grid) + 25) // 2)).bit_count() > sq.bit_count()
    if turn:
        grid[39:] = grid[:38:-1]
        rb = rb[::-1]
        free = int(rb, 2) << 39
    u4 = U4_R[R]
    if not u4:
        u = ((1 << (52 * (R + 5))) - 1) // 15
        u4 = u * 4
        U4_R[R], HIGH_R[R] = u4, u * 8
    degrees = u4 + (int(rb, 16) << 156) * DELTA
    G_STACKS[:] = [None] * 7
    av = rt = njl = 0
    for ch, lab in zip(pieces, IDS):
        k = KIND[ch]
        if k == 4:
            rt += 1
        elif k >= 5:
            njl += 1
        t = G_STACKS[k]
        G_STACKS[k] = t, lab, 0 if t else SLOTS[k]
        av |= SLOTS[k]
    high = HIGH_R[R] if len(pieces) > 2 else 0
    if high and END_INFO is None:
        build_leaves()
    G_HIGH = high
    G_GRID = grid

    if spare >= 2:
        ok = s_e(free, degrees, spare, av, TP[15], TOK[0], 0, 15)
    elif spare == 1:
        ok = enter1(free, degrees, av, rt, njl)
    else:
        df = ((free & CHECKER).bit_count() << 1) - fc
        if abs(df) > (rt << 1) or ((df >> 1) ^ rt) & 1:
            ok = False
        else:
            ne = (rt + (df >> 1)) >> 1
            st0 = 0 if not rt else ((ne << 6) | ((rt - ne) << 1) | (((free & ROW_EVEN).bit_count() ^ njl) & 1))
            ok = go0(free, degrees, av, st0)
    if ok:
        if turn:
            grid[39:] = grid[:38:-1]
        out = bytes(grid[39:])
        return (out if C == 12 else out.replace(b' ', b'')) + b'\n'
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
