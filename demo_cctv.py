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

from solver import Solver
from cctv_scenario import (
    MAP,
    best_cover,
    draw_map,
    get_walls,
    get_streets,
)


def show_street(title, cam_range=2, pillars=None):
    """Solve one street case and print the answer in a readable way."""
    print(f"\n### {title}  pillars={sorted(pillars) if pillars else 'none'} cam_range={cam_range}")

    # Find the minimum-count, cheapest layout for this case.
    res = best_cover(MAP, pillars or set(), cam_range)
    print(f"optimal k={res['k']} cost=${res['best_cost']}  "
          f"greedy U={res['U']}  lower L={res['L']}  "
          f"nodes={res['tries']}  time={res['secs']:.4f}s")
    print(f"per-k (k, branches, covered?): {res['per_k']}")
    # (row, column) pairs are 0-based in code; +1 makes them 1-based for people.
    pos = [(row + 1, column + 1) for row, column in res['best_sites']]
    print(f"cameras (1-indexed): {pos}")

    # Draw the same layout as text art (### = building, W1/P3/FIX = camera,
    # * = watched street, . = blind street). There should be no '.' left.
    print(draw_map(MAP, res["best_sites"], res["pillars"], cam_range))


if __name__ == "__main__":
    # The fixed 6x6 map used throughout the project.
    print("Map (6x6, # = building):")
    print("\n".join(MAP))
    print(f"streets={len(get_streets())} walls={len(get_walls())}")

    # Case A: no pillars, default range R=2.
    show_street("Case A: optimal circular cover, no pillars", cam_range=2)

    # Case B: what would queens need on an open 6x6 board?
    # limit=1 means "stop after the first solution" - we only need the count.
    print("\n### Case B: N-Queens on open 6x6 (zero-overlap rule)")
    q_sols, q_nodes, q_secs = Solver(6).solve(limit=1)
    res = best_cover(cam_range=2)
    print(f"queens needs exactly 6 cameras, 1 layout: nodes={q_nodes} time={q_secs:.4f}s")
    print(f"streets need only {res['k']} -> SAVINGS = {6 - res['k']} cameras "
          f"(overlap wanted, no blind spots)")

    # Case C: a pillar (already-installed camera) at 3:3 must stay.
    # In code coordinates that is (2, 2), because code counts from 0.
    show_street("Case C: pillar must stay (sunk cost) at 3:3", cam_range=2, pillars={(2, 2)})
