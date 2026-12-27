"""Scaling experiments: run the project and print tables for the report.

Run it with:  python3 experiment.py
(Takes about a minute, because N=9 and N=10 queens are slow.)

What it prints
--------------
1. Queens table (Section 4d-i/ii, theory part): for each board size
   N = 4..10, how many solutions exist, how many search nodes were
   visited, and how long it took. The known solution counts from
   solver.py are printed next to the results as a safety check
   ("OK" or "MISMATCH").
2. Streets table (fixed 6x6 map, range R=2): for each k tried, how
   many branches the search explored and whether k cameras can watch
   every street.
3. Range sweep: the best k and cheapest cost for each range R = 1..4.

Space note for the report: queens use O(N) memory, streets use O(S)
memory where S is the number of street squares. Time is what grows.

The printed markdown tables can be copied straight into the report.
"""

from solver import Solver, COUNTS
from cctv_scenario import MAP, best_cover, get_walls, get_streets


def run(sizes=(4, 5, 6, 7, 8, 9, 10)):
    """Solve queens for each board size and print one line per size.

    Returns a list of rows: (N, nsols, nodes, secs, check).
    """
    rows = []
    for n in sizes:
        solver = Solver(n)
        sols, nodes, secs = solver.solve()

        # Safety check: the count we found must match the known answer.
        want = COUNTS.get(n)
        if want == len(sols):
            check = "OK"
        else:
            check = f"MISMATCH(exp {want})"

        rows.append((n, len(sols), nodes, secs, check))
        print(f"N={n:2d}  solutions={len(sols):4d}  nodes={nodes:8d}  time={secs:8.4f}s  {check}")
    return rows


def markdown(rows):
    """Turn queens rows into a markdown table for the report."""
    lines = ["| N | Solutions | Nodes visited | Time (s) |",
             "|---|-----------|----------------|----------|"]
    for n, nsols, nodes, secs, _check in rows:
        lines.append(f"| {n} | {nsols} | {nodes} | {secs:.4f} |")
    return "\n".join(lines)


def run_street(cam_range=2, pillars=None):
    """Fixed-map k-sweep at range R. Prints per-k branches; returns the result dict."""
    res = best_cover(MAP, pillars or set(), cam_range)
    print(f"map=6x6 fixed  streets={len(get_streets())} walls={len(get_walls())}  cam_range={cam_range}")
    print(f"greedy U={res['U']}  lower L={res['L']}  "
          f"optimal k={res['k']} cost=${res['best_cost']}  total branches={res['tries']}  time={res['secs']:.4f}s")
    for k, tries, ok in res["per_k"]:
        print(f"k={k}  branches={tries:6d}  covered={ok}")
    print(f"queens-on-6x6 needs 6 vs streets need {res['k']} "
          f"-> saves {6 - res['k']} cameras")
    return res


def street_markdown(res):
    """Turn one street result into a markdown table (one row per k tried)."""
    lines = ["| k tried | Branches | Fully covers? |",
             "|---------|----------|----------------|"]
    for k, tries, ok in res["per_k"]:
        if ok:
            txt = f"yes (OPTIMAL k={res['k']}, ${res['best_cost']})"
        else:
            txt = "no"
        lines.append(f"| {k} | {tries} | {txt} |")
    return "\n".join(lines)


def range_sweep(pillars=None, ranges=(1, 2, 3, 4)):
    """Best k/cost for each range R. Returns [(R, k, cost, branches, seconds), ...]."""
    rows = []
    for cam_range in ranges:
        res = best_cover(MAP, pillars or set(), cam_range)
        rows.append((cam_range, res["k"], res["best_cost"], res["tries"], res["secs"]))
        print(f"cam_range={cam_range}  optimal k={res['k']}  cost=${res['best_cost']}  "
              f"branches={res['tries']}  time={res['secs']:.4f}s")
    return rows


def sweep_markdown(rows):
    """Turn range-sweep rows into a markdown table for the report."""
    lines = ["| Range R | Optimal k | Cheapest cost | Branches | Time (s) |",
             "|---------|-----------|---------------|----------|----------|"]
    for cam_range, k, cost, tries, seconds in rows:
        lines.append(f"| {cam_range} | {k} | ${cost} | {tries} | {seconds:.4f} |")
    return "\n".join(lines)


if __name__ == "__main__":
    # 1. Queens scaling table.
    queen_rows = run()
    print("\n" + markdown(queen_rows))

    # 2. Streets on the fixed map at the default range R=2.
    print("\n--- street cover (fixed map, cam_range=2 default) ---")
    res = run_street(cam_range=2)
    print("\n" + street_markdown(res))

    # 3. Streets at every range R=1..4.
    print("\n--- street range sweep (optimal k/cost vs R) ---")
    sweep_rows = range_sweep()
    print("\n" + sweep_markdown(sweep_rows))
