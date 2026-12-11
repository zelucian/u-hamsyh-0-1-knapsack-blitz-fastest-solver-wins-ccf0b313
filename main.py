#!/usr/bin/env python3
"""0/1 Knapsack Blitz solver.

Method selection, per test case, after dropping items that can never be
taken (weight > W) or never help (value == 0):
  * If every remaining item fits at once, the answer is just the total
    value -- no search is needed at all.
  * Otherwise we compare the estimated work of meet-in-the-middle
    (about 2**(n/2) subset pairs, Pareto-pruned) against the estimated
    work of a one-dimensional DP (n times the smaller of capacity W and
    total value V).  Whichever estimate is smaller wins, so tiny cases
    with a huge capacity use meet-in-the-middle while cases with many
    items but a small capacity/value range use DP.
  * The DP itself runs over capacity when W <= V (dp[c] = best value)
    and over value when V < W (dp[v] = lightest weight achieving v),
    because the problem guarantees at least one of those products is
    small whenever n > 30 and not everything fits.
  * Identical items are merged into binary-split bundles before DP,
    which turns e.g. 15000 copies of one item into ~14 bundle items.
  * Before committing to DP or meet-in-the-middle we first try a Pareto
    frontier sweep (keep only non-dominated weight/value pairs).  On
    typical data the frontier stays tiny and finishes orders of
    magnitude faster; a work budget plus a projection check (remaining
    items times current frontier size) abort the sweep early whenever
    it looks like it would lose to the guaranteed method, so the
    worst case is only a bounded slice of wasted work.
"""

import os
from bisect import bisect_right
from collections import Counter


def _pareto(pairs):
    """Keep only non-dominated (weight, value) pairs, sorted by weight.

    After sorting by weight ascending, a pair is useful only if its
    value exceeds every value seen at a smaller or equal weight; the
    survivors have strictly increasing weight and value.
    """
    # Plain tuple sort (weight, then value ascending) avoids a key
    # lambda call per pair; for equal weights only the last, largest
    # value survives because earlier ones cannot beat the running best
    # once it is recorded -- the replace branch handles that case.
    pairs.sort()
    kept_w = []
    kept_v = []
    best_v = -1
    for w, v in pairs:
        if v > best_v:
            if kept_w and kept_w[-1] == w:
                kept_v[-1] = v
            else:
                kept_w.append(w)
                kept_v.append(v)
            best_v = v
    return kept_w, kept_v


def _subsets(items, cap):
    """All subset (weight, value) pairs of items with weight <= cap."""
    pairs = [(0, 0)]
    for w, v in items:
        pairs += [(pw + w, pv + v) for pw, pv in pairs if pw + w <= cap]
    return pairs


def _meet_in_the_middle(items, cap):
    mid = len(items) // 2
    left = _subsets(items[:mid], cap)
    right_w, right_v = _pareto(_subsets(items[mid:], cap))
    best = 0
    for w, v in left:
        # right_v is increasing, so the heaviest affordable right subset
        # is also the most valuable one.
        idx = bisect_right(right_w, cap - w) - 1
        total = v + right_v[idx]
        if total > best:
            best = total
    return best


def _bundle(items, cap):
    """Merge identical items into binary-split bundles for DP.

    k copies of (w, v) become bundles of 1, 2, 4, ... copies; any count
    up to k is representable, so the optimum is unchanged while the item
    count drops sharply when duplicates abound.  Copies beyond what the
    capacity could ever hold are discarded first.
    """
    counts = Counter(items)
    if len(counts) == len(items):
        return items
    bundled = []
    for (w, v), k in counts.items():
        max_copies = cap // w
        if k > max_copies:
            k = max_copies
        take = 1
        while k:
            use = take if take < k else k
            bundled.append((w * use, v * use))
            k -= use
            take <<= 1
    return bundled


def _frontier(items, cap, budget):
    """Pareto frontier sweep; return the optimum or None if aborted.

    pairs holds the non-dominated (weight, value) subset sums so far,
    sorted by weight with strictly increasing values, so the last pair
    is the best achievable value.  Each item merges the frontier with a
    shifted copy of itself (Timsort merges the two sorted runs in C)
    and prunes dominated pairs.  The sweep aborts when the work done
    exceeds budget, or when projecting the current frontier size over
    the remaining items already exceeds it -- that projection is what
    keeps saturated frontiers (many items, small capacity) from wasting
    more than a few thousand steps before falling back to DP.
    """
    pairs = [(0, 0)]
    work = 0
    remaining = len(items)
    for wi, vi in items:
        remaining -= 1
        shifted = [(w + wi, v + vi) for w, v in pairs if w + wi <= cap]
        work += len(pairs) + len(shifted)
        if work > budget or work + remaining * 2 * len(pairs) > budget:
            return None
        kept = []
        kept_append = kept.append
        best_v = -1
        for w, v in sorted(pairs + shifted):
            if v > best_v:
                if kept and kept[-1][0] == w:
                    kept[-1] = (w, v)
                else:
                    kept_append((w, v))
                best_v = v
        pairs = kept
    return pairs[-1][1]


def _dp_capacity(items, cap):
    """dp[c] = maximum value achievable with total weight at most c.

    Items are processed lightest-first and each update only touches
    capacities up to the total weight seen so far (hi): beyond that the
    answer is simply "take everything", a constant tail we fill in
    lazily (each index is filled once overall).  Small capacities use
    an explicit descending loop, where slice/zip overhead would
    dominate; larger ones use a slice comprehension whose RHS copies
    give 0/1 semantics at C-loop speed.
    """
    dp = [0] * (cap + 1)
    processed = 0
    valid = 0
    if cap <= 512:
        for w, v in sorted(items):
            hi = processed + w
            if hi > cap:
                hi = cap
            if hi > valid:
                dp[valid + 1:hi + 1] = [dp[valid]] * (hi - valid)
                valid = hi
            for c in range(hi, w - 1, -1):
                nv = dp[c - w] + v
                if nv > dp[c]:
                    dp[c] = nv
            processed += w
    else:
        for w, v in sorted(items):
            hi = processed + w
            if hi > cap:
                hi = cap
            if hi > valid:
                dp[valid + 1:hi + 1] = [dp[valid]] * (hi - valid)
                valid = hi
            dp[w:hi + 1] = [a if a >= b + v else b + v
                            for a, b in zip(dp[w:hi + 1], dp)]
            processed += w
    return dp[cap]


def _dp_value(items, cap, total_value):
    """dp[v] = minimum weight achieving value v (cap+1 = unreachable).

    Items are processed smallest-value-first and each update only
    touches values up to the total value seen so far, which halves the
    cell count on average.  An explicit descending loop beats slice
    comprehensions here because the stored weights are huge integers
    and the slices would be nearly the whole array every time.
    """
    inf = cap + 1
    dp = [inf] * (total_value + 1)
    dp[0] = 0
    processed = 0
    for w, v in sorted(items, key=lambda p: p[1]):
        hi = processed + v
        for val in range(hi, v - 1, -1):
            nw = dp[val - v] + w
            if nw < dp[val]:
                dp[val] = nw
        processed = hi
    for value in range(total_value, -1, -1):
        if dp[value] <= cap:
            return value
    return 0


def _truncate(items, cap, by_weight):
    """Drop items that no optimal solution can use, for large inputs.

    By weight: at most cap // w items of weight w can ever be taken, so
    only the highest-value ones of each weight matter (any solution
    using a dropped item can swap in a kept one of equal weight and at
    least equal value).  With 15000 items and capacity 133 this keeps
    only about 650 items.  By value: only the lightest items of each
    value matter, and only as many as can fit in the capacity together.
    Returns (items, total_weight, total_value) for the survivors.
    """
    kept = []
    kept_append = kept.append
    total_weight = 0
    total_value = 0
    if by_weight:
        current_w = None
        limit = 0
        taken = 0
        for w, v in sorted(items, key=lambda p: (p[0], -p[1])):
            if w != current_w:
                current_w = w
                limit = cap // w
                taken = 0
            if taken < limit:
                kept_append((w, v))
                total_weight += w
                total_value += v
                taken += 1
    else:
        current_v = None
        weight_sum = 0
        for w, v in sorted(items, key=lambda p: (p[1], p[0])):
            if v != current_v:
                current_v = v
                weight_sum = 0
            if weight_sum + w <= cap:
                kept_append((w, v))
                total_weight += w
                total_value += v
                weight_sum += w
    return kept, total_weight, total_value


def _solve_case(items, cap, total_weight, total_value):
    if not items:
        return 0
    if total_weight <= cap:
        return total_value
    if len(items) > 300:
        items, total_weight, total_value = _truncate(
            items, cap, by_weight=cap <= total_value)
        if total_weight <= cap:
            return total_value
    if len(items) > 30:
        items = _bundle(items, cap)
    n = len(items)
    dp_span = cap if cap < total_value else total_value
    dp_cells = n * (dp_span + 1)
    # Meet-in-the-middle costs roughly 2**(n/2) pair operations; DP costs
    # roughly n * span cell updates.  Pick the cheaper estimate as the
    # guaranteed fallback.  The problem guarantee (n <= 30 or
    # n * span <= 2_000_000 here) keeps both sane.
    use_mitm = n <= 34 and (1 << ((n + 1) // 2)) <= dp_cells
    # Try the Pareto frontier first when the fallback looks expensive
    # enough to be worth beating; its budget is a fraction of the
    # fallback's estimated work (frontier steps cost a few times a DP
    # cell), capped so a crafted exploding frontier wastes little.
    alt_work = (1 << ((n + 1) // 2)) if use_mitm else dp_cells
    if alt_work > 20000:
        budget = dp_cells // 4
        if budget > 300000:
            budget = 300000
        if use_mitm and budget > 80000:
            budget = 80000
        if budget < 20000:
            budget = 20000
        answer = _frontier(items, cap, budget)
        if answer is not None:
            return answer
    if use_mitm:
        return _meet_in_the_middle(items, cap)
    if cap <= total_value:
        effective_cap = cap if cap < total_weight else total_weight
        return _dp_capacity(items, effective_cap)
    return _dp_value(items, cap, total_value)


def solve(data):
    """Parse the whole batch and return the answer text (T lines)."""
    # Streaming map(int, ...) over the split tokens avoids building a
    # list of every integer in the batch; tokens are converted lazily
    # as cases are consumed.
    tokens = iter(map(int, data.split()))
    nxt = tokens.__next__
    try:
        t = nxt()
    except StopIteration:
        return ""
    out_lines = []
    append = out_lines.append
    for _ in range(t):
        n = nxt()
        cap = nxt()
        items = []
        items_append = items.append
        total_weight = 0
        total_value = 0
        for _ in range(n):
            w = nxt()
            v = nxt()
            if w <= cap and v:
                items_append((w, v))
                total_weight += w
                total_value += v
        append(str(_solve_case(items, cap, total_weight, total_value)))
    return "\n".join(out_lines) + ("\n" if out_lines else "")


def main():
    in_dir = "/input"
    names = []
    if os.path.isdir(in_dir):
        names = [name for name in os.listdir(in_dir) if name.endswith(".in")]
        if not names:
            names = [name for name in os.listdir(in_dir)
                     if os.path.isfile(os.path.join(in_dir, name))]
    if names:
        name = sorted(names)[0]
        with open(os.path.join(in_dir, name), "rb") as fh:
            data = fh.read()
        result = solve(data)
        out_name = name[:-3] + ".out" if name.endswith(".in") else name + ".out"
        os.makedirs("/output", exist_ok=True)
        with open(os.path.join("/output", out_name), "w") as fh:
            fh.write(result)
    else:
        # Local fallback: stdin -> stdout (handy for manual testing).
        import sys
        sys.stdout.write(solve(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
