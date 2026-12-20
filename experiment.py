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

from solver import NQueensSolver, KNOWN_COUNTS
from cctv_scenario import DEMO_MAP, find_min_cover, street_buildings, street_cells


def run(n_list=(4, 5, 6, 7, 8, 9, 10)):
    """Solve queens for each board size and print one line per size.

    Returns a list of rows: (N, solution_count, nodes, seconds, check).
    """
    rows = []
    for n in n_list:
        solver = NQueensSolver(n)
        solutions, nodes, secs = solver.solve_all()

        # Safety check: the count we found must match the known answer.
        expected_count = KNOWN_COUNTS.get(n)
        if expected_count == len(solutions):
            check = "OK"
        else:
            check = f"MISMATCH(exp {expected_count})"

        rows.append((n, len(solutions), nodes, secs, check))
        print(f"N={n:2d}  solutions={len(solutions):4d}  nodes={nodes:8d}  time={secs:8.4f}s  {check}")
    return rows


def markdown(rows):
    """Turn queens rows into a markdown table for the report."""
    lines = ["| N | Solutions | Nodes visited | Time (s) |",
             "|---|-----------|----------------|----------|"]
    for n, solution_count, nodes, seconds, _check in rows:
        lines.append(f"| {n} | {solution_count} | {nodes} | {seconds:.4f} |")
    return "\n".join(lines)


def run_street(R=2, pillars=None):
    """Fixed-map k-sweep at range R. Prints per-k branches; returns the result dict."""
    result = find_min_cover(DEMO_MAP, pillars or set(), R)
    print(f"map=6x6 fixed  streets={len(street_cells())} walls={len(street_buildings())}  R={R}")
    print(f"greedy U={result['greedy_k']}  lower L={result['lower']}  "
          f"optimal k={result['k']} cost=${result['cost']}  total branches={result['nodes']}  time={result['secs']:.4f}s")
    for k, branch_count, covered in result["per_k"]:
        print(f"k={k}  branches={branch_count:6d}  covered={covered}")
    print(f"queens-on-6x6 needs 6 vs streets need {result['k']} "
          f"-> saves {6 - result['k']} cameras")
    return result


def street_markdown(res):
    """Turn one street result into a markdown table (one row per k tried)."""
    lines = ["| k tried | Branches | Fully covers? |",
             "|---------|----------|----------------|"]
    for k, branch_count, covered in res["per_k"]:
        if covered:
            covers_text = f"yes (OPTIMAL k={res['k']}, ${res['cost']})"
        else:
            covers_text = "no"
        lines.append(f"| {k} | {branch_count} | {covers_text} |")
    return "\n".join(lines)


def run_range_sweep(pillars=None, r_list=(1, 2, 3, 4)):
    """Best k/cost for each range R. Returns [(R, k, cost, nodes, secs), ...]."""
    rows = []
    for R in r_list:
        result = find_min_cover(DEMO_MAP, pillars or set(), R)
        rows.append((R, result["k"], result["cost"], result["nodes"], result["secs"]))
        print(f"R={R}  optimal k={result['k']}  cost=${result['cost']}  "
              f"branches={result['nodes']}  time={result['secs']:.4f}s")
    return rows


def sweep_markdown(rows):
    """Turn range-sweep rows into a markdown table for the report."""
    lines = ["| Range R | Optimal k | Cheapest cost | Branches | Time (s) |",
             "|---------|-----------|---------------|----------|----------|"]
    for R, k, cost, nodes, seconds in rows:
        lines.append(f"| {R} | {k} | ${cost} | {nodes} | {seconds:.4f} |")
    return "\n".join(lines)


if __name__ == "__main__":
    # 1. Queens scaling table.
    queen_rows = run()
    print("\n" + markdown(queen_rows))

    # 2. Streets on the fixed map at the default range R=2.
    print("\n--- street cover (fixed map, R=2 default) ---")
    street_result = run_street(R=2)
    print("\n" + street_markdown(street_result))

    # 3. Streets at every range R=1..4.
    print("\n--- street range sweep (optimal k/cost vs R) ---")
    sweep_rows = run_range_sweep()
    print("\n" + sweep_markdown(sweep_rows))
