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


def run(board_sizes_to_try=(4, 5, 6, 7, 8, 9, 10)):
    """Solve queens for each board size and print one line per size.

    Returns a list of result_rows: (N, solution_count, search_nodes_visited, seconds_spent, check).
    """
    result_rows = []
    for board_size in board_sizes_to_try:
        solver = NQueensSolver(board_size)
        all_solutions_found, search_nodes_visited, seconds_spent = solver.solve_all()

        # Safety check: the count we found must match the known answer.
        expected_count = KNOWN_COUNTS.get(board_size)
        if expected_count == len(all_solutions_found):
            check = "OK"
        else:
            check = f"MISMATCH(exp {expected_count})"

        result_rows.append((board_size, len(all_solutions_found), search_nodes_visited, seconds_spent, check))
        print(f"N={board_size:2d}  solutions={len(all_solutions_found):4d}  nodes={search_nodes_visited:8d}  time={seconds_spent:8.4f}s  {check}")
    return result_rows


def markdown(result_rows):
    """Turn queens result_rows into a markdown table for the report."""
    lines = ["| N | Solutions | Nodes visited | Time (s) |",
             "|---|-----------|----------------|----------|"]
    for board_size, solution_count, search_nodes_visited, seconds_spent, _check in result_rows:
        lines.append(f"| {board_size} | {solution_count} | {search_nodes_visited} | {seconds_spent:.4f} |")
    return "\n".join(lines)


def run_street(camera_range=2, pillars=None):
    """Fixed-map k-sweep at range R. Prints per-k branches; returns the result dict."""
    search_result = find_min_cover(DEMO_MAP, pillars or set(), camera_range)
    print(f"map=6x6 fixed  streets={len(street_cells())} walls={len(street_buildings())}  camera_range={camera_range}")
    print(f"greedy U={search_result['greedy_camera_count_upper_bound']}  lower L={search_result['lower_camera_count_bound']}  "
          f"optimal k={search_result['minimum_camera_count']} cost=${search_result['cheapest_layout_cost_dollars']}  total branches={search_result['total_search_branches']}  time={search_result['seconds_spent_searching']:.4f}s")
    for camera_count_limit, branch_count, found_full_cover in search_result["results_by_camera_count_limit"]:
        print(f"k={camera_count_limit}  branches={branch_count:6d}  covered={found_full_cover}")
    print(f"queens-on-6x6 needs 6 vs streets need {search_result['minimum_camera_count']} "
          f"-> saves {6 - search_result['minimum_camera_count']} cameras")
    return search_result


def street_markdown(street_result):
    """Turn one street result into a markdown table (one row per k tried)."""
    lines = ["| k tried | Branches | Fully covers? |",
             "|---------|----------|----------------|"]
    for camera_count_limit, branch_count, found_full_cover in street_result["results_by_camera_count_limit"]:
        if found_full_cover:
            full_cover_text = f"yes (OPTIMAL k={street_result['minimum_camera_count']}, ${street_result['cheapest_layout_cost_dollars']})"
        else:
            full_cover_text = "no"
        lines.append(f"| {camera_count_limit} | {branch_count} | {full_cover_text} |")
    return "\n".join(lines)


def run_range_sweep(pillars=None, camera_ranges_to_try=(1, 2, 3, 4)):
    """Best k/cost for each range R. Returns [(R, k, cost, branches, seconds), ...]."""
    sweep_result_rows = []
    for camera_range in camera_ranges_to_try:
        search_result = find_min_cover(DEMO_MAP, pillars or set(), camera_range)
        sweep_result_rows.append((camera_range, search_result["minimum_camera_count"], search_result["cheapest_layout_cost_dollars"], search_result["total_search_branches"], search_result["seconds_spent_searching"]))
        print(f"camera_range={camera_range}  optimal k={search_result['minimum_camera_count']}  cost=${search_result['cheapest_layout_cost_dollars']}  "
              f"branches={search_result['total_search_branches']}  time={search_result['seconds_spent_searching']:.4f}s")
    return sweep_result_rows


def sweep_markdown(sweep_result_rows):
    """Turn range-sweep sweep_result_rows into a markdown table for the report."""
    lines = ["| Range R | Optimal k | Cheapest cost | Branches | Time (s) |",
             "|---------|-----------|---------------|----------|----------|"]
    for camera_range, camera_count_limit, cost, total_search_branches, seconds in sweep_result_rows:
        lines.append(f"| {camera_range} | {camera_count_limit} | ${cost} | {total_search_branches} | {seconds:.4f} |")
    return "\n".join(lines)


if __name__ == "__main__":
    # 1. Queens scaling table.
    queen_rows = run()
    print("\n" + markdown(queen_rows))

    # 2. Streets on the fixed map at the default range R=2.
    print("\n--- street cover (fixed map, camera_range=2 default) ---")
    street_result = run_street(camera_range=2)
    print("\n" + street_markdown(street_result))

    # 3. Streets at every range R=1..4.
    print("\n--- street range sweep (optimal k/cost vs R) ---")
    sweep_rows = run_range_sweep()
    print("\n" + sweep_markdown(sweep_rows))
