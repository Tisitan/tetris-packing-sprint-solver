"""Exact packing of one-sided tetrominoes on boards up to 12 by 12."""

import os


# One padding bit after each row prevents any connected piece wrapping.
# Offsets from the first occupied cell of each rotation, in reading order.
SHAPES = {
    'I': ((1, 2, 3), (13, 26, 39)),
    'S': ((1, 12, 13), (13, 14, 27)),
    'Z': ((1, 14, 15), (12, 13, 25)),
    'J': ((13, 14, 15), (1, 13, 26), (1, 2, 15), (13, 25, 26)),
    'T': ((1, 2, 14), (12, 13, 14), (13, 14, 26), (12, 13, 26)),
    'L': ((11, 12, 13), (13, 26, 27), (1, 2, 13), (1, 14, 27)),
    'O': ((1, 13, 14),),
}
IDS = b'0123456789ABCDEFGHIJ'
KIND = {ch: i for i, ch in enumerate(SHAPES)}
BITS = [1 << (39 + i) for i in range(156)]
CHECKER = ((1 << 196) - 1) // 3
TO_BINARY = bytes.maketrans(b'.# \n', b'1000')
CELLS = {}
MOVES = []
REACH = 0
LEAVES = {d: [] for d in (-13, -1, 1, 13)}
for kind, rotations in enumerate(SHAPES.values()):
    for offsets in rotations:
        cells = (0, *offsets)
        mask = sum(1 << d for d in cells)
        CELLS[mask] = cells
        REACH |= mask
        MOVES.append((mask, kind))

        # With only one free neighbour the selected cell must be a leaf
        # of its tetromino. Group such placements by the edge direction.
        for anchor in cells:
            edges = [d for d in LEAVES if anchor + d in cells]
            if len(edges) == 1:
                shifted = mask << (39 - anchor)
                CELLS[shifted] = tuple(39 + d - anchor for d in cells)
                LEAVES[edges[0]].append((shifted, kind))

OPTIONS = {}
TABLES = {}
# Each direction has the same ten slots, grouped by letter. A bit for
# each slot lets one popcount filter by stock and count rotations.
SLOTS = [0] * 7
for direction, moves in LEAVES.items():
    reach = 0
    for i, (mask, kind) in enumerate(moves):
        reach |= mask
        SLOTS[kind] |= 1 << i
    TABLES[1 << (39 + direction)] = (reach, moves, {})
NEIGHBOURS = sum(TABLES)


def leaf_options(local, rotations, cache):
    options = []
    slots = 0
    for i, move in enumerate(rotations):
        if move[0] & local == move[0]:
            options.append(move)
            slots |= 1 << i
    cache[local] = result = slots, options
    return result


def solve(rows, pieces):
    # Share offsets between the bitboard and the output. Three empty
    # rows of padding keep all shifts nonnegative for upward placements.
    separator = '\n' + ' ' * (12 - len(rows[0]))
    grid = bytearray(' ' * 39 + separator.join(rows) + '\n', 'ascii')
    free = int(grid.translate(TO_BINARY)[::-1], 2)
    spare = free.bit_count() - 4 * len(pieces)
    if spare < 0:
        return None
    ids = [[] for key in SHAPES]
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
    available = 0
    for k in range(7):
        if counts[k]:
            available |= SLOTS[k]

    def search(board, holes, left, available):
        if not left:
            return True
        west = board << 1
        east = board >> 1
        north = board << 13
        south = board >> 13
        horizontal = west | east
        vertical = north | south
        isolated = board & ~(horizontal | vertical)
        if isolated:
            if not holes:
                return False
            holes -= isolated.bit_count()
            if holes < 0:
                return False
            board ^= isolated

        # Removing isolated cells cannot change another cell's degree.
        # Eliminate all cells with two or more neighbours in parallel.
        ends = board & ~((west & east) | (north & south) | (horizontal & vertical))
        if ends:
            best = 11
            while ends:
                shift = ends.bit_length() - 40
                window = board >> shift
                reach, rotations, cache = TABLES[window & NEIGHBOURS]
                local = window & reach
                try:
                    slots, options = cache[local]
                except KeyError:
                    slots, options = leaf_options(local, rotations, cache)
                size = (slots & available).bit_count()
                bit = BITS[shift]
                if size < best:
                    moves, cell, pos = options, bit, shift
                    best = size
                    if not size or (size == 1 and not holes):
                        break
                ends ^= bit
        else:
            # Every piece covering the first cell must start there.
            cell = board & -board
            pos = cell.bit_length() - 1
            local = (board >> pos) & REACH
            moves = OPTIONS.get(local)
            if moves is None:
                OPTIONS[local] = moves = [(m, k) for m, k in MOVES if local & m == m]
        for mask, k in moves:
            n = counts[k]
            if n:
                counts[k] = n - 1
                remaining = available if n > 1 else available ^ SLOTS[k]
                if search(board ^ (mask << pos), holes, left - 1, remaining):
                    a, b, c, d = CELLS[mask]
                    grid[pos + a] = grid[pos + b] = grid[pos + c] = grid[pos + d] = ids[k].pop()
                    return True
                counts[k] = n
        # This alternative also applies at corners, even if pieces fit.
        if holes:
            return search(board ^ cell, holes - 1, left, available)
        return False

    success = search(free, spare, len(pieces), available)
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
    main()
