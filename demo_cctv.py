"""Street CCTV demo (Section 4b): circular 360-degree cover on a fixed map.

Map legend: '#' building (stops sight), '.' street (must be watched).
Camera: 360-degree disc radius R, wall occlusion; $1 wall-mounted
(4-neighbour of a building), $3 standalone pole. Overlap allowed --
opposite of N-Queens zero-overlap.

Shows:
  A. Optimal cover on DEMO_MAP at R=2 (iterative deepening proves k=3
     impossible, k=4 cheapest $10).
  B. N-Queens needs 6 cameras (zero-overlap rule) vs streets need 4
     circular cameras -> savings.
  C. Pillar (pre-existing camera) as sunk cost: must stay, counts toward k.

Run: python3 demo_cctv.py
"""

from solver import NQueensSolver
from cctv_scenario import (
    DEMO_MAP,
    find_min_cover,
    render_street_map,
    street_buildings,
    street_cells,
)


def show_street(title, R=2, pillars=None):
    print(f"\n### {title}  pillars={sorted(pillars) if pillars else 'none'} R={R}")
    res = find_min_cover(DEMO_MAP, pillars or set(), R)
    print(f"optimal k={res['k']} cost=${res['cost']}  "
          f"greedy U={res['greedy_k']}  lower L={res['lower']}  "
          f"nodes={res['nodes']}  time={res['secs']:.4f}s")
    print(f"per-k (k, branches, covered?): {res['per_k']}")
    print(f"cameras (1-indexed): {[(r + 1, c + 1) for r, c in res['best']]}")
    print(render_street_map(DEMO_MAP, res["best"], res["pillars"], R))


if __name__ == "__main__":
    print("Map (6x6, # = building):")
    print("\n".join(DEMO_MAP))
    print(f"streets={len(street_cells())} walls={len(street_buildings())}")

    show_street("Case A: optimal circular cover, no pillars", R=2)

    # Case B: queens comparison on the same 6x6 size (open board, no walls)
    print("\n### Case B: N-Queens on open 6x6 (zero-overlap rule)")
    sols, nodes, secs = NQueensSolver(6).solve_all(limit=1)
    res = find_min_cover(R=2)
    print(f"queens needs exactly 6 cameras, 1 layout: nodes={nodes} time={secs:.4f}s")
    print(f"streets need only {res['k']} -> SAVINGS = {6 - res['k']} cameras "
          f"(overlap wanted, no blind spots)")

    show_street("Case C: pillar must stay (sunk cost) at 3:3", R=2, pillars={(2, 2)})
