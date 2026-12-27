"""Street CCTV camera placement (the real-life part of the project).

This file is the "engine". It does all the maths and searching, but it
draws nothing and needs no screen. The screen part is cctv_gui.py.

Map legend
----------
The city is a small grid of squares (the MAP below):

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
MAP = (
    "##....",
    "##....",
    "......",
    "......",
    "..###.",
    "......",
)


# NOTE: the real code lines shown in the GUI live with the GUI, in
# cctv_gui.py (CODE: one box per function, copied lines numbered
# locally per box, long lines wrapped). Trace steps record which box/line
# is responsible as ("func", "lines")
# pairs: see trace() below. If the search code here changes, copy
# the changed lines into cctv_gui.py as well.


# ----------------------------------------------------------------------------
# Reading the map: which squares are buildings, which are streets?
# A "site" / "cell" below is always a (row, column) pair, numbered from 0.
# ----------------------------------------------------------------------------
def get_walls(grid=MAP):
    """Return the set of (row, column) pairs where the map shows '#'."""
    walls = set()
    for row, line in enumerate(grid):
        for col, map_character in enumerate(line):
            if map_character == "#":
                walls.add((row, col))
    return walls


def get_streets(grid=MAP):
    """Return the set of (row, column) pairs where the map shows '.'."""
    streets = set()
    for row, line in enumerate(grid):
        for col, map_character in enumerate(line):
            if map_character == ".":
                streets.add((row, col))
    return streets


def price(site, walls):
    """Price of a camera at `site`: $1 next to a building, otherwise $3.

    "Next to" means the four squares sharing an edge (up/down/left/right).
    Diagonal neighbours do not count.
    """
    row, col = site
    dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))  # down, up, right, left
    for drow, dcol in dirs:
        nb = (row + drow, col + dcol)
        if nb in walls:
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
# line_hits_box() asks: does the line touch this box?
# It uses the classic Liang-Barsky clipping idea:
#   * Walk along the line with a parameter t that goes 0 -> 1
#     (0 = start point, 1 = end point).
#   * The box limits which part of the line can possibly be inside it:
#     keep the latest "enter" time and the earliest "exit" time.
#   * If enter is still <= exit at the end, the line does touch the box.
# Touching counts as blocked, so we err on the "blocked" side.
# ----------------------------------------------------------------------------
def line_hits_box(x1, y1, x2, y2, xmin, xmax, ymin, ymax, eps=1e-9):
    """True if the segment (x1,y1)->(x2,y2) touches the rectangle.

    The rectangle spans x in [xmin, xmax] and y in [ymin, ymax].
    `eps` is a tiny tolerance so floating-point dust does not flip answers.
    """
    dx = x2 - x1
    dy = y2 - y1

    # t must stay between enter and leave to be inside the box.
    enter = 0.0   # we enter the box no earlier than the start point
    leave = 1.0    # we leave the box no later than the end point

    # Each box edge gives one test. rate is the line's speed
    # towards that edge; dist is how far the start is from it.
    edges = (
        (-dx, x1 - xmin),   # left edge
        (dx, xmax - x1),    # right edge
        (-dy, y1 - ymin),   # bottom edge
        (dy, ymax - y1),    # top edge
    )
    for rate, dist in edges:
        if abs(rate) < eps:
            # Line runs parallel to this edge: it can only be inside
            # if the start point is already on the correct side.
            if dist < 0:
                return False
        else:
            # Fraction t where the line crosses this edge.
            t = dist / rate
            if rate < 0:
                # Entering the box through this edge.
                if t > leave:
                    return False
                if t > enter:
                    enter = t
            else:
                # Leaving the box through this edge.
                if t < enter:
                    return False
                if t < leave:
                    leave = t
    return enter <= leave + eps


def blocked(cam_sq, target_sq, walls):
    """True if a building blocks the view from `cam_sq` square to `target_sq` square.

    `cam_sq` and `target_sq` are (row, column) pairs. We test centre to centre,
    so we add 0.5 to each coordinate to land in the middle of a square.
    """
    x1, y1 = cam_sq[1] + 0.5, cam_sq[0] + 0.5
    x2, y2 = target_sq[1] + 0.5, target_sq[0] + 0.5

    for brow, bcol in walls:
        # This building is a box: x in [col, col+1], y in [row, row+1].
        if line_hits_box(x1, y1, x2, y2,
                          bcol, bcol + 1,
                          brow, brow + 1):
            return True
    return False


def sees(site, cam_range=2, walls=None, streets=None, grid=MAP):
    """All street squares watched by one camera at `site` with range cam_range.

    A street square is watched when it is within distance cam_range AND no
    building blocks the straight line to it. The camera's own square
    always counts (distance 0, and a line of length 0 crosses nothing).
    """
    if walls is None:
        walls = get_walls(grid)
    if streets is None:
        streets = get_streets(grid)

    watched = set()
    row, col = site
    for row2, col2 in streets:
        distance = math.hypot(row - row2, col - col2)
        # +1e-9: tiny tolerance so "exactly cam_range away" is not lost to rounding.
        if distance <= cam_range + 1e-9:
            if not blocked(site, (row2, col2), walls):
                watched.add((row2, col2))
    return watched


def covered_by(sites, covers, grid=MAP):
    """Union of the watched squares of several sites (what they cover together)."""
    covered = set()
    for site in sites:
        covered.update(covers.get(site, set()))
    return covered


def make_covers(streets, walls, cam_range):
    """Precompute {site: watched-set} once for every street square.

    The search asks "what does this camera see?" thousands of times.
    Computing it once and storing it in a dict (the covers) is much faster
    than recomputing the geometry every time.
    """
    covers = {}
    for site in streets:
        covers[site] = sees(site, cam_range, walls, streets)
    return covers


# ----------------------------------------------------------------------------
# Bounds: the smallest possible k and a first possible k.
# Knowing L <= answer <= U means the search only tries k = L, L+1, ..., U.
# ----------------------------------------------------------------------------
def greedy(streets, walls, covers, pillars=frozenset()):
    """A quick, merely-good cover. Returns the list of sites it picked.

    Greedy idea: again and again, mount whichever camera watches the
    most still-blind streets (cheapest first when two cameras tie).
    This always finishes (every site sees at least itself), and the
    number of cameras it uses is the upper bound U.
    """
    covered = covered_by(pillars, covers)
    picked = list(pillars)

    # Keep picking until nothing is blind.
    while True:
        blind = set(streets) - covered
        if not blind:
            break

        best_site = None
        best_new = -1
        for site in sorted(streets):
            if site in picked:
                continue  # already mounted; pick something new
            new_n = len(covers[site] - covered)
            beats_best = new_n > best_new
            ties_cheaper = (
                new_n == best_new
                and best_site is not None
                and price(site, walls) < price(best_site, walls)
            )
            if beats_best or ties_cheaper:
                best_site = site
                best_new = new_n

        # Safety net: if nothing new can be watched, stop.
        # (On our map this never happens, because a site sees itself.)
        if best_site is None or best_new <= 0:
            break

        picked.append(best_site)
        covered.update(covers[best_site])

    return picked


def min_cams(blind_n, most_one):
    """Smallest k that could possibly work: ceil(uncovered / most_one).

    Even the best single camera watches at most `most_one` new streets,
    so k cameras can cover at most k * most_one. To cover everything we
    need k * most_one >= blind_n, i.e. k >= uncovered / most_one.
    The formula (a + b - 1) // b is integer "round up" division.
    """
    if blind_n <= 0:
        return 0
    if most_one <= 0:
        # No camera watches anything new: give up and report all of them.
        return blind_n
    return (blind_n + most_one - 1) // most_one


# ----------------------------------------------------------------------------
# The optimal search.
#
# Plain-English version of best_cover():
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
def best_cover(grid=MAP, pillars=frozenset(), cam_range=2):
    """Find the fewest cameras that watch every street; cheapest among those.

    Returns a dict with keys:
      k   minimum number of cameras (pillars included)
      best_sites   sorted list of (row, column) sites of the best layout
      best_cost   total price of that layout
      per_k   [(k, branches, covered?), ...] for every k tried
      tries   total branches tried across all k
      U   upper bound U from greedy()
      L   lower bound L
      pillars   the pillars that were fixed (sorted list)
      cam_range   the range that was used
      secs   seconds spent searching (absent if pillars already cover all)
    """
    pillars = set(pillars)
    walls = get_walls(grid)
    streets = get_streets(grid)

    # A pillar must sit on a street square: not inside a building,
    # and not off the map entirely.
    for pillar_row, pillar_column in pillars:
        if (pillar_row, pillar_column) in walls:
            raise ValueError(
                f"pillar at row {pillar_row + 1} col {pillar_column + 1} "
                "sits inside a building")
        if (pillar_row, pillar_column) not in streets:
            raise ValueError(
                f"pillar at row {pillar_row + 1} col {pillar_column + 1} "
                "is off the street map")

    # Precompute coverage and prices once; the search only looks these up.
    covers = make_covers(streets, walls, cam_range)
    prices = {}
    for site in streets:
        prices[site] = price(site, walls)

    # Pillars come pre-installed: their coverage and cost are the starting
    # point of every branch ("base"), and they count towards k.
    pillar_cover = covered_by(pillars, covers)
    pillar_cost = sum(prices[site] for site in pillars)

    # Special case: the pillars alone already watch every street.
    if pillar_cover >= streets:
        return {"k": len(pillars), "best_sites": sorted(pillars),
                "best_cost": pillar_cost, "per_k": [], "tries": 0,
                "U": len(pillars), "L": len(pillars),
                "pillars": sorted(pillars), "cam_range": cam_range}

    # Bounds: the answer is somewhere between L and U (inclusive).
    most_one = max(len(watched) for watched in covers.values())
    blind_start = len(set(streets) - pillar_cover)
    L = len(pillars) + min_cams(blind_start, most_one)
    greedy_sites = greedy(streets, walls, covers, pillars)
    U = len(greedy_sites)
    L = max(L, len(pillars))
    U = max(U, L)

    per_k = []
    tries = 0
    start = time.perf_counter()

    # Try each k from small to large. The first k that works wins on count.
    for k in range(L, U + 1):
        extra = k - len(pillars)

        # Best layout found for THIS k so far. `nonlocal` lets the nested
        # search() function update these variables from the enclosing loop.
        best_k_sites = None
        best_k_cost = math.inf
        tries_k = 0

        def search(chosen, covered):
            """Backtracking search inside one fixed k.

            chosen  = sites mounted on this branch (pillars not included)
            covered = streets already watched (pillars included)
            """
            nonlocal best_k_sites, best_k_cost, tries_k
            tries_k += 1

            blind = set(streets) - covered

            # Finished layout: every street is watched. Keep track of the
            # cheapest one seen so far ("best layout at the time").
            if not blind:
                cost = pillar_cost + sum(prices[site] for site in chosen)
                if cost < best_k_cost:
                    best_k_cost = cost
                    best_k_sites = list(chosen)
                return

            slots = extra - len(chosen)
            if slots <= 0:
                return  # no cameras left, but streets are still blind

            # Prune 1 (coverage): even if every remaining camera adds the
            # maximum possible new streets, can we still finish in time?
            unused = [site for site in streets
                               if site not in chosen and site not in pillars]
            best_new = 0
            for site in unused:
                new_n = len(covers[site] - covered)
                if new_n > best_new:
                    best_new = new_n
            if best_new <= 0 or len(blind) > slots * best_new:
                return

            # Prune 2 (cost): assume every remaining camera is the cheapest
            # ($1). If even that cannot beat the best layout, give up.
            # The comparison is strict ('>'): a finish that would only tie
            # the best is still explored, so tied/pricier layouts can be
            # recorded by the GUI trace while the cheapest stays the answer.
            spent = pillar_cost + sum(prices[site] for site in chosen)
            if spent + slots * WALL_COST > best_k_cost:
                return

            # Uncover-first: work on the first blind street square.
            first_blind = sorted(blind)[0]
            options = [site for site in unused
                       if first_blind in covers[site]]

            # Best-first order: most new streets, then cheapest,
            # then topmost row, then leftmost column.
            def rank(site):
                new_streets = len(covers[site] - covered)
                return (-new_streets, prices[site], site[0], site[1])

            options.sort(key=rank)

            # Try each viewer: mount it, search deeper, unmount it.
            for site in options:
                chosen.append(site)
                search(chosen, covered | covers[site])
                chosen.pop()

        search([], set(pillar_cover))
        tries += tries_k

        found = best_k_sites is not None
        per_k.append((k, tries_k, found))

        # First feasible k wins on count; its cheapest layout wins on cost.
        if found:
            secs = time.perf_counter() - start
            return {"k": k,
                    "best_sites": sorted(best_k_sites + list(pillars)),
                    "best_cost": best_k_cost, "per_k": per_k, "tries": tries,
                    "U": U, "L": L,
                    "pillars": sorted(pillars), "cam_range": cam_range, "secs": secs}

    # No k worked (should not happen: greedy always finds one, and the
    # loop includes greedy's k). Fall back to the greedy layout so that
    # callers always get a usable answer.
    secs = time.perf_counter() - start
    greedy_cost = sum(prices[site] for site in greedy_sites)
    return {"k": U, "best_sites": sorted(greedy_sites),
            "best_cost": greedy_cost, "per_k": per_k, "tries": tries,
            "U": U, "L": L,
            "pillars": sorted(pillars), "cam_range": cam_range, "secs": secs}


# ----------------------------------------------------------------------------
# Trace for the GUI.
#
# This runs the exact same search as best_cover(), but instead of
# only returning the final answer it records one "step" for every event:
# trying a k, scanning candidates, mounting, unmounting, pruning, and
# each finished layout. The GUI then just plays these steps back with
# Next / Undo / Continue buttons.
#
# Step dict keys: label, why, func,
# lines, stack, arrow,
# depth, cams, cell, tone,
# branches, blind_n,
# k, cost,
# done, best_cost,
# ranked, first_blind.
#   func  function responsible for this step (its GUI box glows)
#   lines  [(func, local_line), ...] lines to highlight yellow
#            (may name a secondary function, e.g. price on a mount step)
#   stack    call stack root->active; stack[-1] == responsible function (dim glow in GUI)
#   arrow  (sender, receiver, arg_label) active call arrow, or None
#   depth    live search() frames at recording time, or None when search is absent
#   tone     "valid" = green, "blocked" = red, "undo" = orange, "solution" = purple
#   ranked   on the sort step (search line 28): [(site, new_streets_it_adds, cost), ...]
#            best-first, so the GUI can draw the "+N" coverage race before mounting
#   first_blind   the blind square being covered on a scan step
#   vals   variables in scope at the highlighted line (copies):
#            cam_range + pillars always; L/U/k/new-allowed once
#            the k loop starts; inside search also chosen,
#            blind, best_k_cost and
#            tries_k, plus slots /
#            best_new / spent /
#            first_blind / site only from the line that assigns them
# ----------------------------------------------------------------------------
def trace(grid=MAP, pillars=frozenset(), cam_range=2, show_prunes=True,
                show_race=True, max_steps=30000):
    """Run the search and record every executed line. Returns (steps, cut, summary).

    Recording is line-by-line: each step highlights exactly one
    displayed line (trace/search/rank), in true execution order.
    The search prep assignments (blind, slots, unused, the best_new
    scan updates, spent) are displayed and stepped; the bound prep
    (most_one/L/U/greedy) is displayed in the trace box but runs
    silently between steps, as do the non-record sites of the
    best_new scan and the Load-time helpers (sees/blocked/geometry,
    whose full code the GUI shows in display-only boxes).

    show_prunes  record steps that prune / finish pricier or tied
    show_race   attach the "+N" race payload to each sort step
    max_steps         stop recording after this many steps (safety valve)
    `cut` is True if the max_steps was hit.
    """
    pillars = set(pillars)
    walls = get_walls(grid)
    streets = get_streets(grid)
    covers = make_covers(streets, walls, cam_range)

    prices = {}
    for site in streets:
        prices[site] = price(site, walls)

    pillar_cover = covered_by(pillars, covers)
    pillar_cost = sum(prices[site] for site in pillars)

    steps = []

    # Counters shared by add_step() and the nested search below.
    # `nonlocal` (inside search()) lets search() update them.
    branches = 0
    done_count = 0
    best_done = None
    best_done_cost = math.inf

    def add_step(label, why, func, lines, stack, cams, arrow=None, depth=None,
            cell=None, tone=None, k=None, ranked=None, first_blind=None, vals=None):
        """Append one step. Blind count and cost are computed from `cams`.

        func/lines/stack/arrow/depth freeze the call situation at this
        event (which function box glows, which lines highlight, which
        arrow is active, recursion depth), so the GUI draws it all from
        the tape and Undo is just showing an earlier step.
        """
        snap_list = list(cams)
        # Freeze the variables in scope at this line for the watch panel.
        # cam_range / pillars always exist in trace();
        # the caller adds L/U/k/search locals only when already assigned.
        out = {"cam_range": cam_range, "pillars": tuple(sorted(pillars))}
        if vals:
            out.update(vals)
        seen = covered_by(snap_list, covers)
        blind_n = len(set(streets) - seen)
        snap_cost = sum(prices[site] for site in snap_list)
        if best_done_cost == math.inf:
            best_cost = None
        else:
            best_cost = best_done_cost
        steps.append({
            "label": label,
            "why": why,
            "func": func,
            "lines": lines,
            "stack": stack,
            "arrow": arrow,
            "depth": depth,
            "cams": snap_list,
            "cell": cell,
            "tone": tone,
            "branches": branches,
            "blind_n": blind_n,
            "k": k,
            "cost": snap_cost,
            "done": done_count,
            "best_cost": best_cost,
            "best_done": list(best_done) if best_done is not None else None,
            "ranked": ranked,
            "first_blind": first_blind,
            "vals": out,
        })

    def emit(label, why, func, lines, stack, cams, **kwargs):
        """Record one single-line step; return True when the tape cap is hit."""
        add_step(label, why, func, lines, stack, cams, **kwargs)
        return len(steps) >= max_steps

    # Setup steps: one per displayed trace() setup line (the prices
    # loop over every street is shown once, not once per street).
    # Nothing is mounted yet (pillars already bolted in). Green =
    # watched, red = still blind; W1 = $1 wall unit, P3 = $3 pole.
    add_step(f"street map {len(grid)}x{len(grid[0])}: {len(streets)} streets, "
        f"{len(walls)} walls, range R={cam_range}",
        "`walls = get_walls(grid)` — collect the building squares first: "
        f"{len(walls)} walls on the {len(grid)}x{len(grid[0])} map.",
        "trace", [("trace", 2)],
        ["trace"], sorted(pillars))
    emit("trace: streets = get_streets(grid)",
        "`streets = get_streets(grid)` — the street squares cameras must "
        f"watch: {len(streets)} of them.",
        "trace", [("trace", 3)], ["trace"], sorted(pillars))
    emit("trace: covers = make_covers(...)",
        "`covers = make_covers(streets, walls, cam_range)` — precompute "
        f"which streets each site sees at range R={cam_range}.",
        "trace", [("trace", 4)], ["trace"], sorted(pillars))
    emit("trace: for site in streets:",
        "`for site in streets:` — price loop over every street site "
        "(shown once; it runs once per street).",
        "trace", [("trace", 6)], ["trace"], sorted(pillars))
    emit("trace: prices[site] = price(site, walls)",
        "`prices[site] = price(site, walls)` — $1 next to a wall, $3 pole.",
        "trace", [("trace", 7)], ["trace"], sorted(pillars))
    emit("trace: pillar_cover = covered_by(pillars, covers)",
        "`pillar_cover = covered_by(pillars, covers)` — streets already "
        f"watched by the fixed pillars: {len(pillar_cover)}.",
        "trace", [("trace", 8)], ["trace"], sorted(pillars))

    # Same bounds as best_cover(): the answer is between lower and upper.
    most_one = max(len(watched) for watched in covers.values())
    blind_start = len(set(streets) - pillar_cover)
    L = max(len(pillars),
                len(pillars) + min_cams(blind_start, most_one))
    greedy_sites = greedy(streets, walls, covers, pillars)
    U = max(len(greedy_sites), L)

    cut = False
    summary = {"k": None, "best_sites": None, "best_cost": None, "per_k": [],
            "tries": 0, "U": U, "L": L,
            "pillars": sorted(pillars), "cam_range": cam_range}

    # Try k = lower, lower+1, ... exactly like best_cover() does.
    for k in range(L, U + 1):
        if len(steps) >= max_steps:
            cut = True
            break

        extra = k - len(pillars)
        if emit(f"trying k={k} ({extra} new + {len(pillars)} pillars)",
            f"Iterative deepening: prove k={k} impossible before trying larger. "
            f"Lower bound L={L}, greedy upper U={U}.",
            "trace",
            [("trace", 22)],
            ["trace"], sorted(pillars),
            arrow=("trace", "search", "[], base"), k=k,
            vals={"L": L,
                             "U": U,
                             "k": k,
                             "extra": extra}):
            cut = True
            break

        # Per-k results (reset for each k). search() updates them via nonlocal.
        best_k_sites = None
        best_k_cost = math.inf
        tries_k = 0

        def search(chosen, covered):
            """Same search as in best_cover(), recording one step per line.

            Steps follow the displayed search/rank code line by line
            (exactly one highlighted line each): prep assignments
            (blind 3, slots 15-16, unused 17, best_new scan 18/22,
            spent 24), finished check 4, prune checks 23 and 25,
            first-blind/options 26-27, rank() calls during the sort
            on line 28, then per candidate lines 29, 30, 31
            (recurse) and 32 (pop). Inside the best_new scan only
            record-breaking updates step; other sites are scanned
            silently between steps. Returns True only as a "stop,
            the step cap was hit" signal.
            """
            nonlocal branches, done_count
            nonlocal best_done, best_done_cost
            nonlocal best_k_sites, best_k_cost, tries_k

            if len(steps) >= max_steps:
                return True
            branches += 1
            tries_k += 1

            blind = set(streets) - covered

            # Variables already assigned in this frame at this point. Each
            # step below adds extras only from the line that assigns
            # them (slots, best_new, spent, first_blind, site), so an
            # unassigned variable stays absent from vals and the GUI
            # watch shows "—".
            def watch(**add):
                out = {
                    "L": L,
                    "U": U,
                    "k": k,
                    "extra": extra,
                    "chosen": tuple(chosen),
                    "blind": tuple(sorted(blind)),
                    "best_k_cost": best_k_cost,
                    "tries_k": tries_k,
                }
                out.update(add)
                return out

            def rank_key(site):
                """rank() key calls during options.sort(key=rank), recorded.

                Returns (rank_tuple, full). Reads slots/best_new/spent/
                first_blind from this frame at call time (the sort).
                """
                new_n = len(covers[site] - covered)
                rank_vals = watch(slots=slots, best_new=best_new, spent=spent,
                                  first_blind=first_blind, site=site,
                                  adds=new_n, site_price=prices[site])
                if emit(f"rank(({site[0] + 1},{site[1] + 1})): +{new_n} new streets",
                        "`new_streets = len(covers[site] - covered)` — this "
                        "viewer would watch that many still-blind streets.",
                        "rank", [("rank", 2)], ["trace", "search", "rank"],
                        sorted(set(chosen) | pillars),
                        arrow=("search", "rank", "site"),
                        depth=len(chosen) + 1, cell=site, k=k,
                        first_blind=first_blind, vals=rank_vals):
                    return None, True
                rank_tuple = (-new_n, prices[site], site[0], site[1])
                if emit(f"rank(({site[0] + 1},{site[1] + 1})): return {rank_tuple}",
                        "`return (-new_streets, prices[site], site[0], site[1])` "
                        "— sort key: most new streets first, then cheapest.",
                        "rank", [("rank", 5)], ["trace", "search", "rank"],
                        sorted(set(chosen) | pillars),
                        arrow=("search", "rank", "site"),
                        depth=len(chosen) + 1, cell=site, k=k,
                        first_blind=first_blind, vals=rank_vals):
                    return rank_tuple, True
                return rank_tuple, False

            here_cams = lambda: sorted(set(chosen) | pillars)

            # Display line 3: which streets are still blind on this branch?
            if emit(f"k={k}: blind = {len(blind)} streets unwatched",
                    "`blind = set(streets) - covered` — streets not "
                    "watched by the pillars plus the cameras already "
                    "chosen on this branch.",
                    "search", [("search", 3)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k, vals=watch()):
                return True

            # Display line 4: finished layout?
            if not blind:
                done_count += 1
                cost = pillar_cost + sum(prices[site] for site in chosen)
                full_sites = sorted(set(chosen) | pillars)
                if cost < best_k_cost:
                    best_k_cost = cost
                    best_k_sites = list(chosen)
                    if cost < best_done_cost:
                        best_done_cost = cost
                        best_done = full_sites
                    emit(f"k={k}: layout covers all, cost ${cost} (new best)",
                        "`if not blind:` — true: every street is watched. "
                        f"Cost ${cost} is the cheapest at k={k} so far — save "
                        "it, then return and keep searching.",
                        "search", [("search", 4)], ["trace", "search"], full_sites,
                        depth=len(chosen) + 1, tone="solution", k=k, vals=watch())
                elif show_prunes:
                    verdict = "ties the best, not cheaper" if cost == best_k_cost else f"costlier than best ${best_k_cost}"
                    emit(f"k={k}: layout covers all, cost ${cost} ({verdict})",
                        "`if not blind:` — true: a valid layout, but it "
                        f"{verdict}. Best stays ${best_k_cost}; return and "
                        "keep searching.",
                        "search", [("search", 4)], ["trace", "search"], full_sites,
                        depth=len(chosen) + 1, tone="valid", k=k, vals=watch())
                return len(steps) >= max_steps
            if emit(f"k={k}: {len(blind)} blind streets remain",
                    "`if not blind:` — false: this layout is not finished, "
                    f"{len(blind)} streets are still unwatched.",
                    "search", [("search", 4)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k, vals=watch()):
                return True

            # Display line 15: camera slots left under this k.
            slots = extra - len(chosen)
            if emit(f"k={k}: slots = {slots} cameras left",
                    "`slots = extra - len(chosen)` — `extra` is k "
                    "minus pillars; `chosen` cameras are already "
                    "mounted on this branch.",
                    "search", [("search", 15)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k, vals=watch(slots=slots)):
                return True

            # Display line 16: any slots left?
            if slots <= 0:
                if not show_prunes:
                    return False
                if emit(f"k={k}: prune -- no slots left, {len(blind)} blind",
                        "`if slots <= 0:` — true: the camera budget "
                        f"for k={k} is used but {len(blind)} streets "
                        "are still blind. Give up this branch.",
                        "search", [("search", 16)], ["trace", "search"], here_cams(),
                        depth=len(chosen) + 1, tone="blocked", k=k,
                        vals=watch(slots=slots)):
                    return True
                return False
            if emit(f"k={k}: slots {slots} > 0",
                    "`if slots <= 0:` — false: cameras remain to place.",
                    "search", [("search", 16)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k, vals=watch(slots=slots)):
                return True

            # Display line 17: sites that could still take a camera.
            unused = [site for site in streets
                      if site not in chosen and site not in pillars]
            if emit(f"{len(unused)} unused sites",
                    "`unused = [site for site in streets if site "
                    "not in chosen and site not in pillars]` — sites "
                    "with no camera yet on this branch; only these "
                    "can be mounted next.",
                    "search", [("search", 17)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k, vals=watch(slots=slots)):
                return True

            # Display lines 18-22: best_new = most new streets any single
            # unused camera would add. Only record-breaking updates
            # emit a step (line 22); other sites scan silently.
            best_new = 0
            if emit("best_new = 0",
                    "`best_new = 0` — running maximum: the most NEW "
                    "streets one unused camera can add. The loop "
                    "below raises it whenever a site beats it.",
                    "search", [("search", 18)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k,
                    vals=watch(slots=slots, best_new=best_new)):
                return True
            for site in unused:
                new_n = len(covers[site] - covered)
                if new_n > best_new:
                    prev_new = best_new
                    best_new = new_n
                    if emit(f"best_new {prev_new} -> {best_new} at row {site[0] + 1} col {site[1] + 1}",
                            "`best_new = new_n` — this site would "
                            f"watch {new_n} still-blind streets "
                            "(`new_n = len(covers[site] - covered)`), "
                            f"more than the previous max {prev_new}.",
                            "search", [("search", 22)], ["trace", "search"], here_cams(),
                            depth=len(chosen) + 1, cell=site, k=k,
                            vals=watch(slots=slots, best_new=best_new,
                                       site=site, adds=new_n,
                                       site_price=prices[site])):
                        return True

            # Display line 23: coverage prune check.
            if best_new <= 0 or len(blind) > slots * best_new:
                if not show_prunes:
                    return False
                emit(f"k={k}: prune -- {len(blind)} blind > {slots} slots x max-new {best_new}",
                    "`if best_new <= 0 or len(blind) > slots * best_new:` — "
                    f"true: even perfect cameras cannot watch {len(blind)} "
                    f"blind streets with {slots} slots (max {best_new} new "
                    "each). Give up this branch.",
                    "search", [("search", 23)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, tone="blocked", k=k,
                    vals=watch(slots=slots, best_new=best_new))
                return len(steps) >= max_steps
            if emit(f"k={k}: coverage prune passes ({len(blind)} blind <= {slots} x {best_new})",
                    "`if best_new <= 0 or len(blind) > slots * best_new:` — "
                    f"false: {len(blind)} blind streets can still be covered "
                    f"by {slots} cameras adding at most {best_new} new each.",
                    "search", [("search", 23)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k,
                    vals=watch(slots=slots, best_new=best_new)):
                return True

            # Display line 24: money already spent on this branch.
            spent = pillar_cost + sum(prices[site] for site in chosen)
            if emit(f"k={k}: spent ${spent} so far",
                    "`spent = pillar_cost + sum(prices[site] for "
                    "site in chosen)` — money already committed on "
                    "this branch before placing more cameras.",
                    "search", [("search", 24)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k,
                    vals=watch(slots=slots, best_new=best_new, spent=spent)):
                return True

            # Display line 25: cost prune check.
            if spent + slots * WALL_COST > best_k_cost:
                if not show_prunes:
                    return False
                emit(f"k={k}: prune -- too expensive (${spent} + slots x $1 > best ${best_k_cost})",
                    "`if spent + slots * WALL_COST > best_k_cost:` — true: "
                    f"even the cheapest finish (${spent} + {slots} x $1) "
                    f"cannot beat the best ${best_k_cost}. Skip this branch.",
                    "search", [("search", 25)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, tone="blocked", k=k,
                    vals=watch(slots=slots, best_new=best_new, spent=spent))
                return len(steps) >= max_steps
            best_txt = f"${best_k_cost}" if best_k_cost != math.inf else "none yet"
            if emit(f"k={k}: cost prune passes (spent ${spent})",
                    "`if spent + slots * WALL_COST > best_k_cost:` — false: "
                    f"the cheapest possible finish (${spent + slots}) can "
                    f"still beat best {best_txt}.",
                    "search", [("search", 25)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k,
                    vals=watch(slots=slots, best_new=best_new, spent=spent)):
                return True

            # Display line 26: first blind street.
            first_blind = sorted(blind)[0]
            if emit(f"first blind street row {first_blind[0] + 1} col {first_blind[1] + 1}",
                    "`first_blind = sorted(blind)[0]` — work on the first "
                    "unwatched street; any full layout must watch it.",
                    "search", [("search", 26)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, cell=first_blind, k=k,
                    first_blind=first_blind,
                    vals=watch(slots=slots, best_new=best_new, spent=spent,
                               first_blind=first_blind)):
                return True

            # Display line 27: candidate viewers of the first blind street.
            options = [site for site in unused
                       if first_blind in covers[site]]
            if emit(f"{len(options)} viewers can watch the first blind street",
                    "`options = [site for site in unused if first_blind in "
                    "covers[site]]` — branch only on cameras that watch the "
                    f"first blind street ({len(options)} of them).",
                    "search", [("search", 27)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, cell=first_blind, k=k,
                    first_blind=first_blind,
                    vals=watch(slots=slots, best_new=best_new, spent=spent,
                               first_blind=first_blind)):
                return True

            # Display line 28: sort best-first (rank() fires once per option first).
            keys = {}
            for cand in options:
                key_tuple, full = rank_key(cand)
                if full:
                    return True
                keys[cand] = key_tuple
            options.sort(key=lambda site: keys[site])
            ranked = [(site, len(covers[site] - covered), prices[site])
                      for site in options]
            top_txt = ", ".join(
                f"row {site[0] + 1} col {site[1] + 1} +{new_n} (${site_price})"
                for site, new_n, site_price in ranked[:4])
            more_txt = f" + {len(ranked) - 4} more" if len(ranked) > 4 else ""
            top_site, top_new, top_cost = ranked[0]
            if emit(f"ranked {len(ranked)} viewers: best row {top_site[0] + 1} col {top_site[1] + 1} (+{top_new} new, ${top_cost})",
                    f"`options.sort(key=rank)` — best-first by most new "
                    f"streets, then cheapest. Race: {top_txt}{more_txt}. "
                    f"Mount row {top_site[0] + 1} col {top_site[1] + 1} first, "
                    "but the loop still tries every viewer.",
                    "search", [("search", 28)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, cell=first_blind, k=k,
                    ranked=ranked if show_race else None,
                    first_blind=first_blind,
                    vals=watch(slots=slots, best_new=best_new, spent=spent,
                               first_blind=first_blind)):
                return True

            # Display lines 29-32: mount each candidate, search deeper, unmount.
            for site in options:
                if emit(f"try viewer row {site[0] + 1} col {site[1] + 1} (${prices[site]})",
                        "`for site in options:` — next candidate viewer "
                        f"(screen row {site[0] + 1}, col {site[1] + 1}).",
                        "search", [("search", 29)], ["trace", "search"], here_cams(),
                        depth=len(chosen) + 1, cell=site, k=k,
                        first_blind=first_blind,
                        vals=watch(slots=slots, best_new=best_new, spent=spent,
                                   first_blind=first_blind, site=site)):
                    return True
                chosen.append(site)
                adds = len(covers[site] - covered)
                site_price = prices[site]
                cam_type = "wall $1" if site_price == WALL_COST else "pole $3"
                mount_vals = watch(slots=slots, best_new=best_new, spent=spent,
                                   first_blind=first_blind, site=site,
                                   adds=adds, site_price=site_price)
                if emit(f"mount {cam_type} at row {site[0] + 1} col {site[1] + 1}",
                        "`chosen.append(site)` — mount the "
                        f"{cam_type} camera: it watches the first blind "
                        f"street and {adds} new streets in total.",
                        "search", [("search", 30)], ["trace", "search"],
                        sorted(set(chosen) | pillars),
                        arrow=("search", "search", "chosen+site"),
                        depth=len(chosen), cell=site, tone="valid", k=k,
                        first_blind=first_blind, vals=mount_vals):
                    return True
                if emit(f"k={k}: search deeper with row {site[0] + 1} col {site[1] + 1} mounted",
                        "`full = search(chosen, covered | covers[site])` — "
                        "recurse with this camera mounted and its streets "
                        "marked covered.",
                        "search", [("search", 31)], ["trace", "search"],
                        sorted(set(chosen) | pillars),
                        arrow=("search", "search", "chosen+site"),
                        depth=len(chosen), cell=site, tone="valid", k=k,
                        first_blind=first_blind, vals=mount_vals):
                    return True

                full = search(chosen, covered | covers[site])

                chosen.pop()
                if len(steps) >= max_steps:
                    return True
                if emit(f"unmount row {site[0] + 1} col {site[1] + 1}; try next",
                        "`chosen.pop()` — nothing below worked (or all of "
                        "it was explored), so unmount and unmark its "
                        "streets; the loop tries the next viewer.",
                        "search", [("search", 32)], ["trace", "search"],
                        sorted(set(chosen) | pillars),
                        depth=len(chosen) + 1, cell=site, tone="undo", k=k,
                        first_blind=first_blind,
                        vals=watch(slots=slots, best_new=best_new, spent=spent,
                                   first_blind=first_blind, site=site,
                                   adds=adds, site_price=site_price)):
                    return True
                if full:
                    return True

            if emit(f"k={k}: every viewer tried here",
                    "`for site in options:` — no viewers left, so the loop "
                    "ends and this frame returns False.",
                    "search", [("search", 29)], ["trace", "search"], here_cams(),
                    depth=len(chosen) + 1, k=k, first_blind=first_blind,
                    vals=watch(slots=slots, best_new=best_new, spent=spent,
                               first_blind=first_blind)):
                return True
            return False

        # Trace display line 27: the call itself, recorded just before it runs.
        add_step(f"k={k}: search([], set(pillar_cover))",
            "`search([], set(pillar_cover))` — start this k with nothing "
            "chosen yet; pillars (if any) already watch some streets.",
            "trace", [("trace", 27)], ["trace"], sorted(pillars),
            arrow=("trace", "search", "[], base"), k=k,
            vals={"L": L, "U": U, "k": k, "extra": extra})

        search([], set(pillar_cover))
        summary["tries"] += tries_k
        found = best_k_sites is not None
        summary["per_k"].append((k, tries_k, found))

        if found:
            # Smallest feasible k found: its count is optimal, and
            # best_k_cost is the cheapest price at that count.
            summary.update({"k": k,
                         "best_sites": sorted(set(best_k_sites) | pillars),
                         "best_cost": best_k_cost})
            add_step(f"k={k} feasible: cheapest within k costs ${best_k_cost}",
                f"All smaller k exhausted, so k={k} is the minimum count; cheapest "
                f"mix at this k costs ${best_k_cost}. Larger k cannot win on count.",
                "trace", [("trace", 22)], ["trace"],
                sorted(set(best_k_sites) | pillars), tone="solution", k=k,
                vals={"L": L,
                                 "U": U,
                                 "k": k,
                                 "extra": extra,
                                 "best_k_cost": best_k_cost,
                                 "tries_k": tries_k})
            break
        else:
            add_step(f"k={k} impossible ({tries_k} branches)",
                f"Every branch hit 'cameras used == k with blind left'. k={k} "
                f"proven impossible -- try k+1.",
                "trace", [("trace", 22)], ["trace"],
                sorted(pillars), tone="blocked", k=k,
                vals={"L": L,
                                 "U": U,
                                 "k": k,
                                 "extra": extra,
                                 "best_k_cost": best_k_cost,
                                 "tries_k": tries_k})

    # Final step: the winning layout.
    if summary["k"] is not None:
        add_step(f"all streets watched with {summary['k']}: save best (cost ${summary['best_cost']})",
            "Optimal count proven (all smaller k exhausted) and cheapest mix saved. "
            "Install this layout.",
            "trace", [("trace", 22)], ["trace"],
            summary["best_sites"], tone="solution", k=summary["k"],
            vals={"L": L,
                             "U": U,
                             "k": summary["k"],
                             "extra": summary["k"] - len(pillars)})

    if len(steps) >= max_steps:
        cut = True
    return steps, cut, summary


# ----------------------------------------------------------------------------
# Reading pillar input, and drawing the map as plain text for the terminal.
# ----------------------------------------------------------------------------
def read_pillars(text, grid=MAP):
    """Parse GUI text like '3:3, 1:3' (1-based) into {(2, 2), (0, 2)}. Rejects buildings."""
    text = (text or "").strip()
    if not text:
        return set()

    walls = get_walls(grid)
    nrows = len(grid)
    ncols = len(grid[0])

    sites = set()
    for entry in text.split(","):
        entry = entry.strip()
        if not entry:
            continue
        if ":" not in entry:
            raise ValueError(f"bad pillar entry '{entry}', use row:col in 1..{nrows}")

        r_txt, c_txt = entry.split(":", 1)
        # People type 1..N; the code uses 0..N-1, so subtract 1.
        row = int(r_txt.strip()) - 1
        col = int(c_txt.strip()) - 1

        if not (0 <= row < nrows and 0 <= col < ncols):
            raise ValueError(f"pillar ({row + 1}:{col + 1}) outside 1..{nrows}")
        if (row, col) in walls:
            raise ValueError(f"pillar ({row + 1}:{col + 1}) sits inside a building")
        sites.add((row, col))
    return sites


def draw_map(rows=MAP, sites=(), pillars=frozenset(), cam_range=2):
    """Terminal floor plan as text: '###' building, ' W1'/' P3'/'FIX' camera,
    ' * ' watched street, ' . ' blind street."""
    pillars = set(pillars)
    site_list = list(sites)
    site_set = set(site_list)
    walls = get_walls(rows)
    streets = get_streets(rows)

    covers = make_covers(set(streets), walls, cam_range)
    watched = covered_by(site_list, covers)

    lines = []
    for row, line in enumerate(rows):
        cells = []
        for col, _character in enumerate(line):
            cell = (row, col)
            if cell in walls:
                cells.append("###")
            elif cell in site_set:
                if cell in pillars:
                    cells.append("FIX")
                elif price(cell, walls) == WALL_COST:
                    cells.append(" W1")
                else:
                    cells.append(" P3")
            elif cell in watched:
                cells.append(" * ")
            else:
                cells.append(" . ")
        lines.append(" | ".join(cells))
    return "\n".join(lines)
