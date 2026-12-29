"""Exact packing of one-sided tetrominoes on boards up to 12 by 12."""

import gc
import os

# One padding bit after each row prevents any connected piece wrapping.
# Offsets from the first occupied cell of each rotation, in reading order.
SHAPES = {
    'I': ((1, 2, 3), (13, 26, 39)),
    'S': ((1, 12, 13), (13, 14, 27)),
    'Z': ((1, 14, 15), (12, 13, 25)),
    'O': ((1, 13, 14),),
    'T': ((1, 2, 14), (12, 13, 14), (13, 14, 26), (12, 13, 26)),
    'J': ((13, 14, 15), (1, 13, 26), (1, 2, 15), (13, 25, 26)),
    'L': ((11, 12, 13), (13, 26, 27), (1, 2, 13), (1, 14, 27)),
}
IDS = b'0123456789ABCDEFGHIJ'
KIND = {ch: i for i, ch in enumerate(SHAPES)}
# The bitboard has 39 leading cells. The degree fields have one more
# row of padding so even the top neighbour has a nonnegative index.
END_INFO = [None] * (4 * 209)
for i in range(156):
    bit = 8 << (4 * (52 + i))
    END_INFO[bit.bit_length()] = i, bit
UNITS = ((1 << (4 * 221)) - 1) // 15
HIGH = UNITS * 8
CHECKER = ((1 << 196) - 1) // 3
TO_BINARY = bytes.maketrans(b'.# \n', b'1000')

# Multiplication adds 5 at each free cell and subtracts 1 at each
# neighbour. With a starting value of 4 no field borrows or overflows.
DELTA = (5 << 52) - 1 - (1 << 48) - (1 << 56) - (1 << 104)


def impact(cells):
    # Four bits per cell hold 4 - degree + 5 * free. The high bit
    # marks precisely the free cells with at most one free neighbour.
    field = sum(1 << (4 * d) for d in cells)
    return field * DELTA


# Turn the first-cell templates 180 degrees to anchor at the last cell.
MOVES = []
REACH = 0
for kind, rotations in enumerate(SHAPES.values()):
    for offsets in rotations:
        cells = tuple(39 - x for x in (0, *offsets))
        mask = sum(1 << d for d in cells)
        REACH |= mask
        MOVES.append((mask, kind, impact(cells), cells))

OPTIONS = {}
TIGHT = {}
LOOSE = {}
NEIGHBOURS = sum(1 << (39 + d) for d in (-13, -1, 1, 13))
SLOTS = [0] * 7
SKIP = impact((39,))
SIZES = [i.bit_count() for i in range(1024)]
MODULUS = 1085


def build_leaves():
    # With one neighbour D, every piece uses the first edge. Number
    # the other reachable cells as below, rotating with that edge.
    #     5
    #   4 1 6
    # 3 0 D 2 7
    #     *
    # The remaining two cells either touch each other or both touch D.
    pairs = ((1, 5), (0, 4), (2, 6), (0, 2), (1, 2), (0, 1),
             (1, 6), (0, 3), (2, 7), (1, 4))
    kinds = [KIND[ch] for ch in 'ISZTTTJJLL']
    masks = [(1 << a) | (1 << b) for a, b in pairs]
    for i, k in enumerate(kinds):
        SLOTS[k] |= 1 << i

    # Cells 0, 1, 2 have all their possible neighbours in the window.
    # If any is stranded, this move requires at least one spare cell.
    slots = []
    for pattern in range(256):
        safe = all_moves = 0
        for i, mask in enumerate(masks):
            if pattern & mask == mask:
                all_moves |= 1 << i
                rest = pattern ^ mask
                if not ((rest & 1 and not rest & 24) or
                        (rest & 2 and not rest & 112) or
                        (rest & 4 and not rest & 192)):
                    safe |= 1 << i
        slots.append((safe, all_moves))

    for d, t in ((-13, 1), (1, 13), (13, -1), (-1, -13)):
        offsets = (d - t, 2*d, d + t, d - 2*t, 2*d - t, 3*d, 2*d + t, d + 2*t)
        keys = [0]
        for offset in offsets:
            bit = 1 << (39 + offset)
            keys += [x | bit for x in keys]
        # Index the ordered rotation subsets by their ten-bit slot mask.
        subsets = [()]
        for k, (a, b) in zip(kinds, pairs):
            cells = (39, 39 + d, 39 + offsets[a], 39 + offsets[b])
            move = (sum(1 << x for x in cells), k, impact(cells), cells)
            subsets += [prefix + (move,) for prefix in subsets]
        # The eight offsets give distinct residues for all 256 subsets
        # in each direction. Check this when building the direct index.
        tight = [None] * MODULUS
        loose = [None] * MODULUS
        for key, value in zip(keys, slots):
            index = key % MODULUS
            assert tight[index] is None
            tight[index], loose[index] = value
        TIGHT[1 << (39 + d)] = keys[-1], tight, subsets
        LOOSE[1 << (39 + d)] = keys[-1], loose, subsets

    # An isolated cell has no legal placement.
    TIGHT[0] = LOOSE[0] = (0, [0], ())


def solve(rows, pieces):
    # Share offsets between the bitboard and the output. Three empty
    # rows of padding keep all shifts nonnegative for upward placements.
    separator = '\n' + ' ' * (12 - len(rows[0]))
    grid = bytearray(' ' * 39 + separator.join(rows) + '\n', 'ascii')
    binary = grid.translate(TO_BINARY)[::-1]
    free = int(binary, 2)
    degrees = 4 * UNITS + int(binary, 16) * DELTA
    spare = free.bit_count() - 4 * len(pieces)
    if spare < 0:
        return None
    ids = [[], [], [], [], [], [], []]
    for ch, label in zip(pieces, IDS):
        ids[KIND[ch]].append(label)
    counts = list(map(len, ids))
    if not spare:
        # A T contributes one extra or one fewer black cell. All other
        # tetrominoes cover exactly two of each colour.
        delta = abs((free & CHECKER).bit_count() - 2 * len(pieces))
        tees = counts[KIND['T']]
        if delta > tees or (tees - delta) & 1:
            return None
    # For very small problems the corner search alone is cheap enough
    # to avoid setting up the leaf tables.
    high = HIGH if len(pieces) > 2 else 0
    if high and not TIGHT:
        build_leaves()
    available = 0
    for k in range(7):
        if counts[k]:
            available |= SLOTS[k]

    def search(board, degrees, holes, left, available):
        if not left:
            return True
        ends = degrees & high
        if ends:
            best = 11
            tables = LOOSE if holes else TIGHT
            while ends:
                shift, bit = END_INFO[ends.bit_length()]
                window = board >> shift
                reach, cache, subsets = tables[window & NEIGHBOURS]
                legal = cache[(window & reach) % MODULUS] & available
                if not legal:
                    if not holes:
                        return False
                    return search(board ^ (1 << (shift + 39)),
                                  degrees - (SKIP << (4 * shift)),
                                  holes - 1, left, available)
                size = SIZES[legal]
                if size < best:
                    moves, pos = subsets[legal], shift
                    best = size
                    if size == 1:
                        break
                ends ^= bit
        else:
            # The last free cell must be last in its placement.
            pos = board.bit_length() - 40
            local = (board >> pos) & REACH
            moves = OPTIONS.get(local)
            if moves is None:
                OPTIONS[local] = moves = [m for m in MOVES if local & m[0] == m[0]]
        offset = 4 * pos
        for mask, k, effect, cells in moves:
            n = counts[k]
            if n:
                counts[k] = n - 1
                remaining = available if n > 1 else available ^ SLOTS[k]
                if search(board ^ (mask << pos), degrees - (effect << offset),
                          holes, left - 1, remaining):
                    a, b, c, d = cells
                    grid[pos + a] = grid[pos + b] = grid[pos + c] = grid[pos + d] = ids[k].pop()
                    return True
                counts[k] = n
        # This alternative also applies at corners, even if pieces fit.
        if holes:
            return search(board ^ (1 << (pos + 39)), degrees - (SKIP << offset),
                          holes - 1, left, available)
        return False

    success = search(free, degrees, spare, len(pieces), available)
    del search  # Release the recursive closure and its board immediately.
    if success:
        return bytes(grid).replace(b' ', b'')
    return None


def main():
    source = os.getenv('MAKEFUN_INPUT_DIR', '/input')
    target = os.getenv('MAKEFUN_OUTPUT_DIR', '/output')
    name, = os.listdir(source)
    with open(source + '/' + name) as f:
        lines = iter(f.read().splitlines())
    answers = []
    for head in lines:
        rows = [next(lines) for _ in range(int(head.split()[0]))]
        result = solve(rows, next(lines)[::2])
        if result is None:
            raise ValueError('Board has no packing')
        answers.append(result)
    with open(target + '/' + name[:-3] + '.out', 'wb') as f:
        f.writelines(answers)


if __name__ == '__main__':
    gc.disable()  # The recursive closure is explicitly released in solve.
    main()
