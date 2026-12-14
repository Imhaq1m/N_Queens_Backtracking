"""Street CCTV minimum-cover scenario (tkinter-free engine).

Map legend: '#' = building (stops sight, never needs watching, never hosts
a camera). '.' = street (must be watched >= 1, may host a camera).
Cost = $1 per wall-mounted camera, $3 per standalone pole.
A street cell counts as wall-mountable iff any 4-orthogonal neighbour is '#'.

Coverage (Round 3-4 decisions):
  360-degree circular disc: street t is in range of site s iff
  hypot(sr-tr, sc-tc) <= R AND the straight center-to-center segment
  s->t crosses no building square (inclusive touch counts as blocked).
  The building a wall unit is bolted to therefore blinds everything
  behind it automatically -- no special case.

Search (Round 2/5 decisions):
  Lexicographic optimum: full coverage -> minimum count k -> cheapest
  $ mix within k. Iterative deepening k = L..U with uncover-first
  branching (first blind cell, viewers best-first: most-new then cheapest)
  and prune when uncovered > slots-left * max-new. Pillars (pre-existing
  cameras) fix position only, seed coverage, count toward k, auto-cost.

Split on purpose:
  solver.py        = abstract N-Queens engine (Section 3 theory only).
  cctv_scenario.py = THIS file: street language only. Imports nothing
                     from this project.
"""

import math
import time

WALL_COST, POLE_COST = 1, 3

DEMO_MAP = (
    "##....",
    "##....",
    "......",
    "......",
    "..###.",
    "......",
)

# Layman pseudo-code shown (and highlighted) in cctv_gui.py. Index = step["hl"].
COVER_LINES = [
    "def cover_streets(k):",
    "    steps_tried += 1",
    "    if no blind streets left:",
    "        save best layout; go back",
    "    if cameras used == k: give up this branch",
    "    pick first blind street cell",
    "    for each camera site that sees it (best-first):",
    "        mount camera here ($1 wall / $3 pole); mark disc until walls/range",
    "        cover with one fewer slot left (deeper)",
    "        unmount camera; unmark (try next)",
]


# ----------------------------------------------------------------------------
# Map helpers
# ----------------------------------------------------------------------------
def street_buildings(grid=DEMO_MAP):
    """{(r, c)} of '#' cells."""
    out = set()
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch == "#":
                out.add((r, c))
    return out


def street_cells(grid=DEMO_MAP):
    """{(r, c)} of '.' cells (watch targets + camera sites)."""
    out = set()
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch == ".":
                out.add((r, c))
    return out


def mount_cost(site, buildings):
    """$1 if any 4-orthogonal neighbour is a building, else $3."""
    r, c = site
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if (r + dr, c + dc) in buildings:
            return WALL_COST
    return POLE_COST


def _seg_hits_rect(x0, y0, x1, y1, xmin, xmax, ymin, ymax, eps=1e-9):
    """True iff segment p0->p1 touches/intersects the closed rectangle."""
    dx, dy = x1 - x0, y1 - y0
    # Standard Liang-Barsky clip.
    tmin, tmax = 0.0, 1.0
    for edge_p, edge_q in ((-dx, x0 - xmin), (dx, xmax - x0),
                           (-dy, y0 - ymin), (dy, ymax - y0)):
        if abs(edge_p) < eps:
            if edge_q < 0:
                return False
        else:
            t = edge_q / edge_p
            if edge_p < 0:
                if t > tmax:
                    return False
                if t > tmin:
                    tmin = t
            else:
                if t < tmin:
                    return False
                if t < tmax:
                    tmax = t
    return tmin <= tmax + eps


def segment_blocked(cam, target, buildings):
    """True iff cam-center -> target-center crosses any building square."""
    x0, y0 = cam[1] + 0.5, cam[0] + 0.5
    x1, y1 = target[1] + 0.5, target[0] + 0.5
    for (br, bc) in buildings:
        if _seg_hits_rect(x0, y0, x1, y1, bc, bc + 1, br, br + 1):
            return True
    return False


def coverage_from(site, R=2, buildings=None, streets=None, grid=DEMO_MAP):
    """Street cells watched by a 360-degree camera at `site` with range R."""
    if buildings is None:
        buildings = street_buildings(grid)
    if streets is None:
        streets = street_cells(grid)
    out = set()
    sr, sc = site
    for (tr, tc) in streets:
        if math.hypot(sr - tr, sc - tc) <= R + 1e-9:
            if not segment_blocked(site, (tr, tc), buildings):
                out.add((tr, tc))
    return out


def cover_of(cameras, cover_cache, grid=DEMO_MAP):
    """Union of coverage sets for an iterable of camera sites."""
    out = set()
    for s in cameras:
        out.update(cover_cache.get(s, set()))
    return out


def coverage_from_cache(streets, buildings, R):
    """{site: coverage-set} for every street site at range R."""
    return {s: coverage_from(s, R, buildings, streets) for s in streets}


# ----------------------------------------------------------------------------
# Bounds
# ----------------------------------------------------------------------------
def greedy_cover(streets, buildings, cover_cache, pillars=frozenset()):
    """Most-new-first ($1 before $3 on ties) feasible cover. Returns list."""
    covered = cover_of(pillars, cover_cache)
    chosen = list(pillars)
    uncovered = set(streets) - covered
    while uncovered:
        best, best_new = None, -1
        for s in sorted(streets):
            if s in covered and s in chosen:
                pass
            if s in chosen:
                continue
            new = len(cover_cache[s] - covered)
            if new > best_new or (new == best_new and best is not None
                                  and mount_cost(s, buildings) < mount_cost(best, buildings)):
                best, best_new = s, new
        if best is None or best_new <= 0:
            break  # pragma: no cover -- disc always covers self, so reachable
        chosen.append(best)
        covered |= cover_cache[best]
        uncovered = set(streets) - covered
    return chosen


def street_lower_bound(uncovered_count, max_single):
    """ceil(uncovered / max-new-single-camera)."""
    if uncovered_count <= 0:
        return 0
    if max_single <= 0:
        return uncovered_count
    return (uncovered_count + max_single - 1) // max_single


# ----------------------------------------------------------------------------
# Optimal search: lexicographic (min count, then min cost)
# ----------------------------------------------------------------------------
def find_min_cover(grid=DEMO_MAP, pillars=frozenset(), R=2):
    """Iterative-deepening k=L..U. Returns dict with optimal layout.

    Keys: k, best (sorted site list), cost, per_k [(k, branches, covered?)],
    nodes (total branches), greedy_k (U), lower (L), pillars, R.
    """
    pillars = set(pillars)
    buildings = street_buildings(grid)
    streets = street_cells(grid)
    for p in pillars:
        if p in buildings:
            raise ValueError(f"pillar at row {p[0] + 1} col {p[1] + 1} sits inside a building")
        if p not in streets:
            raise ValueError(f"pillar at row {p[0] + 1} col {p[1] + 1} is off the street map")
    cover_cache = coverage_from_cache(streets, buildings, R)
    costs = {s: mount_cost(s, buildings) for s in streets}

    base_covered = cover_of(pillars, cover_cache)
    base_cost = sum(costs[s] for s in pillars)
    if base_covered >= streets:
        return {"k": len(pillars), "best": sorted(pillars),
                "cost": base_cost, "per_k": [], "nodes": 0,
                "greedy_k": len(pillars), "lower": len(pillars),
                "pillars": sorted(pillars), "R": R}

    max_single = max(len(v) for v in cover_cache.values())
    uncovered0 = len(set(streets) - base_covered)
    lower = len(pillars) + street_lower_bound(uncovered0, max_single)
    greedy = greedy_cover(streets, buildings, cover_cache, pillars)
    upper = len(greedy)
    lower = max(lower, len(pillars))
    upper = max(upper, lower)

    per_k = []
    total_nodes = 0
    t0 = time.perf_counter()
    for k_total in range(lower, upper + 1):
        need = k_total - len(pillars)
        best = [None]
        best_cost = [math.inf]
        branches = [0]

        def go(chosen, covered):
            branches[0] += 1
            blind = set(streets) - covered
            if not blind:
                total = base_cost + sum(costs[s] for s in chosen)
                if total < best_cost[0]:
                    best_cost[0] = total
                    best[0] = list(chosen)
                return
            slots = need - len(chosen)
            if slots <= 0:
                return
            # dynamic max-new over remaining sites
            remaining = [s for s in streets if s not in chosen and s not in pillars]
            max_new = 0
            for s in remaining:
                n = len(cover_cache[s] - covered)
                if n > max_new:
                    max_new = n
            if max_new <= 0 or len(blind) > slots * max_new:
                return
            cur = base_cost + sum(costs[s] for s in chosen)
            if cur + slots * WALL_COST > best_cost[0]:
                return
            target = sorted(blind)[0]
            viewers = [s for s in remaining if target in cover_cache[s]]
            viewers.sort(key=lambda s: (-len(cover_cache[s] - covered),
                                        costs[s], s[0], s[1]))
            for s in viewers:
                chosen.append(s)
                go(chosen, covered | cover_cache[s])
                chosen.pop()

        go([], set(base_covered))
        total_nodes += branches[0]
        ok = best[0] is not None
        per_k.append((k_total, branches[0], ok))
        if ok:
            secs = time.perf_counter() - t0
            return {"k": k_total, "best": sorted(best[0] + list(pillars)),
                    "cost": best_cost[0], "per_k": per_k, "nodes": total_nodes,
                    "greedy_k": upper, "lower": lower,
                    "pillars": sorted(pillars), "R": R, "secs": secs}
    secs = time.perf_counter() - t0
    return {"k": upper, "best": sorted(greedy), "cost": sum(costs[s] for s in greedy),
            "per_k": per_k, "nodes": total_nodes, "greedy_k": upper,
            "lower": lower, "pillars": sorted(pillars), "R": R, "secs": secs}


# ----------------------------------------------------------------------------
# Trace for the GUI (Next/Undo steps with hl into COVER_LINES)
# ----------------------------------------------------------------------------
def trace_cover(grid=DEMO_MAP, pillars=frozenset(), R=2, show_skips=True,
                show_rank=True, cap=30000):
    """Full iterative-deepening trace. Returns (steps, truncated, info).

    step = {label, why, hl, cameras, cell, tone, tried, blind, k, cost,
            sols, best_cost, ranked, target}
    Ranked (evaluate) steps carry ranked=[(site, new_count, cost), ...]
    best-first and target=(r, c) of the blind cell being covered, so the
    GUI can draw the +N coverage race before any mount happens.
    """
    pillars = set(pillars)
    buildings = street_buildings(grid)
    streets = street_cells(grid)
    cover_cache = coverage_from_cache(streets, buildings, R)
    costs = {s: mount_cost(s, buildings) for s in streets}
    base_covered = cover_of(pillars, cover_cache)
    base_cost = sum(costs[s] for s in pillars)

    steps = []
    st = {"tried": 0, "sols": 0}
    best_overall = [None]
    best_cost_overall = [math.inf]

    def add(label, why, hl, cameras, cell=None, tone=None, k=None,
            ranked=None, target=None):
        cams = list(cameras)
        steps.append({"label": label, "why": why, "hl": hl,
                      "cameras": cams, "cell": cell, "tone": tone,
                      "tried": st["tried"], "blind": len(set(streets) - cover_of(cams, cover_cache)),
                      "k": k, "cost": sum(costs[s] for s in cams),
                      "sols": st["sols"], "best_cost": best_cost_overall[0]
                      if best_cost_overall[0] != math.inf else None,
                      "ranked": ranked, "target": target})

    add(f"street map {len(grid)}x{len(grid[0])}: {len(streets)} streets, "
        f"{len(buildings)} walls, range R={R}",
        "Nothing mounted yet (pillars already bolted in). cover_streets(k) starts, "
        "steps_tried += 1. Green = watched, red = still blind; W1 = $1 wall unit, P3 = $3 pole.",
        [0, 1], sorted(pillars))

    max_single = max(len(v) for v in cover_cache.values())
    uncovered0 = len(set(streets) - base_covered)
    lower = max(len(pillars), len(pillars) + street_lower_bound(uncovered0, max_single))
    upper = max(len(greedy_cover(streets, buildings, cover_cache, pillars)), lower)

    truncated = False
    info = {"optimal_k": None, "best": None, "cost": None, "per_k": [],
            "nodes": 0, "greedy_k": upper, "lower": lower,
            "pillars": sorted(pillars), "R": R}

    for k_total in range(lower, upper + 1):
        if len(steps) >= cap:
            truncated = True
            break
        need = k_total - len(pillars)
        add(f"trying k={k_total} ({need} new + {len(pillars)} pillars)",
            f"Iterative deepening: prove k={k_total} impossible before trying larger. "
            f"Lower bound L={lower}, greedy upper U={upper}.",
            [0], sorted(pillars), k=k_total)
        best = [None]
        best_cost = [math.inf]
        branches = [0]

        def go(chosen, covered):
            if len(steps) >= cap:
                return True
            st["tried"] += 1
            branches[0] += 1
            blind = set(streets) - covered
            if not blind:
                st["sols"] += 1
                total = base_cost + sum(costs[s] for s in chosen)
                full = sorted(set(chosen) | pillars)
                if total < best_cost[0]:
                    best_cost[0] = total
                    best[0] = list(chosen)
                    if total < best_cost_overall[0]:
                        best_cost_overall[0] = total
                        best_overall[0] = full
                    add(f"k={k_total}: layout covers all, cost ${total} (new best)",
                        "'no blind streets left' is true: every street is watched. "
                        f"Cost ${total} beats the previous best -- save it, go back, keep searching.",
                        [2, 3], full, tone="sol", k=k_total)
                else:
                    if show_skips:
                        verdict = "tied" if total == best_cost[0] else "pricier"
                        add(f"k={k_total}: layout covers all, cost ${total} ({verdict})",
                            "'no blind streets left' is true: valid layout, cost ${} — {}. ".format(
                                total, "ties the best, not cheaper" if verdict == "tied"
                                else f"costlier than best ${best_cost[0]}")
                            + "Compared against the best layout at the time; best stays "
                            f"${best_cost[0]}. Not kept, unwind and keep searching.",
                            [2, 3], full, tone="ok", k=k_total)
                return len(steps) >= cap
            slots = need - len(chosen)
            if slots <= 0:
                return False
            remaining = [s for s in streets if s not in chosen and s not in pillars]
            max_new = 0
            for s in remaining:
                n = len(cover_cache[s] - covered)
                if n > max_new:
                    max_new = n
            if max_new <= 0 or len(blind) > slots * max_new:
                if show_skips:
                    add(f"k={k_total}: prune -- {len(blind)} blind > {slots} slots x max-new {max_new}",
                        "'cameras used == k' logic: even if every remaining camera adds "
                        "max-new streets, the blind streets cannot all be watched. Give up this branch.",
                        [4, 5], sorted(set(chosen) | pillars), tone="bad", k=k_total)
                return False
            cur = base_cost + sum(costs[s] for s in chosen)
            if cur + slots * WALL_COST > best_cost[0]:
                if show_skips:
                    add(f"k={k_total}: prune -- too expensive (${cur} + slots x $1 >= best ${best_cost[0]})",
                        "Cost bound: cheapest possible finish cannot beat the best layout "
                        "at this k. Skip this bay.",
                        [4, 6], sorted(set(chosen) | pillars), tone="bad", k=k_total)
                return False
            target = sorted(blind)[0]
            viewers = [s for s in remaining if target in cover_cache[s]]
            viewers.sort(key=lambda s: (-len(cover_cache[s] - covered),
                                        costs[s], s[0], s[1]))
            if show_rank and viewers:
                ranked = [(s, len(cover_cache[s] - covered), costs[s]) for s in viewers]
                bs, bn, bc = ranked[0]
                top = ", ".join(
                    f"row {s[0] + 1} col {s[1] + 1} +{n} (${c})"
                    for s, n, c in ranked[:4])
                tail = f" + {len(ranked) - 4} more" if len(ranked) > 4 else ""
                add(f"scan {len(ranked)} viewers of blind row {target[0] + 1} col {target[1] + 1}: "
                    f"best row {bs[0] + 1} col {bs[1] + 1} (+{bn} new, ${bc})",
                    f"First blind street is row {target[0] + 1} col {target[1] + 1}. "
                    f"Coverage race (new streets each viewer would add): {top}{tail}. "
                    f"Best-first mounts row {bs[0] + 1} col {bs[1] + 1} first, but the loop "
                    f"still tries every viewer below.",
                    [5, 6], sorted(set(chosen) | pillars), cell=None, tone=None,
                    k=k_total, ranked=ranked, target=target)
                if len(steps) >= cap:
                    return True
            for s in viewers:
                chosen.append(s)
                full = sorted(set(chosen) | pillars)
                kind = "wall $1" if costs[s] == WALL_COST else "pole $3"
                add(f"mount {kind} at row {s[0] + 1} col {s[1] + 1}",
                    f"First blind street is row {target[0] + 1} col {target[1] + 1}. "
                    f"Site row {s[0] + 1} col {s[1] + 1} sees it ({kind}); mark its disc "
                    f"until walls/range, then cover with one fewer slot left.",
                    [5, 6, 7, 8], full, cell=s, tone="ok", k=k_total)
                stop = go(chosen, covered | cover_cache[s])
                chosen.pop()
                if len(steps) >= cap:
                    return True
                if show_skips or True:
                    add(f"unmount row {s[0] + 1} col {s[1] + 1}; try next",
                        "Nothing below worked (or all of it explored), so unmount and "
                        "unmark the disc; the loop tries the next viewer.",
                        [9], sorted(set(chosen) | pillars), cell=s, tone="undo", k=k_total)
                if stop:
                    return True
            return False

        go([], set(base_covered))
        info["nodes"] += branches[0]
        ok = best[0] is not None
        info["per_k"].append((k_total, branches[0], ok))
        if ok:
            info.update({"optimal_k": k_total, "best": sorted(set(best[0]) | pillars),
                         "cost": best_cost[0]})
            add(f"k={k_total} feasible: cheapest within k costs ${best_cost[0]}",
                f"All smaller k exhausted, so k={k_total} is the minimum count; cheapest "
                f"mix at this k costs ${best_cost[0]}. Larger k cannot win on count.",
                [2, 3], sorted(set(best[0]) | pillars), tone="sol", k=k_total)
            break
        else:
            add(f"k={k_total} impossible ({branches[0]} branches)",
                f"Every branch hit 'cameras used == k with blind left'. k={k_total} "
                f"proven impossible -- try k+1.",
                [4], sorted(pillars), tone="bad", k=k_total)
    else:
        pass

    if info["optimal_k"] is not None:
        add(f"all streets watched with {info['optimal_k']}: save best (cost ${info['cost']})",
            "Optimal count proven (all smaller k exhausted) and cheapest mix saved. "
            "Install this layout.",
            [], info["best"], tone="sol", k=info["optimal_k"])
    if len(steps) >= cap:
        truncated = True
    return steps, truncated, info


# ----------------------------------------------------------------------------
# Input parsing + terminal render
# ----------------------------------------------------------------------------
def parse_pillars(text, grid=DEMO_MAP):
    """Parse GUI '3:3, 1:2' (1..N) -> {(2, 2), (0, 1)}. Rejects buildings."""
    text = (text or "").strip()
    if not text:
        return set()
    buildings = street_buildings(grid)
    nrows, ncols = len(grid), len(grid[0])
    out = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"bad pillar entry '{part}', use row:col in 1..{nrows}")
        r, c = part.split(":", 1)
        r, c = int(r.strip()) - 1, int(c.strip()) - 1
        if not (0 <= r < nrows and 0 <= c < ncols):
            raise ValueError(f"pillar ({r + 1}:{c + 1}) outside 1..{nrows}")
        if (r, c) in buildings:
            raise ValueError(f"pillar ({r + 1}:{c + 1}) sits inside a building")
        out.add((r, c))
    return out


parse_street_pillars = parse_pillars  # alias used by earlier drafts


def render_street_map(grid=DEMO_MAP, cameras=(), pillars=frozenset(), R=2):
    """Terminal floor plan: ### walls, W1/P3/FIX units, * watched, . blind."""
    pillars = set(pillars)
    cameras = list(cameras)
    buildings = street_buildings(grid)
    streets = street_cells(grid)
    cover_cache = coverage_from_cache(set(streets), buildings, R)
    covered = cover_of(cameras, cover_cache)
    camset = set(cameras)
    lines = []
    for r, row in enumerate(grid):
        cells = []
        for c, _ in enumerate(row):
            if (r, c) in buildings:
                cells.append("###")
            elif (r, c) in camset:
                if (r, c) in pillars:
                    cells.append("FIX")
                elif mount_cost((r, c), buildings) == WALL_COST:
                    cells.append(" W1")
                else:
                    cells.append(" P3")
            elif (r, c) in covered:
                cells.append(" * ")
            else:
                cells.append(" . ")
        lines.append(" | ".join(cells))
    return "\n".join(lines)
