"""Scaling experiments for Section 4d-i/ii.

Theory (unchanged): N=4..10 queens table (solutions / nodes / time).
Streets (new, fixed 6x6 map): k = L..optimal sweep per range R
(branches / time / covered?), plus optimal k/cost across R=1..4.
Space stays O(N) for queens, O(S) for streets (S = street cells).

Copy the printed markdown tables straight into the report.
Known counts guard against solver bugs.
"""

from solver import NQueensSolver, KNOWN_COUNTS
from cctv_scenario import DEMO_MAP, find_min_cover, street_buildings, street_cells


def run(n_list=(4, 5, 6, 7, 8, 9, 10)):
    rows = []
    for n in n_list:
        solver = NQueensSolver(n)
        sols, nodes, secs = solver.solve_all()
        expected = KNOWN_COUNTS.get(n)
        ok = "OK" if expected == len(sols) else f"MISMATCH(exp {expected})"
        rows.append((n, len(sols), nodes, secs, ok))
        print(f"N={n:2d}  solutions={len(sols):4d}  nodes={nodes:8d}  time={secs:8.4f}s  {ok}")
    return rows


def markdown(rows):
    out = ["| N | Solutions | Nodes visited | Time (s) |", "|---|-----------|----------------|----------|"]
    for n, s, nd, t, _ in rows:
        out.append(f"| {n} | {s} | {nd} | {t:.4f} |")
    return "\n".join(out)


def run_street(R=2, pillars=None):
    """Fixed-map k-sweep at range R. Returns (res dict). Prints per-k branches."""
    res = find_min_cover(DEMO_MAP, pillars or set(), R)
    print(f"map=6x6 fixed  streets={len(street_cells())} walls={len(street_buildings())}  R={R}")
    print(f"greedy U={res['greedy_k']}  lower L={res['lower']}  "
          f"optimal k={res['k']} cost=${res['cost']}  total branches={res['nodes']}  time={res['secs']:.4f}s")
    for k, nd, ok in res["per_k"]:
        print(f"k={k}  branches={nd:6d}  covered={ok}")
    print(f"queens-on-6x6 needs 6 vs streets need {res['k']} "
          f"-> saves {6 - res['k']} cameras")
    return res


def street_markdown(res):
    out = ["| k tried | Branches | Fully covers? |",
           "|---------|----------|----------------|"]
    for k, nd, ok in res["per_k"]:
        out.append(f"| {k} | {nd} | {'yes (OPTIMAL k=%d, $%d)' % (res['k'], res['cost']) if ok else 'no'} |")
    return "\n".join(out)


def run_range_sweep(pillars=None, r_list=(1, 2, 3, 4)):
    """Optimal k/cost for each range R. Returns list of (R, k, cost, nodes, secs)."""
    rows = []
    for R in r_list:
        res = find_min_cover(DEMO_MAP, pillars or set(), R)
        rows.append((R, res["k"], res["cost"], res["nodes"], res["secs"]))
        print(f"R={R}  optimal k={res['k']}  cost=${res['cost']}  "
              f"branches={res['nodes']}  time={res['secs']:.4f}s")
    return rows


def sweep_markdown(rows):
    out = ["| Range R | Optimal k | Cheapest cost | Branches | Time (s) |",
           "|---------|-----------|---------------|----------|----------|"]
    for R, k, cost, nd, t in rows:
        out.append(f"| {R} | {k} | ${cost} | {nd} | {t:.4f} |")
    return "\n".join(out)


if __name__ == "__main__":
    rows = run()
    print("\n" + markdown(rows))
    print("\n--- street cover (fixed map, R=2 default) ---")
    res = run_street(R=2)
    print("\n" + street_markdown(res))
    print("\n--- street range sweep (optimal k/cost vs R) ---")
    sweep = run_range_sweep()
    print("\n" + sweep_markdown(sweep))
