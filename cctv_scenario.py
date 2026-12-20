"""Street CCTV camera placement (the real-life part of the project).

This file is the "engine". It does all the maths and searching, but it
draws nothing and needs no screen. The screen part is cctv_gui.py.

Map legend
----------
The city is a small grid of squares (the DEMO_MAP below):

    '#'  building   - blocks the view of cameras, never needs watching,
                      and can never hold a camera.
    '.'  street     - must be watched by at least one camera.
                      A camera may also be mounted on a street square.

Camera cost
-----------
$1  wall-mounted camera - cheap, but only allowed on a street square
    that touches a building (up, down, left or right).
$3  pole camera         - expensive, can go on any street square.
    (The building the $1 camera bolts to blocks everything behind it,
    so cheap has a price: less coverage. That trade-off is the point.)

How a camera "sees"
-------------------
Each camera looks in all directions (360 degrees) up to range R.
A street square counts as watched when BOTH are true:
  1. it is close enough (straight-line distance <= R), and
  2. the straight line from the camera to that square does not cross
     any building square. Even touching a building corner blocks it.

How the best layout is found
----------------------------
Goal, in order:  (1) watch every street, (2) use as few cameras as
possible, (3) within that fewest number, pay as little as possible.

To prove "fewest", the program tries k = (lower bound), then k+1, ...
until a layout works. The first k that works is the minimum count,
and every smaller k has been tried and failed, so the proof is honest.
Inside one k it keeps the cheapest layout seen so far and compares
every finished layout against it ("the best layout at the time").

Trees are kept small by two shortcuts (pruning):
  * If the blind streets are more than (slots left x best single
    camera), this branch can never finish - give up early.
  * If the money spent already plus the cheapest possible finish
    ($1 per remaining camera) is strictly worse than the best layout,
    give up early. A finish that would only tie the best is NOT cut,
    so tied (and some pricier) finished layouts are still recorded,
    while the cheapest stays the final answer.

Pillars
-------
A pillar is a camera that is already installed. Pillars choose only
WHERE; the program works out their cost automatically, they must stay,
they count towards k, and they may not sit inside a building.

Why this file is separate from solver.py
----------------------------------------
solver.py is only about chess queens. This file is only about streets.
Neither imports the other. They share the same idea (backtracking:
try, recurse, undo) but not the same code.
"""

import math
import time


# Prices, used everywhere (keep the names: other files import them).
WALL_COST = 1
POLE_COST = 3

# The one fixed city map used by the demo, the GUI and the experiments.
# 6 rows x 6 columns. '#' = building, '.' = street.
# There are 7 buildings and 29 streets on this map.
DEMO_MAP = (
    "##....",
    "##....",
    "......",
    "......",
    "..###.",
    "......",
)


# The short pseudo-code shown in the GUI, line by line.
# IMPORTANT: do not reorder these lines. Trace steps store the indexes
# ("hl") of the lines to highlight in the GUI, e.g. hl=[5, 6] means
# "light up lines 5 and 6 right now".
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
# Reading the map: which squares are buildings, which are streets?
# A "site" / "cell" below is always a (row, column) pair, numbered from 0.
# ----------------------------------------------------------------------------
def street_buildings(grid=DEMO_MAP):
    """Return the set of (row, column) pairs where the map shows '#'."""
    buildings = set()
    for row_index, row_text in enumerate(grid):
        for column_index, character in enumerate(row_text):
            if character == "#":
                buildings.add((row_index, column_index))
    return buildings


def street_cells(grid=DEMO_MAP):
    """Return the set of (row, column) pairs where the map shows '.'."""
    streets = set()
    for row_index, row_text in enumerate(grid):
        for column_index, character in enumerate(row_text):
            if character == ".":
                streets.add((row_index, column_index))
    return streets


def mount_cost(site, buildings):
    """Price of a camera at `site`: $1 next to a building, otherwise $3.

    "Next to" means the four squares sharing an edge (up/down/left/right).
    Diagonal neighbours do not count.
    """
    row, column = site
    neighbour_offsets = ((1, 0), (-1, 0), (0, 1), (0, -1))  # down, up, right, left
    for row_offset, column_offset in neighbour_offsets:
        neighbour = (row + row_offset, column + column_offset)
        if neighbour in buildings:
            return WALL_COST
    return POLE_COST


# ----------------------------------------------------------------------------
# Geometry: does a building block the view between two squares?
#
# We draw the straight line from the centre of the camera square to the
# centre of the target square. Squares are treated as boxes of size 1x1,
# so a square at (row, column) covers x in [column, column+1] and
# y in [row, row+1] on a normal graph (x = column, y = row).
#
# _seg_hits_rect() asks: does the line touch this box?
# It uses the classic Liang-Barsky clipping idea:
#   * Walk along the line with a parameter t that goes 0 -> 1
#     (0 = start point, 1 = end point).
#   * The box limits which part of the line can possibly be inside it:
#     keep the latest "enter" time and the earliest "exit" time.
#   * If enter is still <= exit at the end, the line does touch the box.
# Touching counts as blocked, so we err on the "blocked" side.
# ----------------------------------------------------------------------------
def _seg_hits_rect(x0, y0, x1, y1, xmin, xmax, ymin, ymax, eps=1e-9):
    """True if the segment (x0,y0)->(x1,y1) touches the rectangle.

    The rectangle spans x in [xmin, xmax] and y in [ymin, ymax].
    `eps` is a tiny tolerance so floating-point dust does not flip answers.
    """
    x_change = x1 - x0
    y_change = y1 - y0

    # t must stay between enter_time and exit_time to be inside the box.
    enter_time = 0.0   # we enter the box no earlier than the start point
    exit_time = 1.0    # we leave the box no later than the end point

    # Each box edge gives one test. edge_direction is the line's speed
    # towards that edge; edge_distance is how far the start is from it.
    edges = (
        (-x_change, x0 - xmin),   # left edge
        (x_change, xmax - x0),    # right edge
        (-y_change, y0 - ymin),   # bottom edge
        (y_change, ymax - y0),    # top edge
    )
    for edge_direction, edge_distance in edges:
        if abs(edge_direction) < eps:
            # Line runs parallel to this edge: it can only be inside
            # if the start point is already on the correct side.
            if edge_distance < 0:
                return False
        else:
            # Fraction t where the line crosses this edge.
            crossing = edge_distance / edge_direction
            if edge_direction < 0:
                # Entering the box through this edge.
                if crossing > exit_time:
                    return False
                if crossing > enter_time:
                    enter_time = crossing
            else:
                # Leaving the box through this edge.
                if crossing < enter_time:
                    return False
                if crossing < exit_time:
                    exit_time = crossing
    return enter_time <= exit_time + eps


def segment_blocked(cam, target, buildings):
    """True if a building blocks the view from `cam` square to `target` square.

    `cam` and `target` are (row, column) pairs. We test centre to centre,
    so we add 0.5 to each coordinate to land in the middle of a square.
    """
    start_x, start_y = cam[1] + 0.5, cam[0] + 0.5
    end_x, end_y = target[1] + 0.5, target[0] + 0.5

    for building_row, building_column in buildings:
        # This building is a box: x in [col, col+1], y in [row, row+1].
        if _seg_hits_rect(start_x, start_y, end_x, end_y,
                          building_column, building_column + 1,
                          building_row, building_row + 1):
            return True
    return False


def coverage_from(site, R=2, buildings=None, streets=None, grid=DEMO_MAP):
    """All street squares watched by one camera at `site` with range R.

    A street square is watched when it is within distance R AND no
    building blocks the straight line to it. The camera's own square
    always counts (distance 0, and a line of length 0 crosses nothing).
    """
    if buildings is None:
        buildings = street_buildings(grid)
    if streets is None:
        streets = street_cells(grid)

    watched = set()
    site_row, site_column = site
    for target_row, target_column in streets:
        distance = math.hypot(site_row - target_row, site_column - target_column)
        # +1e-9: tiny tolerance so "exactly R away" is not lost to rounding.
        if distance <= R + 1e-9:
            if not segment_blocked(site, (target_row, target_column), buildings):
                watched.add((target_row, target_column))
    return watched


def cover_of(cameras, cover_cache, grid=DEMO_MAP):
    """Union of the watched squares of several cameras (what they cover together)."""
    covered = set()
    for site in cameras:
        covered.update(cover_cache.get(site, set()))
    return covered


def coverage_from_cache(streets, buildings, R):
    """Precompute {site: watched-set} once for every street square.

    The search asks "what does this camera see?" thousands of times.
    Computing it once and storing it in a dict (the cache) is much faster
    than recomputing the geometry every time.
    """
    cache = {}
    for site in streets:
        cache[site] = coverage_from(site, R, buildings, streets)
    return cache


# ----------------------------------------------------------------------------
# Bounds: the smallest possible k and a first possible k.
# Knowing L <= answer <= U means the search only tries k = L, L+1, ..., U.
# ----------------------------------------------------------------------------
def greedy_cover(streets, buildings, cover_cache, pillars=frozenset()):
    """A quick, merely-good cover. Returns the list of sites it picked.

    Greedy idea: again and again, mount whichever camera watches the
    most still-blind streets (cheapest first when two cameras tie).
    This always finishes (every site sees at least itself), and the
    number of cameras it uses is the upper bound U.
    """
    covered = cover_of(pillars, cover_cache)
    chosen = list(pillars)

    # Keep picking until nothing is blind.
    while True:
        blind = set(streets) - covered
        if not blind:
            break

        best_site = None
        best_new_count = -1
        for site in sorted(streets):
            if site in chosen:
                continue  # already mounted; pick something new
            new_count = len(cover_cache[site] - covered)
            is_better = new_count > best_new_count
            is_tie_but_cheaper = (
                new_count == best_new_count
                and best_site is not None
                and mount_cost(site, buildings) < mount_cost(best_site, buildings)
            )
            if is_better or is_tie_but_cheaper:
                best_site = site
                best_new_count = new_count

        # Safety net: if nothing new can be watched, stop.
        # (On our map this never happens, because a site sees itself.)
        if best_site is None or best_new_count <= 0:
            break

        chosen.append(best_site)
        covered.update(cover_cache[best_site])

    return chosen


def street_lower_bound(uncovered_count, max_single):
    """Smallest k that could possibly work: ceil(uncovered / max_single).

    Even the best single camera watches at most `max_single` new streets,
    so k cameras can cover at most k * max_single. To cover everything we
    need k * max_single >= uncovered_count, i.e. k >= uncovered / max_single.
    The formula (a + b - 1) // b is integer "round up" division.
    """
    if uncovered_count <= 0:
        return 0
    if max_single <= 0:
        # No camera watches anything new: give up and report all of them.
        return uncovered_count
    return (uncovered_count + max_single - 1) // max_single


# ----------------------------------------------------------------------------
# The optimal search.
#
# Plain-English version of find_min_cover():
#   for k = lower, lower+1, ..., upper:
#       run a backtracking search allowed to mount at most k cameras
#       (pillars already count towards k)
#       if any layout watches every street: that k is optimal, and the
#       cheapest layout found inside this k is the answer. Stop.
#   (If the loop ends with nothing, fall back to the greedy layout.)
#
# Inside one k, the search works like this (uncover-first branching):
#   * Find the first (topmost/leftmost) blind street square.
#   * Only cameras that can see THAT square are candidates - any working
#     layout must include at least one of them, so trying only them is safe.
#   * Try those candidates best-first: most new streets first, then
#     cheapest, then topmost/leftmost. Mount, recurse, unmount.
# ----------------------------------------------------------------------------
def find_min_cover(grid=DEMO_MAP, pillars=frozenset(), R=2):
    """Find the fewest cameras that watch every street; cheapest among those.

    Returns a dict with keys:
      k         minimum number of cameras (pillars included)
      best      sorted list of (row, column) sites of the best layout
      cost      total price of `best`
      per_k     [(k, branches, covered?), ...] for every k that was tried
      nodes     total branches tried across all k
      greedy_k  upper bound U from greedy_cover()
      lower     lower bound L
      pillars   the pillars that were fixed (sorted list)
      R         the range that was used
      secs      seconds spent searching (absent if pillars already cover all)
    """
    pillars = set(pillars)
    buildings = street_buildings(grid)
    streets = street_cells(grid)

    # A pillar must sit on a street square: not inside a building,
    # and not off the map entirely.
    for pillar_row, pillar_column in pillars:
        if (pillar_row, pillar_column) in buildings:
            raise ValueError(
                f"pillar at row {pillar_row + 1} col {pillar_column + 1} "
                "sits inside a building")
        if (pillar_row, pillar_column) not in streets:
            raise ValueError(
                f"pillar at row {pillar_row + 1} col {pillar_column + 1} "
                "is off the street map")

    # Precompute coverage and prices once; the search only looks these up.
    cover_cache = coverage_from_cache(streets, buildings, R)
    costs = {}
    for site in streets:
        costs[site] = mount_cost(site, buildings)

    # Pillars come pre-installed: their coverage and cost are the starting
    # point of every branch ("base"), and they count towards k.
    base_covered = cover_of(pillars, cover_cache)
    base_cost = sum(costs[site] for site in pillars)

    # Special case: the pillars alone already watch every street.
    if base_covered >= streets:
        return {"k": len(pillars), "best": sorted(pillars),
                "cost": base_cost, "per_k": [], "nodes": 0,
                "greedy_k": len(pillars), "lower": len(pillars),
                "pillars": sorted(pillars), "R": R}

    # Bounds: the answer is somewhere between lower and upper (inclusive).
    biggest_single_disc = max(len(watched) for watched in cover_cache.values())
    initially_blind = len(set(streets) - base_covered)
    lower = len(pillars) + street_lower_bound(initially_blind, biggest_single_disc)
    greedy_layout = greedy_cover(streets, buildings, cover_cache, pillars)
    upper = len(greedy_layout)
    lower = max(lower, len(pillars))
    upper = max(upper, lower)

    per_k = []
    total_nodes = 0
    start_time = time.perf_counter()

    # Try each k from small to large. The first k that works wins on count.
    for k_total in range(lower, upper + 1):
        cameras_to_add = k_total - len(pillars)

        # Best layout found for THIS k so far. `nonlocal` lets the nested
        # go() function update these variables from the enclosing loop.
        best_layout = None
        best_cost = math.inf
        branches = 0

        def go(chosen, covered):
            """Backtracking search inside one fixed k.

            chosen  = sites mounted on this branch (pillars not included)
            covered = streets already watched (pillars included)
            """
            nonlocal best_layout, best_cost, branches
            branches += 1

            blind = set(streets) - covered

            # Finished layout: every street is watched. Keep track of the
            # cheapest one seen so far ("best layout at the time").
            if not blind:
                total_cost = base_cost + sum(costs[site] for site in chosen)
                if total_cost < best_cost:
                    best_cost = total_cost
                    best_layout = list(chosen)
                return

            slots_left = cameras_to_add - len(chosen)
            if slots_left <= 0:
                return  # no cameras left, but streets are still blind

            # Prune 1 (coverage): even if every remaining camera adds the
            # maximum possible new streets, can we still finish in time?
            remaining_sites = [site for site in streets
                               if site not in chosen and site not in pillars]
            max_new = 0
            for site in remaining_sites:
                new_count = len(cover_cache[site] - covered)
                if new_count > max_new:
                    max_new = new_count
            if max_new <= 0 or len(blind) > slots_left * max_new:
                return

            # Prune 2 (cost): assume every remaining camera is the cheapest
            # ($1). If even that cannot beat the best layout, give up.
            # The comparison is strict ('>'): a finish that would only tie
            # the best is still explored, so tied/pricier layouts can be
            # recorded by the GUI trace while the cheapest stays the answer.
            money_so_far = base_cost + sum(costs[site] for site in chosen)
            if money_so_far + slots_left * WALL_COST > best_cost:
                return

            # Uncover-first: work on the first blind street square.
            target = sorted(blind)[0]
            viewers = [site for site in remaining_sites
                       if target in cover_cache[site]]

            # Best-first order: most new streets, then cheapest,
            # then topmost row, then leftmost column.
            def viewer_sort_key(site):
                new_streets = len(cover_cache[site] - covered)
                return (-new_streets, costs[site], site[0], site[1])

            viewers.sort(key=viewer_sort_key)

            # Try each viewer: mount it, search deeper, unmount it.
            for site in viewers:
                chosen.append(site)
                go(chosen, covered | cover_cache[site])
                chosen.pop()

        go([], set(base_covered))
        total_nodes += branches

        covered_with_this_k = best_layout is not None
        per_k.append((k_total, branches, covered_with_this_k))

        # First feasible k wins on count; its cheapest layout wins on cost.
        if covered_with_this_k:
            seconds = time.perf_counter() - start_time
            return {"k": k_total,
                    "best": sorted(best_layout + list(pillars)),
                    "cost": best_cost, "per_k": per_k, "nodes": total_nodes,
                    "greedy_k": upper, "lower": lower,
                    "pillars": sorted(pillars), "R": R, "secs": seconds}

    # No k worked (should not happen: greedy always finds one, and the
    # loop includes greedy's k). Fall back to the greedy layout so that
    # callers always get a usable answer.
    seconds = time.perf_counter() - start_time
    greedy_cost = sum(costs[site] for site in greedy_layout)
    return {"k": upper, "best": sorted(greedy_layout),
            "cost": greedy_cost, "per_k": per_k, "nodes": total_nodes,
            "greedy_k": upper, "lower": lower,
            "pillars": sorted(pillars), "R": R, "secs": seconds}


# ----------------------------------------------------------------------------
# Trace for the GUI.
#
# This runs the exact same search as find_min_cover(), but instead of
# only returning the final answer it records one "step" for every event:
# trying a k, scanning candidates, mounting, unmounting, pruning, and
# each finished layout. The GUI then just plays these steps back with
# Next / Undo / Continue buttons.
#
# Step dict keys: label, why, hl, cameras, cell, tone, tried, blind, k,
# cost, sols, best_cost, ranked, target.
#   hl       COVER_LINES indexes to highlight yellow in the GUI
#   tone     "ok" = green, "bad" = red, "undo" = orange, "sol" = purple
#   ranked   on "scan" steps: [(site, new_count, cost), ...] best-first,
#            so the GUI can draw the "+N" coverage race before mounting
#   target   the blind square being covered on a scan step
# ----------------------------------------------------------------------------
def trace_cover(grid=DEMO_MAP, pillars=frozenset(), R=2, show_skips=True,
                show_rank=True, cap=30000):
    """Run the search and record every step. Returns (steps, truncated, info).

    show_skips  record prune steps and pricier/tied finished layouts
    show_rank   record extra "scan" steps before each mount choice
    cap         stop recording after this many steps (safety valve)
    `truncated` is True if the cap was hit.
    """
    pillars = set(pillars)
    buildings = street_buildings(grid)
    streets = street_cells(grid)
    cover_cache = coverage_from_cache(streets, buildings, R)

    costs = {}
    for site in streets:
        costs[site] = mount_cost(site, buildings)

    base_covered = cover_of(pillars, cover_cache)
    base_cost = sum(costs[site] for site in pillars)

    steps = []

    # Counters shared by add() and the nested search below.
    # `nonlocal` (inside go()) lets go() update them.
    steps_tried = 0
    solutions_found = 0
    best_overall_layout = None
    best_overall_cost = math.inf

    def add(label, why, hl, cameras, cell=None, tone=None, k=None,
            ranked=None, target=None):
        """Append one step. Blind count and cost are computed from `cameras`."""
        camera_list = list(cameras)
        watched_now = cover_of(camera_list, cover_cache)
        blind_now = len(set(streets) - watched_now)
        board_cost = sum(costs[site] for site in camera_list)
        if best_overall_cost == math.inf:
            best_cost_so_far = None
        else:
            best_cost_so_far = best_overall_cost
        steps.append({
            "label": label,
            "why": why,
            "hl": hl,
            "cameras": camera_list,
            "cell": cell,
            "tone": tone,
            "tried": steps_tried,
            "blind": blind_now,
            "k": k,
            "cost": board_cost,
            "sols": solutions_found,
            "best_cost": best_cost_so_far,
            "ranked": ranked,
            "target": target,
        })

    # Step 0: the empty map (pillars, if any, are already bolted in).
    add(f"street map {len(grid)}x{len(grid[0])}: {len(streets)} streets, "
        f"{len(buildings)} walls, range R={R}",
        "Nothing mounted yet (pillars already bolted in). cover_streets(k) starts, "
        "steps_tried += 1. Green = watched, red = still blind; W1 = $1 wall unit, P3 = $3 pole.",
        [0, 1], sorted(pillars))

    # Same bounds as find_min_cover(): the answer is between lower and upper.
    biggest_single_disc = max(len(watched) for watched in cover_cache.values())
    initially_blind = len(set(streets) - base_covered)
    lower = max(len(pillars),
                len(pillars) + street_lower_bound(initially_blind, biggest_single_disc))
    greedy_layout = greedy_cover(streets, buildings, cover_cache, pillars)
    upper = max(len(greedy_layout), lower)

    truncated = False
    info = {"optimal_k": None, "best": None, "cost": None, "per_k": [],
            "nodes": 0, "greedy_k": upper, "lower": lower,
            "pillars": sorted(pillars), "R": R}

    # Try k = lower, lower+1, ... exactly like find_min_cover() does.
    for k_total in range(lower, upper + 1):
        if len(steps) >= cap:
            truncated = True
            break

        cameras_to_add = k_total - len(pillars)
        add(f"trying k={k_total} ({cameras_to_add} new + {len(pillars)} pillars)",
            f"Iterative deepening: prove k={k_total} impossible before trying larger. "
            f"Lower bound L={lower}, greedy upper U={upper}.",
            [0], sorted(pillars), k=k_total)

        # Per-k results (reset for each k). go() updates them via nonlocal.
        best_layout_for_k = None
        best_cost_for_k = math.inf
        branches = 0

        def go(chosen, covered):
            """Same search as in find_min_cover(), but recording steps.

            Returns True only as a "stop, the step cap was hit" signal.
            """
            nonlocal steps_tried, solutions_found
            nonlocal best_overall_layout, best_overall_cost
            nonlocal best_layout_for_k, best_cost_for_k, branches

            if len(steps) >= cap:
                return True
            steps_tried += 1
            branches += 1

            blind = set(streets) - covered

            # Finished layout: every street is watched.
            if not blind:
                solutions_found += 1
                total_cost = base_cost + sum(costs[site] for site in chosen)
                full_layout = sorted(set(chosen) | pillars)
                if total_cost < best_cost_for_k:
                    # Cheapest finish for this k so far: compare with the
                    # best layout at the time and save it if it wins.
                    best_cost_for_k = total_cost
                    best_layout_for_k = list(chosen)
                    if total_cost < best_overall_cost:
                        best_overall_cost = total_cost
                        best_overall_layout = full_layout
                    add(f"k={k_total}: layout covers all, cost ${total_cost} (new best)",
                        "'no blind streets left' is true: every street is watched. "
                        f"Cost ${total_cost} beats the previous best -- save it, go back, keep searching.",
                        [2, 3], full_layout, tone="sol", k=k_total)
                else:
                    # A valid layout, but tied or pricier than the best for
                    # this k. Record it (if wanted), but keep the best.
                    if show_skips:
                        if total_cost == best_cost_for_k:
                            verdict = "tied"
                            verdict_text = "ties the best, not cheaper"
                        else:
                            verdict = "pricier"
                            verdict_text = f"costlier than best ${best_cost_for_k}"
                        add(f"k={k_total}: layout covers all, cost ${total_cost} ({verdict})",
                            "'no blind streets left' is true: valid layout, "
                            f"cost ${total_cost} — {verdict_text}. "
                            "Compared against the best layout at the time; best stays "
                            f"${best_cost_for_k}. Not kept, unwind and keep searching.",
                            [2, 3], full_layout, tone="ok", k=k_total)
                return len(steps) >= cap

            slots_left = cameras_to_add - len(chosen)
            if slots_left <= 0:
                return False  # out of cameras, streets still blind

            # Prune 1 (coverage): cannot finish even with perfect cameras.
            remaining_sites = [site for site in streets
                               if site not in chosen and site not in pillars]
            max_new = 0
            for site in remaining_sites:
                new_count = len(cover_cache[site] - covered)
                if new_count > max_new:
                    max_new = new_count
            if max_new <= 0 or len(blind) > slots_left * max_new:
                if show_skips:
                    add(f"k={k_total}: prune -- {len(blind)} blind > {slots_left} slots x max-new {max_new}",
                        "'cameras used == k' logic: even if every remaining camera adds "
                        "max-new streets, the blind streets cannot all be watched. Give up this branch.",
                        [4, 5], sorted(set(chosen) | pillars), tone="bad", k=k_total)
                return False

            # Prune 2 (cost): cheapest possible finish cannot beat the best.
            money_so_far = base_cost + sum(costs[site] for site in chosen)
            if money_so_far + slots_left * WALL_COST > best_cost_for_k:
                if show_skips:
                    add(f"k={k_total}: prune -- too expensive (${money_so_far} + slots x $1 >= best ${best_cost_for_k})",
                        "Cost bound: cheapest possible finish cannot beat the best layout "
                        "at this k. Skip this bay.",
                        [4, 6], sorted(set(chosen) | pillars), tone="bad", k=k_total)
                return False

            # Uncover-first: only cameras that can see the first blind
            # square are candidates, tried best-first.
            target = sorted(blind)[0]
            viewers = [site for site in remaining_sites
                       if target in cover_cache[site]]

            def viewer_sort_key(site):
                new_streets = len(cover_cache[site] - covered)
                return (-new_streets, costs[site], site[0], site[1])

            viewers.sort(key=viewer_sort_key)

            # Optional "scan" step: show the coverage race (+N badges)
            # before any camera is mounted, so the audience can see the
            # candidates ranked. The loop below still tries them all.
            if show_rank and viewers:
                ranked = []
                for site in viewers:
                    new_count = len(cover_cache[site] - covered)
                    ranked.append((site, new_count, costs[site]))
                winner_site, winner_new, winner_cost = ranked[0]
                top_four_text = ", ".join(
                    f"row {site[0] + 1} col {site[1] + 1} +{new_count} (${price})"
                    for site, new_count, price in ranked[:4])
                if len(ranked) > 4:
                    tail_text = f" + {len(ranked) - 4} more"
                else:
                    tail_text = ""
                add(f"scan {len(ranked)} viewers of blind row {target[0] + 1} col {target[1] + 1}: "
                    f"best row {winner_site[0] + 1} col {winner_site[1] + 1} (+{winner_new} new, ${winner_cost})",
                    f"First blind street is row {target[0] + 1} col {target[1] + 1}. "
                    f"Coverage race (new streets each viewer would add): {top_four_text}{tail_text}. "
                    f"Best-first mounts row {winner_site[0] + 1} col {winner_site[1] + 1} first, but the loop "
                    f"still tries every viewer below.",
                    [5, 6], sorted(set(chosen) | pillars), cell=None, tone=None,
                    k=k_total, ranked=ranked, target=target)
                if len(steps) >= cap:
                    return True

            # Mount each candidate in turn: mount, search deeper, unmount.
            for site in viewers:
                chosen.append(site)
                full_layout = sorted(set(chosen) | pillars)
                if costs[site] == WALL_COST:
                    kind_text = "wall $1"
                else:
                    kind_text = "pole $3"
                add(f"mount {kind_text} at row {site[0] + 1} col {site[1] + 1}",
                    f"First blind street is row {target[0] + 1} col {target[1] + 1}. "
                    f"Site row {site[0] + 1} col {site[1] + 1} sees it ({kind_text}); mark its disc "
                    f"until walls/range, then cover with one fewer slot left.",
                    [5, 6, 7, 8], full_layout, cell=site, tone="ok", k=k_total)

                stop = go(chosen, covered | cover_cache[site])

                chosen.pop()
                if len(steps) >= cap:
                    return True

                # Unmount step is always recorded, so Undo in the GUI has
                # something to show even when pruned branches are hidden.
                add(f"unmount row {site[0] + 1} col {site[1] + 1}; try next",
                    "Nothing below worked (or all of it explored), so unmount and "
                    "unmark the disc; the loop tries the next viewer.",
                    [9], sorted(set(chosen) | pillars), cell=site, tone="undo", k=k_total)

                if stop:
                    return True
            return False

        go([], set(base_covered))
        info["nodes"] += branches
        covered_with_this_k = best_layout_for_k is not None
        info["per_k"].append((k_total, branches, covered_with_this_k))

        if covered_with_this_k:
            # Smallest feasible k found: its count is optimal, and
            # best_cost_for_k is the cheapest price at that count.
            info.update({"optimal_k": k_total,
                         "best": sorted(set(best_layout_for_k) | pillars),
                         "cost": best_cost_for_k})
            add(f"k={k_total} feasible: cheapest within k costs ${best_cost_for_k}",
                f"All smaller k exhausted, so k={k_total} is the minimum count; cheapest "
                f"mix at this k costs ${best_cost_for_k}. Larger k cannot win on count.",
                [2, 3], sorted(set(best_layout_for_k) | pillars), tone="sol", k=k_total)
            break
        else:
            add(f"k={k_total} impossible ({branches} branches)",
                f"Every branch hit 'cameras used == k with blind left'. k={k_total} "
                f"proven impossible -- try k+1.",
                [4], sorted(pillars), tone="bad", k=k_total)

    # Final step: the winning layout.
    if info["optimal_k"] is not None:
        add(f"all streets watched with {info['optimal_k']}: save best (cost ${info['cost']})",
            "Optimal count proven (all smaller k exhausted) and cheapest mix saved. "
            "Install this layout.",
            [], info["best"], tone="sol", k=info["optimal_k"])

    if len(steps) >= cap:
        truncated = True
    return steps, truncated, info


# ----------------------------------------------------------------------------
# Reading pillar input, and drawing the map as plain text for the terminal.
# ----------------------------------------------------------------------------
def parse_pillars(text, grid=DEMO_MAP):
    """Parse GUI text like '3:3, 1:2' (1-based) into {(2, 2), (0, 1)}. Rejects buildings."""
    text = (text or "").strip()
    if not text:
        return set()

    buildings = street_buildings(grid)
    row_count = len(grid)
    column_count = len(grid[0])

    pillars = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"bad pillar entry '{part}', use row:col in 1..{row_count}")

        row_text, column_text = part.split(":", 1)
        # People type 1..N; the code uses 0..N-1, so subtract 1.
        row = int(row_text.strip()) - 1
        column = int(column_text.strip()) - 1

        if not (0 <= row < row_count and 0 <= column < column_count):
            raise ValueError(f"pillar ({row + 1}:{column + 1}) outside 1..{row_count}")
        if (row, column) in buildings:
            raise ValueError(f"pillar ({row + 1}:{column + 1}) sits inside a building")
        pillars.add((row, column))
    return pillars


# Old drafts used this longer name. Keep it as an alias so old imports work.
parse_street_pillars = parse_pillars


def render_street_map(grid=DEMO_MAP, cameras=(), pillars=frozenset(), R=2):
    """Terminal floor plan as text: '###' building, ' W1'/' P3'/'FIX' camera,
    ' * ' watched street, ' . ' blind street."""
    pillars = set(pillars)
    camera_list = list(cameras)
    camera_set = set(camera_list)
    buildings = street_buildings(grid)
    streets = street_cells(grid)

    cover_cache = coverage_from_cache(set(streets), buildings, R)
    covered = cover_of(camera_list, cover_cache)

    lines = []
    for row_index, row_text in enumerate(grid):
        cell_texts = []
        for column_index, _character in enumerate(row_text):
            cell = (row_index, column_index)
            if cell in buildings:
                cell_texts.append("###")
            elif cell in camera_set:
                if cell in pillars:
                    cell_texts.append("FIX")
                elif mount_cost(cell, buildings) == WALL_COST:
                    cell_texts.append(" W1")
                else:
                    cell_texts.append(" P3")
            elif cell in covered:
                cell_texts.append(" * ")
            else:
                cell_texts.append(" . ")
        lines.append(" | ".join(cell_texts))
    return "\n".join(lines)
