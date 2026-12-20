"""Street CCTV demo (terminal version; runs anywhere, screen or not).

Run it with:  python3 demo_cctv.py

For the report (Section 4b). The map legend: '#' building (blocks sight),
'.' street (must be watched). Each camera looks in all directions (360
degrees) up to range R, but buildings block its view. A camera on a
street next to a building costs $1 (wall-mounted); anywhere else it
costs $3 (a pole). Overlap is allowed - two cameras may watch the same
street. That is the opposite rule from N-Queens, where overlap
(attacking queens) is forbidden.

The demo shows three cases:
  A. The best possible camera layout on the fixed map at range R=2.
     The program proves that 3 cameras can never work, and finds the
     cheapest 4-camera layout ($10).
  B. Comparison: queens on an open 6x6 board need 6 queens, while the
     streets need only 4 cameras - because overlap is allowed.
  C. A pillar (camera already installed at 3:3) must stay, counts
     towards k, and its cost is part of the total ("sunk cost").
"""

from solver import NQueensSolver
from cctv_scenario import (
    DEMO_MAP,
    find_min_cover,
    render_street_map,
    street_buildings,
    street_cells,
)


def show_street(title, camera_range=2, pillars=None):
    """Solve one street case and print the answer in a readable way."""
    print(f"\n### {title}  pillars={sorted(pillars) if pillars else 'none'} camera_range={camera_range}")

    # Find the minimum-count, cheapest layout for this case.
    search_result = find_min_cover(DEMO_MAP, pillars or set(), camera_range)
    print(f"optimal k={search_result['minimum_camera_count']} cost=${search_result['cheapest_layout_cost_dollars']}  "
          f"greedy U={search_result['greedy_camera_count_upper_bound']}  lower L={search_result['lower_camera_count_bound']}  "
          f"nodes={search_result['total_search_branches']}  time={search_result['seconds_spent_searching']:.4f}s")
    print(f"per-k (k, branches, covered?): {search_result['results_by_camera_count_limit']}")
    # (row, column) pairs are 0-based in code; +1 makes them 1-based for people.
    camera_positions = [(row + 1, column + 1) for row, column in search_result['cheapest_layout_camera_sites']]
    print(f"cameras (1-indexed): {camera_positions}")

    # Draw the same layout as text art (### = building, W1/P3/FIX = camera,
    # * = watched street, . = blind street). There should be no '.' left.
    print(render_street_map(DEMO_MAP, search_result["cheapest_layout_camera_sites"], search_result["pillar_camera_sites"], camera_range))


if __name__ == "__main__":
    # The fixed 6x6 map used throughout the project.
    print("Map (6x6, # = building):")
    print("\n".join(DEMO_MAP))
    print(f"streets={len(street_cells())} walls={len(street_buildings())}")

    # Case A: no pillars, default range R=2.
    show_street("Case A: optimal circular cover, no pillars", camera_range=2)

    # Case B: what would queens need on an open 6x6 board?
    # solution_limit=1 means "stop after the first solution" - we only need the count.
    print("\n### Case B: N-Queens on open 6x6 (zero-overlap rule)")
    queens_solutions_found, queens_search_nodes, queens_seconds_spent = NQueensSolver(6).solve_all(solution_limit=1)
    street_search_result = find_min_cover(camera_range=2)
    print(f"queens needs exactly 6 cameras, 1 layout: nodes={queens_search_nodes} time={queens_seconds_spent:.4f}s")
    print(f"streets need only {street_search_result['minimum_camera_count']} -> SAVINGS = {6 - street_search_result['minimum_camera_count']} cameras "
          f"(overlap wanted, no blind spots)")

    # Case C: a pillar (already-installed camera) at 3:3 must stay.
    # In code coordinates that is (2, 2), because code counts from 0.
    show_street("Case C: pillar must stay (sunk cost) at 3:3", camera_range=2, pillars={(2, 2)})
