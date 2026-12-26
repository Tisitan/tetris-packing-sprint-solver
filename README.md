# Exact tetromino packing

[![make.fun](https://make.fun/badge/u-kin-tetris-packing-speed-sprint-fastest-exact-8fcb2991.svg)](https://make.fun/bounty/u-kin-tetris-packing-speed-sprint-fastest-exact-8fcb2991)
[![Rank](https://make.fun/badge/u-kin-tetris-packing-speed-sprint-fastest-exact-8fcb2991/Tisitan/tetris-packing-sprint-solver/rank.svg)](https://make.fun/bounty/u-kin-tetris-packing-speed-sprint-fastest-exact-8fcb2991)
[![Reward](https://make.fun/badge/u-kin-tetris-packing-speed-sprint-fastest-exact-8fcb2991/Tisitan/tetris-packing-sprint-solver/reward.svg)](https://make.fun/bounty/u-kin-tetris-packing-speed-sprint-fastest-exact-8fcb2991)

Python 3.13, standard library only for [make.fun](https://make.fun/bounty/u-kin-tetris-packing-speed-sprint-fastest-exact-8fcb2991). Run `python3.13 -P -s main.py` with one
`/input/<id>.in` file and a writable `/output` directory. The process driver
can override these paths with `MAKEFUN_INPUT_DIR` and `MAKEFUN_OUTPUT_DIR`.

Each instance consists of `R C K`, then R rows of dots and blocked cells
(`#`), then K space-separated piece letters. The solver reads to EOF and
writes all packings to `<id>.out` in order, without separators. Labels
`0`–`9` and `A`–`J` follow input order. Unused cells stay empty (`.`).

## Search

A padded integer bitboard tracks free cells. Shifts find isolated cells
and cells with one free neighbor. Isolated cells consume the spare-cell
budget. At a one-neighbor cell, the piece must use that edge. A local
lookup and a bit count rank these cells by how many placements remain.
If there are none of these cells, the search selects the first free cell.

At the selected cell, the search tries every fitting rotation of each
available shape and, whenever the budget allows, leaving the cell empty.
These choices cover every possible packing. Equal letters share a count
until a solution is found. Fixed traversal order makes output deterministic.
There are no search cutoffs. The competition guarantees solvable inputs.
For an impossible board, `solve(rows, pieces)` returns `None`.

## Check the public examples

With `KIT` set to the unpacked competition kit, run from the repository root.

```sh
node "$KIT/cli/makefun.mjs" grade-local --kit "$KIT" --bot "$PWD" --driver process --worktree
```
