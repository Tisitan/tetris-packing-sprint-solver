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

A padded integer bitboard tracks free cells. The solver uses the number
of open 2×2 squares in each half to decide whether to turn the board
180 degrees. This favors starting on the more constrained side.

A second integer stores four bits per cell. Subtracting a placement's
precomputed effect updates all neighbor counts at once. The high bits
identify isolated cells and cells with just one free neighbor. Isolated
cells consume the spare-cell budget. A piece covering a one-neighbor cell
must use that edge. A local lookup and a bit count select the cell with
the fewest options. With no such cells the search takes the last free
cell in reading order.

At the selected cell, the search tries every fitting rotation of each
available shape and, whenever the budget allows, leaving the cell empty.
When all free cells must be covered, the solver discards moves that
strand a nearby cell. Equal letters share a stack of labels, so the
search never branches on which identical copy to use. Fixed traversal
order makes output deterministic.
There are no search cutoffs. The competition guarantees solvable inputs.
For an impossible board, `solve(rows, pieces)` returns `None`.

## Check the public examples

With `KIT` set to the unpacked competition kit, run from the repository root.

```sh
node "$KIT/cli/makefun.mjs" grade-local --kit "$KIT" --bot "$PWD" --driver process --worktree
```
