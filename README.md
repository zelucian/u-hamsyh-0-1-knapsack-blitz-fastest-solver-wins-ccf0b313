# 0/1 Knapsack Blitz: Fastest Solver Wins

[![Bounty](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![Rank](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/zelucian/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/rank.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![Reward](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/zelucian/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/reward.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)

A single-file Python 3.13 (standard library only) solver in `main.py`. It
reads the batch from the sole file in `/input/<id>.in` and writes one answer
per test case to `/output/<id>.out` (with a stdin/stdout fallback for local
testing).

## Method

Each case first drops items that can never be taken (`weight > W`) or never
help (`value == 0`). Then, per case:

- **Everything fits** — if the total usable weight is at most `W`, the answer
  is the total value; no search at all.
- **Item truncation** (large inputs) — at most `W // w` items of weight `w`
  can ever be taken, so only the highest-value ones per weight are kept;
  symmetrically, only the lightest items per value that can fit together are
  kept. With 15,000 items and capacity 133 this leaves only ~650 items, and
  sometimes the survivors all fit, settling the case immediately.
- **Binary-split bundling** — identical items are merged into bundles of
  1, 2, 4, ... copies, preserving the optimum with far fewer items.
- **Pareto frontier sweep (tried first when the fallback looks expensive)** —
  keep only non-dominated `(weight, value)` subset sums, merging the frontier
  with a shifted copy of itself per item (Timsort merges the two sorted runs
  in C) and pruning dominated pairs. On typical data the frontier stays tiny
  and this finishes orders of magnitude faster than DP. A work budget plus a
  projection check (remaining items × current frontier size) abort the sweep
  early whenever it looks like it would lose to the guaranteed method, so
  crafted exploding frontiers only waste a bounded slice of work.
- **Guaranteed fallback, chosen by estimated work** — meet-in-the-middle with
  Pareto pruning (~2^(n/2) pairs) when that estimate beats DP, otherwise a
  one-dimensional DP over capacity (`dp[c]` = best value) when `W <= V`, or
  over value (`dp[v]` = lightest weight) when `V < W`. The problem guarantee
  (`n <= 30`, or `n·W <= 2,000,000`, or `n·V <= 2,000,000`, or everything
  fits) keeps the fallback sane. Both DPs only touch the range reachable so
  far (lightest/smallest-value items first), and the capacity DP uses an
  explicit descending loop for small capacities and slice comprehensions for
  larger ones.
- **Fast parsing** — streaming `map(int, data.split())`, converting tokens
  lazily as cases are consumed.

## Testing

Correctness was checked against brute force on randomized small cases in
every regime (huge-capacity meet-in-the-middle, small-capacity DP,
small-value DP, duplicate-heavy, all-fit, mixed batches of 300 cases), plus
edge cases: `N = 0`, `W = 0`, all items too heavy, zero values, identical
items, exact fits, and huge weights/values/capacity. The frontier sweep was
also compared directly against brute force on 200 random cases (including
with tiny abort budgets, where it must return either `None` or the exact
answer), and the truncation step against plain DP on 60 large random cases.
Stdin fallback and empty input were exercised via subprocess.

Representative local benchmarks (sandbox CPU is throttled, so treat these as
approximate; best observed runs):

| Case | Time |
| --- | --- |
| 1,500 small cases (N 1–12) | ~15 ms |
| 2,000 tiny cases | ~4 ms |
| n = 15,000, W = 133 (n·W ≈ 2·10⁶) | ~28 ms |
| 4 × n = 15,000, W = 33 (60,000 items) | ~195 ms |
| n = 100, W = 20,000 (n·W = 2·10⁶) | ~1 ms (frontier) |
| n = 2,000, W = 1,000 (n·W = 2·10⁶) | ~205 ms |
| n = 2,000, total value ≈ 2,000 (DP over value) | ~130–210 ms |
| n = 30, huge W/V | ~0.8 ms (frontier) |
| 200 cases of n = 30, huge W/V | ~530 ms |
| Adversarial n = 30, weight = value (frontier aborts → MITM) | ~190 ms |

## Development rounds

1. **Baseline DP / meet-in-the-middle / bundling.** Brute-force tests passed
   in all regimes, but benchmarks exposed weak spots: DP over value with
   slice comprehensions took ~709 ms on an n = 2,000 case, meet-in-the-middle
   at n = 30 took ~115 ms, and n = 100 / W = 20,000 DP took ~198 ms even
   though the Pareto frontier there is tiny.
2. **Frontier sweep + bounded DPs.** Added the budgeted Pareto frontier with
   projection abort, bounded-range DP updates (a prototype of the bounded
   capacity DP had a stale-tail bug — caught because its answer disagreed
   with the unbounded DP — fixed with lazy tail filling), an explicit loop
   for DP over value, and a loop/comprehension split by capacity size.
   n = 30 dropped to ~0.8 ms and n = 100 / W = 20,000 to ~1 ms. Weakness
   found: an unbounded frontier on crafted weight = value data explodes
   exponentially (it OOM-killed a micro-benchmark), and the abort budget
   still wasted noticeable time before falling back to meet-in-the-middle.
3. **Budget, parsing, and truncation.** Lowered the frontier budget when
   meet-in-the-middle is the fallback (adversarial case ~500 ms → ~190 ms),
   switched to streaming token parsing and plain tuple sorting in Pareto
   pruning, and added per-weight/per-value item truncation. The
   15,000-item case dropped from ~295 ms to ~28 ms, and an n = 2,000
   unit-value case collapsed to ~2 ms because the truncated survivors all
   fit. All correctness suites were re-run after each round.
